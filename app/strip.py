"""The sound strip and the transcript beside it.

:class:`TranscriptView` holds the text. It is an ordinary read-only text
field, so selecting, copying, keyboard navigation and screen readers work as
in any other text. Every sentence is one paragraph whose top margin puts it
beside the moment it was said; :class:`~app.strip_model.StripModel` computes
the positions. :class:`SoundStrip` paints the tape and the times to the left
of it and follows the scroll position of the text.
"""

from __future__ import annotations

from PySide6.QtCore import QLineF, QMimeData, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QKeySequence,
    QPainter,
    QPen,
    QPolygonF,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QTextEdit, QWidget

from app.i18n import tr
from app.language_names import language_name
from app.strip_model import (
    FOLD_HEIGHT,
    NOT_SPEECH,
    WAITING,
    WRITTEN,
    Row,
    StripModel,
    level_fraction,
)
from app.theme import FONT_CONDENSED, FONT_FALLBACK, FONT_FAMILY, font, tokens
from app.transcript_models import TranscriptSegment, format_clock

LINE_HEIGHT = 25
# Hanging column to the left of the text with the name of the language.
LANGUAGE_COLUMN = 78
# Longest comfortable line, including the language column.
MAX_TEXT_WIDTH = 760
# With more rows than this, a resize is laid out once it pauses.
MANY_ROWS = 300

# Distance between two strokes of the trace.
STROKE_STEP = 2.6
STROKE_WIDTH = 1.7
# Width of speech whose level is unknown, for example in a recovered session.
UNKNOWN_LEVEL = 0.15


class TranscriptView(QTextEdit):
    """Read-only transcript whose sentences stand beside their moment."""

    # The visible part of the tape changed and has to be painted again.
    moved = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.model = StripModel()
        self.setObjectName("transcript")
        self.setReadOnly(True)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.setTabChangesFocus(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Always present, so its appearance never wraps the text differently.
        # Without anything to scroll it is invisible.
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

        self.placeholder = QLabel(self.viewport())
        self.placeholder.setObjectName("placeholder")
        self.placeholder.setWordWrap(True)
        self.placeholder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.show_times = True
        self._segments: list[TranscriptSegment] = []
        self._last_language: str | None = None
        self._language_column = LANGUAGE_COLUMN
        self._applied: list[tuple[float, int]] = []
        self._first_top = -1.0
        self._following = True
        self._syncing = False
        self._range = (0, 0)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.setInterval(60)
        self._layout_timer.timeout.connect(self._measure)
        bar = self.verticalScrollBar()
        bar.rangeChanged.connect(self._keep_range)
        bar.valueChanged.connect(self._on_scrolled)

    # -- content ---------------------------------------------------------

    def reset(self) -> None:
        """Start an empty tape for a new session."""
        self.model.reset()
        self._clear_text()
        self._following = True
        self._sync()

    def _clear_text(self) -> None:
        self._segments = []
        self._last_language = None
        self._language_column = LANGUAGE_COLUMN
        self._applied = []
        self._first_top = -1.0
        self.clear()

    def restyle(self) -> None:
        """Write the text again, for example in the colours of another theme.
        The recorded sound and the scroll position are kept."""
        segments = self._segments
        rows, self.model.rows = self.model.rows, []
        value, following = self.verticalScrollBar().value(), self._following
        self._clear_text()
        self._append(segments)
        self.model.rows = rows
        self._following = following
        self._measure()
        if not following:
            self._syncing = True
            self.verticalScrollBar().setValue(value)
            self._syncing = False
            self.moved.emit()

    def add_segments(self, segments: list[TranscriptSegment]) -> None:
        first, column = len(self._segments), self._language_column
        self._append(segments)
        rows = [
            Row(segment.start, max(segment.end, segment.start), self._row_height(first + offset))
            for offset, segment in enumerate(segments)
        ]
        self.model.add_rows(rows)
        if column == self._language_column:
            self._place()
        else:
            self._measure()  # a long language name made the text narrower

    def _append(self, segments: list[TranscriptSegment]) -> None:
        colors = tokens()
        language_format = QTextCharFormat()
        language_format.setFontFamilies([FONT_CONDENSED, FONT_FAMILY, FONT_FALLBACK])
        language_format.setFontWeight(QFont.Weight.Medium)
        language_format.setProperty(QTextCharFormat.Property.FontPixelSize, 15)
        language_format.setForeground(QColor(colors["muted"]))
        text_format = QTextCharFormat()
        text_format.setForeground(QColor(colors["ink"]))

        metrics = QFontMetrics(font(15, QFont.Weight.Medium, condensed=True))
        names = {language_name(segment.language) for segment in segments}
        self._language_column = max(
            [self._language_column, *(metrics.horizontalAdvance(name) + 12 for name in names)]
        )

        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        for segment in segments:
            cursor.movePosition(QTextCursor.MoveOperation.End)
            if self._segments:
                cursor.insertBlock(self._block_format(0))
            else:
                cursor.setBlockFormat(self._block_format(0))
            if segment.language != self._last_language:
                self._last_language = segment.language
                cursor.insertText(language_name(segment.language), language_format)
            # A line break inside a sentence must not start a new paragraph.
            cursor.insertText("\t" + segment.text.replace("\n", "\u2028"), text_format)
            self._segments.append(segment)
        cursor.endEditBlock()

    def _block_format(self, top_margin: int) -> QTextBlockFormat:
        column = self._language_column
        block_format = QTextBlockFormat()
        block_format.setTopMargin(top_margin)
        block_format.setLeftMargin(column)
        block_format.setTextIndent(-column)
        block_format.setTabPositions([QTextOption.Tab(column, QTextOption.TabType.LeftTab)])
        block_format.setLineHeight(
            LINE_HEIGHT, QTextBlockFormat.LineHeightTypes.FixedHeight.value
        )
        return block_format

    # -- position --------------------------------------------------------

    def _row_height(self, index: int) -> float:
        block = self.document().findBlockByNumber(index)
        self.document().documentLayout().blockBoundingRect(block)  # forces the layout
        return float(max(1, block.layout().lineCount()) * LINE_HEIGHT)

    def _measure(self) -> None:
        """Lay out every row again after the width or the text changed."""
        self._layout_timer.stop()
        self._apply_formats()
        self.document().documentLayout().documentSize()  # forces the layout
        block = self.document().begin()
        for row in self.model.rows:
            row.height = float(max(1, block.layout().lineCount()) * LINE_HEIGHT)
            block = block.next()
        self.model.rebuild()
        self._place()

    def _place(self) -> None:
        """Move the paragraphs to where the model wants them."""
        self._apply_formats()
        self._sync()

    def _apply_formats(self) -> None:
        rows = self.model.rows
        if not rows:
            return
        if rows[0].y != self._first_top:
            # The margin of the very first paragraph is ignored by the text
            # layout, therefore the document itself gets it.
            self._first_top = rows[0].y
            frame = self.document().rootFrame()
            frame_format = frame.frameFormat()
            frame_format.setTopMargin(self._first_top)
            frame.setFrameFormat(frame_format)
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        block = self.document().begin()
        bottom = rows[0].y
        for index, row in enumerate(rows):
            wanted = (row.y - bottom, self._language_column)
            if index >= len(self._applied):
                self._applied.append((-1.0, 0))
            if self._applied[index] != wanted:
                self._applied[index] = wanted
                cursor.setPosition(block.position())
                cursor.setBlockFormat(self._block_format(int(wanted[0])))
            bottom = row.bottom
            block = block.next()
        cursor.endEditBlock()

    # -- time and scrolling ----------------------------------------------

    @property
    def following(self) -> bool:
        """Whether the view stays at the present moment. It does until the
        user scrolls back, and again once they return to the end."""
        return self._following

    def set_now(self, seconds: float) -> None:
        before = self.verticalScrollBar().value()
        self.model.set_now(seconds)
        self._sync(repaint=False)
        # The strip only changes when the paper moved or its end is visible.
        if self.verticalScrollBar().value() != before or self.end_visible:
            self.moved.emit()

    def finish(self, seconds: float) -> None:
        self.model.finish(seconds)
        self._place()

    @property
    def end_visible(self) -> bool:
        return self.verticalScrollBar().value() >= self._range[1] - self.viewport().height()

    def _wanted_range(self) -> tuple[int, int]:
        # The end of the tape rests on the "now" line. While the tape is
        # shorter than the window this makes the value negative, which moves
        # the text down.
        highest = round(self.model.height) - self.viewport().height()
        return min(0, highest), highest

    def _sync(self, repaint: bool = True) -> None:
        self._range = self._wanted_range()
        bar = self.verticalScrollBar()
        self._syncing = True
        bar.setRange(*self._range)
        bar.setPageStep(max(1, self.viewport().height() - 2 * LINE_HEIGHT))
        bar.setSingleStep(LINE_HEIGHT)
        bar.setEnabled(self._range[0] < self._range[1])
        if self._following:
            bar.setValue(self._range[1])
        self._syncing = False
        self._place_placeholder()
        if repaint:
            self.moved.emit()

    def _keep_range(self, low: int, high: int) -> None:
        """QTextEdit derives the range from the text; the tape decides here."""
        if (low, high) != self._range:
            self.verticalScrollBar().setRange(*self._range)

    def _on_scrolled(self, value: int) -> None:
        if not self._syncing:
            self._following = value >= self._range[1] - 4
            self.moved.emit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        width = min(self.viewport().width(), MAX_TEXT_WIDTH)
        if self.lineWrapMode() != QTextEdit.LineWrapMode.FixedPixelWidth:
            self.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
        if self.lineWrapColumnOrWidth() != width:
            self.setLineWrapColumnOrWidth(width)
            if len(self.model.rows) > MANY_ROWS:
                self._layout_timer.start()
            else:
                self._measure()
        self._sync()

    # -- placeholder -----------------------------------------------------

    def set_placeholder(self, text: str) -> None:
        self.placeholder.setText(text)
        self.setAccessibleDescription(text)
        self._place_placeholder()

    def show_placeholder(self, visible: bool) -> None:
        self.placeholder.setVisible(visible)
        self._place_placeholder()

    def _place_placeholder(self) -> None:
        width = min(self.viewport().width() - 12, 480)
        height = self.placeholder.heightForWidth(width)
        self.placeholder.setGeometry(0, self.viewport().height() - height - 24, width, height)

    # -- copying ---------------------------------------------------------

    def copy(self) -> None:
        """Copy the selection as plain text.

        The clipboard may keep what it is given until after Python has ended,
        and an object made by Python then crashes the program on exit. So the
        text is handed over instead, which makes Qt create the object.
        """
        if self.textCursor().hasSelection():
            text = self.createMimeDataFromSelection().text()
            QApplication.clipboard().setText(text)

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy()
            event.accept()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = self.createStandardContextMenu()
        action = menu.findChild(QAction, "edit-copy")
        if action is not None:
            action.triggered.disconnect()
            action.triggered.connect(self.copy)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def createMimeDataFromSelection(self) -> QMimeData:
        """Plain text with language headings and, if they are shown, times."""
        cursor = self.textCursor()
        first, last = cursor.selectionStart(), cursor.selectionEnd()
        lines = []
        block = self.document().findBlock(first)
        while block.isValid() and block.position() < last:
            text = block.text()
            begin = max(first - block.position(), 0)
            part = text[begin : last - block.position()].replace("\u2028", "\n")
            if begin == 0 and "\t" in part:
                language, _, sentence = part.partition("\t")
                if language:
                    lines.append(language)
                stamp = format_clock(self._segments[block.blockNumber()].start)
                lines.append(f"[{stamp}] {sentence}" if self.show_times else sentence)
            elif part.strip():
                lines.append(part.replace("\t", "\n").strip("\n"))
            block = block.next()
        data = QMimeData()
        data.setText("\n".join(lines))
        return data


class SoundStrip(QWidget):
    """Paints the visible part of the tape, never more."""

    def __init__(self, view: TranscriptView) -> None:
        super().__init__()
        self._view = view
        self._gutter = 104
        self._tape = 208
        self._pad = 28
        self._live = False
        self._level = 0.0
        self.setSizePolicy(self.sizePolicy().Policy.Fixed, self.sizePolicy().Policy.Ignored)
        view.moved.connect(self.update)

    def set_geometry(self, gutter: int, tape: int, pad: int) -> None:
        """Widths of the times, the tape and the space before the text."""
        self._gutter, self._tape, self._pad = gutter, tape, pad
        self.setFixedWidth(gutter + tape + pad)
        self.update()

    def set_live(self, live: bool) -> None:
        self._live = live
        self._level = 0.0
        self.update()

    def set_level(self, peak: float) -> None:
        """Remember the level for the next paint; does not paint itself."""
        self._level = level_fraction(peak)

    def wheelEvent(self, event) -> None:
        QApplication.sendEvent(self._view.verticalScrollBar(), event)

    # -- painting --------------------------------------------------------

    def _offset(self) -> float:
        """Distance from a height on the tape to a height in this widget. The
        strip reaches further up than the text but ends at the same line."""
        view = self._view
        return self.height() - view.viewport().height() - view.verticalScrollBar().value()

    def paintEvent(self, event) -> None:
        colors = tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tape = QRect(self._gutter, 0, self._tape, self.height())
        painter.fillRect(tape, QColor(colors["paper"]))

        model = self._view.model
        offset = self._offset()
        top, bottom = event.rect().top() - offset, event.rect().bottom() + 1 - offset
        center = tape.center().x() + 0.5
        empty = model.now <= 0 and not self._live

        painter.setPen(QPen(QColor(colors["rule"]), 1))
        begin = 0.0 if empty else max(0.0, offset + model.y_at(0))
        painter.drawLine(QPointF(center, begin), QPointF(center, self.height()))
        if empty:
            return
        self._paint_trace(painter, colors, offset, max(top, model.y_at(0)), bottom, center)
        self._paint_folds(painter, colors, offset, top, bottom, tape)
        self._paint_links(painter, colors, offset, top, bottom, tape)
        if self._view.show_times:
            self._paint_times(painter, colors, offset, top, bottom)
        if self._live and self._view.end_visible:
            half = max(6.0, self._level**1.5 * (self._tape / 2 - 8))
            painter.fillRect(
                QRectF(center - half, self.height() - 4, 2 * half, 4), QColor(colors["red"])
            )

    def _paint_trace(self, painter, colors, offset, top, bottom, center) -> None:
        """One horizontal stroke for each step of paper. The number of strokes
        depends on the height of the window, not on the length of the session."""
        model = self._view.model
        reach = self._tape / 2 - 8
        strokes: dict[int, list[QLineF]] = {NOT_SPEECH: [], WAITING: [], WRITTEN: []}
        end = min(bottom, model.y_at(model.now))
        index = int(top / STROKE_STEP)
        start = model.time_at(index * STROKE_STEP)
        while index * STROKE_STEP < end:
            y = index * STROKE_STEP
            index += 1
            following = model.time_at(index * STROKE_STEP)
            state = model.state_at(start)
            level = model.level(start, following)
            if level is None:
                level = UNKNOWN_LEVEL if state != NOT_SPEECH else 0.0
            # The exponent keeps room noise thin and lets speech stand out.
            half = max(2.0, level**1.5 * reach)
            strokes[state].append(QLineF(center - half, y + offset, center + half, y + offset))
            start = following
        for state, token in ((NOT_SPEECH, "muted"), (WRITTEN, "ink"), (WAITING, "red")):
            if strokes[state]:
                pen = QPen(QColor(colors[token]), STROKE_WIDTH)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                painter.setPen(pen)
                painter.drawLines(strokes[state])

    def _paint_folds(self, painter, colors, offset, top, bottom, tape) -> None:
        """A cut through the paper, with the length of the silence in it."""
        painter.setFont(font(14, QFont.Weight.Medium, condensed=True))
        for fold in self._view.model.folds:
            if fold.y > bottom or fold.y + FOLD_HEIGHT < top:
                continue
            upper, lower = fold.y + offset + 5, fold.y + offset + FOLD_HEIGHT - 5
            teeth = max(2, round(tape.width() / 8))
            step = tape.width() / teeth
            left = float(tape.left())
            points = [
                QPointF(left + n * step, upper + (3 if n % 2 else -3)) for n in range(teeth + 1)
            ]
            points += [
                QPointF(left + n * step, lower + (3 if n % 2 else -3))
                for n in range(teeth, -1, -1)
            ]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["window"]))
            painter.drawPolygon(QPolygonF(points))
            painter.setPen(QColor(colors["muted"]))
            painter.drawText(
                QRectF(tape.left(), upper, tape.width(), lower - upper),
                Qt.AlignmentFlag.AlignCenter,
                tr("strip.silence", duration=format_clock(fold.silence)),
            )

    def _paint_links(self, painter, colors, offset, top, bottom, tape) -> None:
        """Connect a row that had to move down with the moment it belongs to."""
        painter.setPen(QPen(QColor(colors["muted"]), 1))
        header = self.height() - self._view.viewport().height()
        for row in self._view.model.rows_between(top - 60, bottom + 60):
            middle = row.y + LINE_HEIGHT / 2
            if middle - row.anchor > LINE_HEIGHT / 2 and row.anchor + offset > header:
                painter.drawLine(
                    QPointF(tape.right() + 1, row.anchor + offset),
                    QPointF(tape.right() + self._pad - 4, middle + offset),
                )

    def _paint_times(self, painter, colors, offset, top, bottom) -> None:
        painter.setFont(font(14, QFont.Weight.Medium, condensed=True))
        metrics = QFontMetricsF(painter.font())
        right = self._gutter - 14
        for seconds, y in self._view.model.ticks(top - 10, bottom + 10):
            line = y + offset
            if line < 8 or line > self.height() - 8:
                continue
            painter.setPen(QColor(colors["rule"]))
            painter.drawLine(QPointF(self._gutter - 8, line), QPointF(self._gutter, line))
            painter.setPen(QColor(colors["muted"]))
            text = format_clock(seconds)
            painter.drawText(
                QPointF(
                    right - metrics.horizontalAdvance(text),
                    line + (metrics.ascent() - metrics.descent()) / 2,
                ),
                text,
            )
