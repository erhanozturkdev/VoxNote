"""Small widgets shared by several windows."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionComboBox,
    QStylePainter,
    QTabBar,
    QTabWidget,
    QVBoxLayout,
)

from app.icons import icon, icon_size
from app.theme import font, refresh_style, tokens

_KEYBOARD_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
    Qt.FocusReason.ShortcutFocusReason,
)


def wrap_words(text: str, metrics: QFontMetrics, width: int) -> str:
    """Break ``text`` into lines for controls that cannot do it themselves."""
    lines = [""]
    for word in text.split(" "):
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and metrics.horizontalAdvance(longer) > width:
            lines.append(word)
        else:
            lines[-1] = longer
    return "\n".join(lines)


class WrappingCheckBox(QCheckBox):
    """A check box whose label may take more than one line."""

    # Box, space between box and label, and a little reserve.
    INDICATOR = 30

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self._label = text
        self.setAccessibleName(text)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        self.ensurePolished()
        lines = wrap_words(self._label, self.fontMetrics(), width - self.INDICATOR).count("\n") + 1
        return max(26, lines * self.fontMetrics().lineSpacing() + 8)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.setText(wrap_words(self._label, self.fontMetrics(), self.width() - self.INDICATOR))


class ElidedComboBox(QComboBox):
    """A list whose current entry is shortened instead of cut off."""

    def paintEvent(self, event) -> None:
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        option.currentText = self.fontMetrics().elidedText(
            option.currentText, Qt.TextElideMode.ElideRight, self.width() - 44
        )
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


class ElidedLabel(QLabel):
    """A label that shortens long text and shows all of it as a tooltip."""

    def __init__(self, mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle) -> None:
        super().__init__()
        self._full = ""
        self._mode = mode
        self._hint = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setMinimumWidth(60)

    def set_full_text(self, text: str, hint: str = "") -> None:
        """``hint`` is shown as the tooltip while the text is not shortened."""
        self._full, self._hint = text, hint
        self.setAccessibleName(text)
        self._update()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update()

    def _update(self) -> None:
        metrics = QFontMetrics(self.font())
        shown = metrics.elidedText(self._full, self._mode, max(self.width() - 2, 40))
        self.setText(shown)
        parts = [self._full] if shown != self._full or not self._hint else []
        self.setToolTip("\n".join([*parts, self._hint]).strip())


class HeadButton(QPushButton):
    """The large button at the end of the tape. It fills its cell completely,
    so keyboard focus is shown as a ring inside it. Labels that are too long
    for one line are broken into two."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("head")
        self._label = ""
        self._ring = False
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

    def set_label(self, text: str) -> None:
        self._label = text
        self.setAccessibleName(text)
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        self.ensurePolished()
        metrics = self.fontMetrics()
        text = self._label
        if metrics.horizontalAdvance(text) > self.width() - 20 and " " in text:
            words = text.split(" ")
            text = min(
                (
                    f"{' '.join(words[:n])}\n{' '.join(words[n:])}"
                    for n in range(1, len(words))
                ),
                key=lambda t: max(metrics.horizontalAdvance(line) for line in t.split("\n")),
            )
        self.setText(text)

    def focusInEvent(self, event) -> None:
        # The ring helps people who move through the window with the keyboard;
        # after a click it would only be noise.
        if event.reason() in _KEYBOARD_REASONS:
            self._ring = True
        elif event.reason() == Qt.FocusReason.MouseFocusReason:
            self._ring = False
        super().focusInEvent(event)

    def keyPressEvent(self, event) -> None:
        self._ring = True
        self.update()
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.hasFocus() and self._ring:
            painter = QPainter(self)
            color = "on_red" if self.property("mode") == "start" else "window"
            painter.setPen(QPen(QColor(tokens()[color]), 2))
            painter.drawRect(self.rect().adjusted(5, 5, -5, -5))


class Message(QFrame):
    """Inline message with optional actions, used instead of modal dialogs so
    information never blocks the user.

    ``caption`` is the word before the message ("Error", "Saved:"). A window
    with a hanging column puts it there; otherwise it stands above the text.
    The kind is never expressed by colour alone.
    """

    def __init__(self, closable: bool = True, caption: QLabel | None = None) -> None:
        super().__init__()
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self._body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._body.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(2)
        # A single line stands in the middle of a row of buttons.
        words.setContentsMargins(0, 6, 0, 6)
        self._own_caption = caption is None
        self.caption = caption if caption is not None else QLabel()
        if self._own_caption:
            self.caption.setObjectName("messageCaption")
            words.addWidget(self.caption)
        self.label = QLabel()
        self.label.setObjectName("messageText")
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path = ElidedLabel()
        self.path.setObjectName("messageText")
        words.addWidget(self.label)
        words.addWidget(self.path)
        self._body.addLayout(words, 1)
        self._actions = QHBoxLayout()
        self._actions.setSpacing(8)
        self._body.addLayout(self._actions)
        outer.addLayout(self._body, 1)
        self.buttons: list[QPushButton] = []
        self.close_button = QPushButton()
        self.close_button.setObjectName("icon")
        self.close_button.clicked.connect(self.hide)
        self.close_button.setVisible(closable)
        outer.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        self.hide()

    def show_message(
        self, text: str, kind: str = "info", actions=(), caption: str = "", path: bool = False
    ) -> None:
        """``actions`` is a sequence of ``(label, primary, callback)``. With
        ``path`` the text is a file path that must not be wrapped."""
        self.close_button.setIcon(icon("close"))
        self.close_button.setIconSize(icon_size())
        self.caption.setText(caption)
        if self._own_caption:
            self.caption.setVisible(bool(caption))
        self.label.setVisible(not path)
        self.path.setVisible(path)
        if path:
            self.path.set_full_text(text)
        self.label.setText(text)
        for widget in (self.caption, self.label, self.path):
            widget.setProperty("kind", kind)
            refresh_style(widget)

        for button in self.buttons:
            self._actions.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons = []
        for label, primary, callback in actions:
            button = QPushButton(label)
            if primary:
                button.setObjectName("primary")
            button.clicked.connect(callback)
            self._actions.addWidget(button)
            self.buttons.append(button)
        self.setAccessibleName(f"{caption} {text}".strip())
        self.show()
        # The width is only known after the surrounding layout has made room,
        # and decides where the actions go. Settle both before painting.
        for _ in range(2):
            if self.parentWidget() and self.parentWidget().layout():
                self.parentWidget().layout().activate()
            self._arrange()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self) -> None:
        """Put the actions beside a text of one line, otherwise below it."""
        needed = sum(button.sizeHint().width() + 8 for button in self.buttons)
        if self.close_button.isVisibleTo(self):
            needed += 40
        needed += self.label.fontMetrics().horizontalAdvance(self.label.text()) + 16
        beside = not self.buttons or needed <= self.width()
        self._body.setDirection(
            QBoxLayout.Direction.LeftToRight if beside else QBoxLayout.Direction.TopToBottom
        )
        self._body.setSpacing(10 if beside else 2)
        self._body.setAlignment(
            self._actions,
            Qt.AlignmentFlag.AlignRight if beside else Qt.AlignmentFlag.AlignLeft,
        )


class SideTabBar(QTabBar):
    """Tabs in a column with horizontal text."""

    WIDTH = 176
    HEIGHT = 44

    def __init__(self) -> None:
        super().__init__()
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setMouseTracking(True)
        self._ring = False

    def _font(self) -> QFont:
        return font(17)

    def tabSizeHint(self, index: int) -> QSize:
        # A long title is broken into two lines.
        lines = self._lines(index).count("\n") + 1
        return QSize(self.WIDTH, self.HEIGHT + (lines - 1) * 22)

    def minimumTabSizeHint(self, index: int) -> QSize:
        return self.tabSizeHint(index)

    def _lines(self, index: int) -> str:
        return wrap_words(self.tabText(index), QFontMetrics(self._font()), self.WIDTH - 32)

    def focusInEvent(self, event) -> None:
        self._ring = event.reason() in _KEYBOARD_REASONS
        super().focusInEvent(event)

    def keyPressEvent(self, event) -> None:
        self._ring = True
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        colors = tokens()
        painter = QPainter(self)
        painter.setFont(self._font())
        pointer = self.mapFromGlobal(self.cursor().pos())
        for index in range(self.count()):
            rect = self.tabRect(index)
            selected = index == self.currentIndex()
            if selected:
                painter.fillRect(rect, QColor(colors["ink"]))
            elif rect.contains(pointer) and self.underMouse():
                painter.fillRect(rect, QColor(colors["key"]))
            painter.setPen(QColor(colors["paper" if selected else "ink"]))
            painter.drawText(
                rect.adjusted(16, 0, -8, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._lines(index),
            )
            if selected and self._ring and self.hasFocus():
                painter.setPen(QPen(QColor(colors["paper"]), 2))
                painter.drawRect(rect.adjusted(4, 4, -4, -4))


class SideTabs(QTabWidget):
    """Tab widget whose tabs stand on a column of paper at the left edge."""

    def __init__(self) -> None:
        super().__init__()
        self.setTabBar(SideTabBar())
        self.setTabPosition(QTabWidget.TabPosition.West)
        self.setDocumentMode(True)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(
            QRect(QPoint(0, 0), QSize(SideTabBar.WIDTH, self.height())),
            QColor(tokens()["paper"]),
        )


class Footer(QFrame):
    """Last row of a dialog: the confirming button stands under the column of
    tabs, everything else to the right of it."""

    HEIGHT = 60

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("footer")
        self.setFixedHeight(self.HEIGHT)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 20, 0)
        self.row.setSpacing(8)

    def set_head(self, text: str) -> HeadButton:
        button = HeadButton()
        button.setProperty("mode", "stop")
        button.setProperty("narrow", "true")
        button.setFixedWidth(SideTabBar.WIDTH)
        button.set_label(text)
        self.row.addWidget(button)
        self.row.addSpacing(12)
        return button


def ask(parent, title: str, text: str, buttons, default) -> QMessageBox.StandardButton:
    """A modal question without the coloured pictogram of the platform."""
    box = QMessageBox(QMessageBox.Icon.NoIcon, title, text, buttons, parent)
    box.setDefaultButton(default)
    return QMessageBox.StandardButton(box.exec())
