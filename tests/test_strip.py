"""The sound strip: geometry, colours of the trace, scrolling and the path from
the microphone signals to the screen."""

import random
import subprocess
import sys
import time
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from app import i18n, theme
from app.recording_controller import AppState, RecordingController
from app.settings_manager import Settings, SettingsManager
from app.strip import TranscriptView
from app.strip_model import (
    FOLD_AFTER,
    FOLD_HEIGHT,
    NOT_SPEECH,
    PIXELS_PER_SECOND,
    ROW_GAP,
    ROW_OVERHANG,
    TOP,
    WAITING,
    WRITTEN,
    Row,
    StripModel,
    level_fraction,
)
from app.transcriber import DeviceInfo
from app.transcript_models import TranscriptSegment
from tests.conftest import wait_until


@pytest.fixture(autouse=True)
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


# -- time and position ---------------------------------------------------


def test_time_runs_down_the_tape_at_constant_speed():
    model = StripModel()
    model.set_speech(0.0, True)
    model.set_now(60)
    assert model.y_at(0) == TOP
    assert model.y_at(30) - model.y_at(20) == 10 * PIXELS_PER_SECOND
    for seconds in (0, 7.3, 59.9):
        assert model.time_at(model.y_at(seconds)) == pytest.approx(seconds)


def test_a_long_silence_is_folded_and_time_continues_after_it():
    model = StripModel()
    model.set_speech(2.0, True)
    model.set_speech(5.0, False)
    model.set_speech(605.0, True)
    model.set_speech(610.0, False)
    (fold,) = model.folds
    assert fold.silence == 600
    # Ten minutes take no more room than the longest silence that is shown.
    assert model.y_at(605) - model.y_at(5) == pytest.approx(FOLD_AFTER * PIXELS_PER_SECOND)
    assert model.y_at(fold.end) - model.y_at(fold.start) == FOLD_HEIGHT
    # Normal speed right before and right after the fold.
    assert model.y_at(610) - model.y_at(605) == 5 * PIXELS_PER_SECOND
    assert model.y_at(5) - model.y_at(2) == 3 * PIXELS_PER_SECOND
    heights = [model.y_at(t) for t in range(611)]
    assert heights == sorted(heights)
    for seconds in (1, 5, 8, 300, 602, 607):
        assert model.time_at(model.y_at(seconds)) == pytest.approx(seconds)
    # No time marks inside the cut-out paper.
    marks = [t for t, _ in model.ticks(0, 10_000)]
    assert not [t for t in marks if fold.start < t < fold.end]
    assert 605 in marks and 5 in marks


def test_a_short_pause_is_not_folded():
    model = StripModel()
    model.set_speech(0.0, True)
    model.set_speech(2.0, False)
    model.set_speech(2.0 + FOLD_AFTER - 0.1, True)
    assert model.folds == []


def test_the_tape_stops_growing_during_silence_without_a_jump():
    model = StripModel()
    model.set_speech(0.0, True)
    model.set_speech(3.0, False)
    heights = []
    for tick in range(30, 3000):
        model.set_now(tick / 10)
        heights.append(model.height)
    steps = [b - a for a, b in pairwise(heights)]
    assert max(steps) <= 1.001 and min(steps) >= -0.001
    assert heights[-1] == pytest.approx(model.y_at(3) + FOLD_AFTER * PIXELS_PER_SECOND)
    assert len(model.folds) == 1 and model.folds[0].silence == pytest.approx(296.9)


# -- rows ----------------------------------------------------------------


def assert_rows_are_apart(rows):
    for above, below in pairwise(rows):
        assert below.y >= above.bottom + ROW_GAP


def test_a_row_stands_beside_its_moment():
    model = StripModel()
    model.add_rows([Row(10.0, 14.0, 25.0), Row(20.0, 23.0, 25.0)])
    for row in model.rows:
        assert abs(row.y + 6 - model.y_at(row.start)) <= 0.5


def test_rows_never_overlap_however_fast_the_speech_is():
    rng = random.Random(7)
    model = StripModel()
    start = 0.0
    for _ in range(400):
        end = start + rng.uniform(0.2, 1.5)
        model.add_rows([Row(start, end, 25.0 * rng.randint(1, 5))])
        start = end + rng.choice((0.0, 0.0, 0.05, 1.2))
    assert_rows_are_apart(model.rows)
    # The text does not drift away from the sound either.
    limit = ROW_OVERHANG + ROW_GAP + 1
    assert all(row.y - row.anchor <= limit for row in model.rows)
    assert all(row.anchor == pytest.approx(model.y_at(row.start)) for row in model.rows)
    assert model.height >= model.rows[-1].bottom


def test_new_rows_do_not_move_earlier_ones():
    model = StripModel()
    previous = []
    for index in range(50):
        start = index * 2.0
        model.add_rows([Row(start, start + 1.8, 25.0 * (1 + index % 4))])
        positions = [row.y for row in model.rows]
        assert positions[:-1] == previous
        previous = positions


# -- written, waiting, not speech ----------------------------------------


def test_trace_is_waiting_until_its_words_are_written():
    model = StripModel()
    model.set_speech(1.0, True)
    model.set_now(3.0)
    assert model.state_at(2.0) == WAITING  # still speaking
    model.set_speech(4.0, False)
    model.set_speech(6.0, True)
    model.set_now(8.0)
    assert model.state_at(2.0) == WAITING  # finished, not recognised yet
    assert model.state_at(5.0) == NOT_SPEECH
    model.add_rows([Row(1.2, 3.4, 25.0)])
    assert model.state_at(2.0) == WRITTEN
    assert model.state_at(3.9) == NOT_SPEECH  # the pause at the end of the utterance
    assert model.state_at(7.0) == WAITING  # the next sentence


def test_speech_without_a_result_does_not_wait_forever():
    model = StripModel()
    model.set_speech(1.0, True)
    model.set_speech(2.0, False)
    model.set_speech(3.0, True)
    model.all_processed()
    assert model.state_at(1.5) == NOT_SPEECH
    assert model.state_at(3.0) == WAITING  # still being spoken


def test_levels_are_kept_in_slots_and_unknown_levels_are_told_apart():
    model = StripModel()
    model.add_level(0.0, 0.01)
    model.add_level(0.1, 1.0)
    model.add_level(1.0, 0.0)
    assert model.level(0.0, 0.2) == 1.0
    assert model.level(0.4, 0.8) is None
    assert model.level(1.0, 1.2) == 0.0
    assert model.level(50.0, 50.2) is None
    assert level_fraction(1.0) == 1.0 and level_fraction(0.0) == 0.0


# -- view ----------------------------------------------------------------


def segments(count, length=3.0, pause=1.5, text="The boards are warped and need a week to dry."):
    return [
        TranscriptSegment(i * (length + pause), i * (length + pause) + length, "en", text, 0.9)
        for i in range(count)
    ]


@pytest.fixture
def view(qapp):
    widget = TranscriptView()
    widget.resize(500, 300)
    widget.show()
    yield widget
    widget.close()


def block_tops(view):
    layout = view.document().documentLayout()
    tops, block = [], view.document().begin()
    while block.isValid():
        tops.append(layout.blockBoundingRect(block).top())
        block = block.next()
    return tops


def test_paragraphs_are_placed_where_the_model_says(view):
    for segment in segments(40):
        view.add_segments([segment])
    assert block_tops(view) == [row.y for row in view.model.rows]
    # Narrower: every sentence wraps into more lines and is laid out again.
    before = view.model.rows[0].height
    view.resize(260, 300)
    assert view.model.rows[0].height > before
    assert block_tops(view) == [row.y for row in view.model.rows]
    assert_rows_are_apart(view.model.rows)


def test_a_long_language_name_widens_the_column_for_all_rows(view):
    view.add_segments(segments(2))
    view.add_segments([TranscriptSegment(20.0, 22.0, "nn", "Eg gjekk heim.", 0.9)])
    block, columns = view.document().begin(), set()
    while block.isValid():
        columns.add(block.blockFormat().leftMargin())
        block = block.next()
    assert len(columns) == 1
    assert block_tops(view) == [row.y for row in view.model.rows]


def test_the_view_follows_the_present_until_the_user_scrolls_back(view):
    bar = view.verticalScrollBar()
    for segment in segments(40):
        view.add_segments([segment])
    view.set_now(200.0)
    assert view.following and bar.value() == bar.maximum()
    end = bar.value() + view.viewport().height()
    assert end == pytest.approx(view.model.y_at(200.0), abs=1)

    bar.setValue(300)  # the user reads something earlier
    assert not view.following
    view.set_now(210.0)
    view.add_segments([TranscriptSegment(205.0, 208.0, "en", "One more.", 0.9)])
    assert bar.value() == 300

    bar.setValue(bar.maximum())  # and returns to the end
    assert view.following
    view.set_now(220.0)
    assert bar.value() == bar.maximum()


def test_a_short_tape_hangs_from_the_now_line(view):
    view.set_now(5.0)
    bar = view.verticalScrollBar()
    assert bar.value() == bar.maximum() == bar.minimum() < 0


def test_reset_leaves_nothing_of_the_old_session(view):
    view.add_segments(segments(30))
    view.model.add_level(3.0, 0.5)
    view.verticalScrollBar().setValue(0)
    view.reset()
    assert view.toPlainText() == ""
    assert view.model.rows == [] and len(view.model.levels) == 0 and view.model.now == 0
    assert view.following


def test_selection_is_copied_with_languages_and_times(view, qapp):
    view.add_segments(
        [
            TranscriptSegment(2.0, 4.0, "en", "Good morning.", 0.9),
            TranscriptSegment(6.0, 8.0, "en", "Let's start.", 0.9),
            TranscriptSegment(65.0, 67.0, "tr", "Çok güzel.", 0.9),
        ]
    )
    view.selectAll()
    view.copy()
    assert qapp.clipboard().text() == (
        "English\n[00:00:02] Good morning.\n[00:00:06] Let's start.\n"
        "Turkish\n[00:01:05] Çok güzel."
    )
    view.show_times = False
    view.copy()
    assert "[" not in qapp.clipboard().text()


def test_program_ends_cleanly_with_a_selection_on_the_clipboard():
    code = (
        "from PySide6.QtWidgets import QApplication\n"
        "app = QApplication([])\n"
        "from app.strip import TranscriptView\n"
        "from app.transcript_models import TranscriptSegment\n"
        "view = TranscriptView()\n"
        "view.add_segments([TranscriptSegment(0.0, 1.0, 'en', 'Hello.', 0.9)])\n"
        "view.selectAll()\n"
        "view.copy()\n"
        "assert app.clipboard().text().endswith('Hello.')\n"
    )
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_transcript_can_be_reached_and_selected_with_the_keyboard(view):
    from PySide6.QtCore import Qt

    assert view.focusPolicy() & Qt.FocusPolicy.TabFocus
    assert view.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByKeyboard
    assert view.tabChangesFocus() and view.isReadOnly()


# -- window --------------------------------------------------------------


@pytest.fixture
def window(qapp, tmp_path):
    from app.main_window import MainWindow

    theme.apply_theme(qapp)
    controller = RecordingController(Settings(save_directory=str(tmp_path / "out")))
    controller.transcriber.device_info = DeviceInfo("cpu", "int8", "cuda_unavailable")
    controller._on_model_loaded(controller.transcriber.device_info)
    result = MainWindow(controller, SettingsManager(tmp_path / "settings.json"))
    result.show()
    yield result
    controller.discard_session()
    controller.state = AppState.READY
    result.close()


def test_one_button_starts_and_stops_and_keeps_the_focus(window, monkeypatch):
    c = window.controller
    calls = []
    monkeypatch.setattr(c, "start", lambda: calls.append("start"))
    monkeypatch.setattr(c, "stop", lambda: calls.append("stop"))
    window.record_button.setFocus()
    window.record_button.click()
    c.state = AppState.RECORDING
    c.state_changed.emit(c.state)
    window._timer.stop()
    assert "Stop" in window.record_button.text() and "Ctrl+E" in window.record_button.toolTip()
    window.record_button.click()  # second half of a double click
    assert calls == ["start"]
    window._started_at -= 10
    window.record_button.click()
    assert calls == ["start", "stop"]

    c.state = AppState.PROCESSING
    c.state_changed.emit(c.state)
    assert not window.record_button.isEnabled()
    c.state = AppState.COMPLETED
    c.state_changed.emit(c.state)
    assert window.record_button.isEnabled() and "Start" in window.record_button.text()
    assert window.focusWidget() is window.record_button


def test_window_comes_forward_when_a_start_from_elsewhere_fails(window, qapp, monkeypatch):
    from PySide6.QtWidgets import QApplication

    calls = []
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: None))
    monkeypatch.setattr(window, "bring_to_front", lambda: calls.append("front"))
    window._on_error("no_microphone", "")
    assert calls == ["front"]
    window._on_notice("audio_dropped")  # recording goes on; do not interrupt
    assert calls == ["front"]
    window._on_notice("microphone_disconnected")
    assert calls == ["front", "front"]
    window.controller.model_ready = False
    window.toggle_recording()
    assert calls == ["front"] * 3
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    window._on_error("no_microphone", "")
    assert calls == ["front"] * 3


def test_model_chosen_during_loading_is_loaded_afterwards(window, monkeypatch):
    from dataclasses import replace

    c = window.controller
    loads = []
    monkeypatch.setattr(c, "load_model", lambda: loads.append(c.transcriber.model_name))
    c._loader = type("Running", (), {"is_running": lambda self: True, "detector": None})()
    other = "small" if c.settings.model != "small" else "medium"
    c.apply_settings(replace(c.settings, model=other))
    assert loads == []
    c._on_model_loaded(c.transcriber.device_info)
    assert loads == [other] and not c.model_ready
    c._on_model_loaded(DeviceInfo("cpu", "int8", ""))
    assert loads == [other] and c.model_ready


@pytest.mark.parametrize("language", list(i18n.available_languages()))
@pytest.mark.parametrize("size", [(720, 580), (920, 740), (1600, 1000)])
def test_nothing_is_cut_off_in_any_language(window, session, language, size):
    from PySide6.QtWidgets import QLabel, QPushButton, QWidget

    from app.widgets import ElidedLabel

    c = window.controller
    i18n.set_language(language)
    window.retranslate()
    window.resize(*size)

    def check():
        for widget in window.findChildren(QWidget):
            if not widget.isVisibleTo(window) or not isinstance(widget, (QLabel, QPushButton)):
                continue
            corner = widget.mapTo(window, widget.rect().bottomRight())
            assert corner.x() < size[0] and corner.y() < size[1], widget.text()
            if isinstance(widget, ElidedLabel) or widget is window.transcript_view.placeholder:
                continue  # shortened on purpose, with the full text as tooltip
            if isinstance(widget, QLabel) and widget.wordWrap():
                assert widget.height() >= widget.heightForWidth(widget.width()), widget.text()
            else:
                assert widget.width() >= widget.sizeHint().width(), widget.text()

    for state in AppState:
        if state is AppState.RECORDING:
            c._on_recognized(list(session.segments), ["en", "tr"])
        c.state = state
        c.state_changed.emit(state)
        window._timer.stop()
        window._speech = state is AppState.RECORDING
        window._pending_seconds = 1100.0
        window._update_controls()
        if state is AppState.COMPLETED:
            window._ask_to_save()
        if state is AppState.ERROR:
            window._on_error("directory_not_writable", "")
        wait_until(lambda: False, timeout=0.03)
        check()


def luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first, second):
    dark, light = sorted((luminance(first), luminance(second)))
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("colors", [theme.LIGHT, theme.DARK], ids=["light", "dark"])
def test_every_text_colour_has_enough_contrast(colors):
    pairs = [
        *(("ink", ground) for ground in ("window", "paper", "key", "key_hover", "rule")),
        *(("muted", ground) for ground in ("window", "paper", "key")),
        *(("red", ground) for ground in ("window", "paper")),
        *(("on_red", ground) for ground in ("red", "red_hover")),
        *(("window", ground) for ground in ("ink", "ink_hover")),
        ("paper", "ink"),
    ]
    for text, ground in pairs:
        assert contrast(colors[text], colors[ground]) >= 4.5, (text, ground)


# -- from the microphone to the strip ------------------------------------


class FakeRecorder:
    """Delivers a tone, a pause and another tone instead of a microphone."""

    sample_rate = 16000
    dropped_blocks = 0

    def __init__(self, _name, blocks):
        import threading

        self.aborted = threading.Event()
        self._blocks = blocks

    def start(self):
        import threading

        self._stopped = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        rng = np.random.default_rng(1)
        begun = time.monotonic()
        for index in range(1000):
            seconds = index * 0.05
            loud = seconds < 0.8 or 1.6 < seconds < 2.4
            block = rng.normal(0, 0.2 if loud else 0.0002, 800).astype(np.float32)
            self._blocks.put(block)
            if self._stopped.wait(max(0, begun + seconds + 0.05 - time.monotonic())):
                return

    def stop(self):
        if hasattr(self, "_stopped"):
            self._stopped.set()


def test_simulated_session_from_start_to_saved_file(window, monkeypatch, tmp_path):
    from app import recording_controller
    from app.language_tracker import LanguageDecision
    from app.transcriber import RecognizedPiece, UtteranceResult
    from app.vad_processor import EnergyDetector

    c = window.controller
    c.settings.silence_ms = 300
    c._detector = EnergyDetector()
    monkeypatch.setattr(recording_controller, "AudioRecorder", FakeRecorder)

    def transcribe(audio, _tracker, _context):
        time.sleep(0.2)
        length = len(audio) / 16000
        return UtteranceResult(
            LanguageDecision("en", 0.99, True), [RecognizedPiece(0.0, length, "A sentence.")], 0.2
        )

    monkeypatch.setattr(c.transcriber, "transcribe", transcribe)
    model = window.transcript_view.model
    saw = set()

    def observe():
        saw.update(model.state_at(t / 10) for t in range(int(model.now * 10)))
        return len(c.session.segments) >= 1 and model.now > 2.2

    window.start_recording()
    assert c.state is AppState.RECORDING
    assert wait_until(observe, timeout=8)
    assert {WAITING, WRITTEN} <= saw
    assert max(model.levels) > 0.5
    window.stop_recording()
    assert wait_until(lambda: c.state is AppState.COMPLETED, timeout=8)
    assert c.saved_path is not None and c.saved_path.exists()
    assert len(model.rows) == len(c.session.segments) == 2
    assert model.now == pytest.approx(c.session.duration_seconds, abs=0.2)
    assert not any(model.state_at(t / 10) == WAITING for t in range(int(model.now * 10)))
    # The level history never reaches the disk.
    text = c.saved_path.read_text(encoding="utf-8")
    assert "level" not in text.lower()
