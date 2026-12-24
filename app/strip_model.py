"""Geometry of the sound strip: where a moment of the recording lies on paper.

The strip is a paper tape on which time runs downwards. This module knows
nothing about widgets or painting; it only answers two questions: at which
height is a moment (:meth:`StripModel.y_at`) and which moment is at a height
(:meth:`StripModel.time_at`).

The tape normally runs at ``PIXELS_PER_SECOND``. There are two exceptions:

* **Folds.** A long stretch without speech is cut out and replaced by a break
  mark of fixed height, so an hour of recording with pauses stays short.
* **Extra paper.** A sentence that needs more height than the tape offers
  while it is spoken makes the tape run faster during that sentence. Rows
  therefore never overlap, and the text never drifts away from its moment by
  more than a few pixels, however fast somebody speaks.

The level history lives in memory only and is dropped with the session.
"""

from __future__ import annotations

import math
from array import array
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

PIXELS_PER_SECOND = 10.0
# One stored level per slot. Two hours are 36 000 slots or 144 kB.
SLOT_SECONDS = 0.2
# Height of the first moment, so the first row has room above it.
TOP = 14.0
# Paper that stays visible on both sides of a fold, in seconds.
FOLD_LEAD = 4.0
FOLD_HEIGHT = 36.0
# Without speech for longer than this the tape is folded. At exactly this
# length the folded and the unfolded tape are equally long, so the strip does
# not jump when a fold begins; it simply stops growing.
FOLD_AFTER = 2 * FOLD_LEAD + FOLD_HEIGHT / PIXELS_PER_SECOND
# The first line of a row is centred a little below its moment.
ROW_OFFSET = -6.0
ROW_GAP = 4.0
# A row may reach this far below the end of its sentence before the tape
# runs faster. The pause after a sentence usually provides this much.
ROW_OVERHANG = 14.0
# Recognised words may lie slightly outside the detected speech.
WORD_MARGIN = 0.3

NOT_SPEECH, WAITING, WRITTEN = range(3)


def level_fraction(peak: float) -> float:
    """Map a peak amplitude (0..1) from -50 dB .. 0 dB to 0..1."""
    if peak <= 0:
        return 0.0
    return max(0.0, min(1.0, (20 * math.log10(peak) + 50) / 50))


@dataclass
class Row:
    """One sentence. ``y`` is the top of its text, ``anchor`` its moment."""

    start: float
    end: float
    height: float
    y: float = 0.0
    anchor: float = 0.0

    @property
    def bottom(self) -> float:
        return self.y + self.height


@dataclass(frozen=True)
class Fold:
    start: float
    end: float
    y: float
    silence: float  # length of the whole stretch without speech, in seconds


class StripModel:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Forget everything; a new session begins."""
        self.now = 0.0
        self.rows: list[Row] = []
        self.levels = array("f")
        self._speech: list[list[float]] = []  # closed intervals [start, end]
        self._speech_since: float | None = None
        self._done_until = 0.0
        self._times: list[float] = [0.0]
        self._heights: list[float] = [TOP]
        self._folds: list[Fold] = []
        self._tail_index = 1
        self._tail_folds = 0
        self._quiet_since = 0.0

    # -- input -----------------------------------------------------------

    def set_now(self, seconds: float) -> None:
        """Advance the end of the tape. Cheap: only the tail is recomputed."""
        self.now = max(self.now, seconds)
        self._update_tail()

    def add_level(self, seconds: float, peak: float) -> None:
        slot = int(max(0.0, seconds) / SLOT_SECONDS)
        missing = slot + 1 - len(self.levels)
        if missing > 0:
            self.levels.extend([-1.0] * missing)  # -1: level unknown
        self.levels[slot] = max(self.levels[slot], level_fraction(peak))

    def set_speech(self, seconds: float, active: bool) -> None:
        if active and self._speech_since is None:
            self._speech_since = seconds
        elif not active and self._speech_since is not None:
            self._speech.append([self._speech_since, max(seconds, self._speech_since)])
            self._speech_since = None
        else:
            return
        self.now = max(self.now, seconds)
        self.rebuild()

    def add_rows(self, rows: list[Row]) -> None:
        self.rows.extend(rows)
        if rows:
            end = max(row.end for row in rows)
            self.now = max(self.now, end)
            self._done_until = max(self._done_until, end)
            # The rest of the utterance the words came from is done as well.
            index = bisect_right(self._speech, end, key=lambda pair: pair[0]) - 1
            if index >= 0 and end <= self._speech[index][1] + WORD_MARGIN:
                self._done_until = max(self._done_until, self._speech[index][1])
        self.rebuild()

    def all_processed(self) -> None:
        """Nothing that was finished so far is waiting for recognition."""
        if self._speech:
            self._done_until = max(self._done_until, self._speech[-1][1])

    def finish(self, seconds: float) -> None:
        """The recording is over; ``seconds`` is its exact length."""
        if self._speech_since is not None:
            self.set_speech(max(self.now, self._speech_since), False)
        self.now = max([seconds, *(row.end for row in self.rows[-1:])])
        self.rebuild()

    # -- layout ----------------------------------------------------------

    def _activity(self) -> list[list[float]]:
        """Speech and rows, merged into sorted intervals that do not overlap."""
        intervals = sorted([*self._speech, *([row.start, row.end] for row in self.rows)])
        merged: list[list[float]] = []
        for start, end in intervals:
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        return merged

    def rebuild(self) -> None:
        """Lay out the whole tape. A row only depends on what was said before
        it, so earlier rows keep their place when something is added."""
        self._times, self._heights, self._folds = [0.0], [TOP], []
        activity = self._activity()
        gaps = []
        quiet_since = 0.0
        for start, end in activity:
            if start - quiet_since > FOLD_AFTER:
                gaps.append((quiet_since, start))
            quiet_since = end
        if self._speech_since is not None and self._speech_since - quiet_since > FOLD_AFTER:
            gaps.append((quiet_since, self._speech_since))

        gap = 0
        bottom = -math.inf
        for row in self.rows:
            while gap < len(gaps) and gaps[gap][1] <= row.start:
                self._fold(*gaps[gap])
                gap += 1
            row.anchor = self.y_at(row.start)
            row.y = float(round(max(row.anchor + ROW_OFFSET, bottom + ROW_GAP)))
            bottom = row.bottom
            end = max(row.end, row.start + 0.1)
            if end > self._times[-1] and self.y_at(end) < bottom - ROW_OVERHANG:
                if row.start > self._times[-1]:
                    self._knot(row.start, row.anchor)
                self._knot(end, bottom - ROW_OVERHANG)
        for start, end in gaps[gap:]:
            self._fold(start, end)
        self._quiet_since = quiet_since
        self._tail_index = len(self._times)
        self._tail_folds = 0
        self._update_tail()

    def _knot(self, seconds: float, y: float) -> None:
        self._times.append(seconds)
        self._heights.append(y)

    def _fold(self, start: float, end: float) -> None:
        first = max(start + FOLD_LEAD, self._times[-1])
        last = end - FOLD_LEAD
        if last <= first:
            return
        y = self.y_at(first)
        self._knot(first, y)
        self._knot(last, y + FOLD_HEIGHT)
        self._folds.append(Fold(first, last, y, end - start))

    def _update_tail(self) -> None:
        del self._times[self._tail_index :], self._heights[self._tail_index :]
        if self._tail_folds:
            self._folds.pop()
            self._tail_folds = 0
        if self._speech_since is None and self.now - self._quiet_since > FOLD_AFTER:
            before = len(self._folds)
            self._fold(self._quiet_since, self.now)
            self._tail_folds = len(self._folds) - before

    # -- output ----------------------------------------------------------

    @property
    def height(self) -> float:
        """Height of the tape up to now, including the last row."""
        end = self.y_at(self.now)
        return max(end, self.rows[-1].bottom + 10) if self.rows else end

    @property
    def folds(self) -> list[Fold]:
        return self._folds

    def y_at(self, seconds: float) -> float:
        times, heights = self._times, self._heights
        index = bisect_right(times, seconds)
        if index == len(times):
            return heights[-1] + (seconds - times[-1]) * PIXELS_PER_SECOND
        if index == 0:
            return heights[0]
        t0, t1 = times[index - 1], times[index]
        y0, y1 = heights[index - 1], heights[index]
        return y0 + (y1 - y0) * (seconds - t0) / (t1 - t0)

    def time_at(self, y: float) -> float:
        times, heights = self._times, self._heights
        index = bisect_right(heights, y)
        if index == len(heights):
            return times[-1] + (y - heights[-1]) / PIXELS_PER_SECOND
        if index == 0:
            return times[0]
        t0, t1 = times[index - 1], times[index]
        y0, y1 = heights[index - 1], heights[index]
        return t0 + (t1 - t0) * (y - y0) / (y1 - y0)

    def fold_at(self, seconds: float) -> Fold | None:
        index = bisect_right(self._folds, seconds, key=lambda fold: fold.start) - 1
        if index >= 0 and seconds < self._folds[index].end:
            return self._folds[index]
        return None

    def rows_between(self, top: float, bottom: float) -> list[Row]:
        first = bisect_left(self.rows, top, key=lambda row: row.bottom)
        last = bisect_right(self.rows, bottom, key=lambda row: row.y)
        return self.rows[first:last]

    def level(self, start: float, end: float) -> float | None:
        """Highest level in a span of time, ``None`` when it is unknown."""
        first = int(start / SLOT_SECONDS)
        values = self.levels[first : max(first + 1, math.ceil(end / SLOT_SECONDS))]
        value = max(values, default=-1.0)
        return None if value < 0 else value

    def state_at(self, seconds: float) -> int:
        """Whether a moment is written, still waiting, or was not speech."""
        index = bisect_right(self.rows, seconds + WORD_MARGIN, key=lambda row: row.start) - 1
        if index >= 0 and seconds <= self.rows[index].end + WORD_MARGIN:
            return WRITTEN
        if seconds < self._done_until:
            return NOT_SPEECH
        if self._speech_since is not None and seconds >= self._speech_since:
            return WAITING
        index = bisect_right(self._speech, seconds, key=lambda pair: pair[0]) - 1
        if index >= 0 and seconds <= self._speech[index][1]:
            return WAITING
        return NOT_SPEECH

    def ticks(self, top: float, bottom: float, step: float = 5.0) -> list[tuple[float, float]]:
        """``(seconds, y)`` of the time marks between two heights."""
        result = []
        # Start a little higher, so which marks are left out for lack of room
        # does not depend on the scroll position.
        seconds = math.ceil(self.time_at(top - 2 * FOLD_HEIGHT) / step) * step
        previous = -math.inf
        while seconds <= self.now:
            fold = self.fold_at(seconds)
            if fold is not None:
                seconds = math.ceil(fold.end / step) * step
                previous = fold.y + FOLD_HEIGHT - 4
                if fold.y > bottom:
                    break
                continue
            y = self.y_at(seconds)
            if y > bottom:
                break
            if y - previous >= 18:
                previous = y
                if y >= top:
                    result.append((seconds, y))
            seconds += step
        return result
