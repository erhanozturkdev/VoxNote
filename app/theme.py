"""Visual style shared by every window.

There is one colour family, the red of a recorder's pen, and a neutral grey
scale. Red means recording: the start button, a running recording and sound
that was heard but not written yet. Errors use the same red and always say in
words what is wrong. Everything else, including success, is neutral. The same
tokens exist in a light and a dark variant; the variant follows the operating
system unless the user chose one. See docs/DESIGN_RATIONALE.md.
"""

from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QListView

from app.resources import assets_dir, fonts_dir

log = logging.getLogger(__name__)

LIGHT = {
    "window": "#d9dddd",  # body of the machine
    "paper": "#f8f9f9",  # tape, fields, lists, panels
    "ink": "#182022",  # text, written trace, confirming buttons
    "ink_hover": "#333d40",
    "muted": "#465255",  # secondary text, sound that is not speech
    "rule": "#aab3b4",  # hairlines
    "key": "#c6cccc",  # ordinary buttons
    "key_hover": "#b6bebf",
    "red": "#b80f2a",  # recording and errors
    "red_hover": "#960a20",
    "on_red": "#ffffff",
}

DARK = {
    "window": "#1c2122",
    "paper": "#0c0f10",
    "ink": "#e6eaea",
    "ink_hover": "#c9d0d0",
    "muted": "#a3aeb0",
    "rule": "#424c4e",
    "key": "#30383a",
    "key_hover": "#3d4749",
    "red": "#ff5d69",
    "red_hover": "#ff7f88",
    "on_red": "#24070a",
}

FONT_FAMILY = "Fira Sans"
FONT_CONDENSED = "Fira Sans Condensed"
FONT_FALLBACK = "Segoe UI"
FONT_FILES = (
    "FiraSans-Regular.ttf",
    "FiraSans-Medium.ttf",
    "FiraSans-SemiBold.ttf",
    "FiraSansCondensed-Medium.ttf",
)
_fonts_loaded = False

_STYLE = """
QWidget {{ color: {ink}; font-family: "Fira Sans", "Segoe UI"; font-size: 15px; }}
QMainWindow, QDialog {{ background: {window}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 26px; font-weight: 600; }}
QLabel#muted, QLabel#caption {{ color: {muted}; }}
QLabel#hint {{ color: {muted}; font-size: 14px; }}
QLabel#sectionTitle {{ font-weight: 600; }}
QLabel#placeholder {{ color: {muted}; font-size: 20px; }}
QLabel#timer {{ font-size: 21px; font-weight: 500; }}
QLabel#timer[narrow="true"] {{ font-size: 18px; }}
QLabel#status {{ font-size: 18px; font-weight: 600; }}
QLabel#status[state="recording"], QLabel#status[state="error"] {{ color: {red}; }}
QLabel#fieldError {{ color: {red}; font-size: 14px; }}

QFrame#now {{ border: none; border-top: 2px solid {ink}; }}
QFrame#now[recording="true"] {{ border-top-color: {red}; }}
QFrame#output {{ border: none; border-top: 1px solid {rule}; }}
QFrame#footer {{ border: none; border-top: 2px solid {ink}; }}

QLabel#messageCaption[kind="error"] {{ color: {red}; font-weight: 600; }}
QLabel#messageText[kind="success"], QLabel#messageText[kind="question"] {{ font-weight: 600; }}
QLabel#caption[kind="error"] {{ color: {red}; font-weight: 600; }}

QPushButton {{ background: {key}; border: 2px solid {key}; border-radius: 2px;
    padding: 4px 11px; min-height: 20px; }}
QPushButton:hover {{ background: {key_hover}; border-color: {key_hover}; }}
QPushButton:pressed {{ background: {rule}; border-color: {rule}; }}
QPushButton:focus {{ border-color: {ink}; }}
QPushButton:disabled {{ background: transparent; color: {muted}; border: 1px solid {rule};
    padding: 5px 12px; }}
QPushButton#icon {{ padding: 4px; min-width: 20px; }}
QPushButton#icon:disabled {{ padding: 5px; }}
QPushButton#primary {{ background: {ink}; color: {window}; border-color: {ink};
    font-weight: 600; }}
QPushButton#primary:hover {{ background: {ink_hover}; border-color: {ink_hover}; }}
QPushButton#primary:disabled {{ background: transparent; color: {muted}; border-color: {rule}; }}
QPushButton#head {{ background: {red}; color: {on_red}; border: none; border-radius: 0;
    font-size: 19px; font-weight: 600; padding: 0 6px; }}
QPushButton#head[narrow="true"] {{ font-size: 17px; }}
QPushButton#head:hover {{ background: {red_hover}; }}
QPushButton#head[mode="stop"] {{ background: {ink}; color: {window}; }}
QPushButton#head[mode="stop"]:hover {{ background: {ink_hover}; }}
QPushButton#head:disabled {{ background: {key}; color: {muted}; }}
QPushButton#flat {{ background: transparent; border-color: transparent; padding: 4px 6px; }}
QPushButton#flat:hover {{ background: {key}; }}
QPushButton#flat:focus {{ border-color: {ink}; }}

QFrame#popupPanel {{ background: {paper}; border: 1px solid {ink}; }}
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; padding: 3px 0; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {muted};
    border-radius: 2px; background: {paper}; }}
QCheckBox::indicator:checked {{ background: {ink}; border-color: {ink}; image: url("{check}"); }}
QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid {muted};
    border-radius: 8px; background: {paper}; }}
QRadioButton::indicator:checked {{ width: 6px; height: 6px; border: 5px solid {ink}; }}
QCheckBox:focus, QRadioButton:focus {{ text-decoration: underline; }}
QCheckBox::indicator:focus, QRadioButton::indicator:focus:!checked {{ border: 2px solid {ink};
    width: 12px; height: 12px; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {muted}; }}
QCheckBox::indicator:disabled {{ background: transparent; border-color: {rule}; image: none; }}

QListWidget {{ background: {paper}; border: 1px solid {rule}; padding: 6px; outline: none; }}
QListWidget::item {{ padding: 4px 2px; }}
QListWidget::item:selected {{ background: {key}; color: {ink}; }}
QListWidget::indicator {{ width: 14px; height: 14px; border: 1px solid {muted};
    border-radius: 2px; background: {paper}; }}
QListWidget::indicator:checked {{ background: {ink}; border-color: {ink}; image: url("{check}"); }}
QTextBrowser#help {{ background: transparent; border: none; }}

QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{ background: {paper};
    border: 1px solid {rule}; border-radius: 2px; padding: 4px 8px; min-height: 22px;
    selection-background-color: {ink}; selection-color: {paper}; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 2px solid {ink}; padding: 3px 7px; }}
QComboBox:disabled, QLineEdit:disabled {{ background: transparent; color: {muted}; }}
QLineEdit[invalid="true"] {{ border: 2px solid {red}; padding: 3px 7px; }}
QComboBox {{ combobox-popup: 0; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{arrow}"); width: 12px; height: 12px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::down-button {{ border: none; width: 26px; background: transparent; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover {{ background: {key}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{arrow_up}");
    width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{arrow}");
    width: 10px; height: 10px; }}
QLineEdit {{ placeholder-text-color: {muted}; }}
QComboBox QAbstractItemView {{ background: {paper}; border: 1px solid {ink}; padding: 0;
    outline: none; selection-background-color: {ink}; selection-color: {paper}; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 2px 10px; }}
QComboBox QAbstractItemView::item:hover {{ background: {key}; color: {ink}; }}
QComboBox QAbstractItemView::item:selected {{ background: {ink}; color: {paper}; }}

QTextEdit#transcript {{ background: transparent; border: none; font-size: 17px;
    selection-background-color: {ink}; selection-color: {paper}; }}
QProgressBar {{ background: {key}; border: none; max-height: 4px; min-height: 4px; }}
QProgressBar::chunk {{ background: {ink}; }}

QTabWidget::pane {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {muted}; min-height: 36px; margin: 2px 3px; }}
QScrollBar::handle:vertical:disabled {{ background: transparent; }}
QScrollBar::handle:vertical:hover {{ background: {ink}; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {muted}; min-width: 36px; margin: 3px 2px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {paper}; color: {ink}; border: 1px solid {ink}; padding: 4px; }}
QMenu {{ background: {paper}; border: 1px solid {ink}; padding: 4px 0; }}
QMenu::item {{ padding: 5px 24px; background: transparent; }}
QMenu::item:selected {{ background: {ink}; color: {paper}; }}
QMenu::item:disabled {{ color: {muted}; }}
QMessageBox, QDialogButtonBox {{ dialogbuttonbox-buttons-have-icons: 0; }}
"""


THEME_MODES = ("system", "light", "dark")
_mode = "system"


def set_mode(mode: str) -> None:
    """Choose the appearance: ``system``, ``light`` or ``dark``."""
    global _mode
    _mode = mode if mode in THEME_MODES else "system"


def mode() -> str:
    return _mode


def is_dark() -> bool:
    """Whether the dark variant applies.

    The mode chosen by the user decides; ``system`` follows the operating
    system. The ``VOXNOTE_THEME`` environment variable (``light`` or
    ``dark``) overrides both and is meant for testing.
    """
    forced = os.environ.get("VOXNOTE_THEME", "").lower()
    if forced in ("light", "dark"):
        return forced == "dark"
    if _mode in ("light", "dark"):
        return _mode == "dark"
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def tokens() -> dict[str, str]:
    return DARK if is_dark() else LIGHT


def load_fonts() -> None:
    """Make the bundled typefaces available. A missing file is not an error:
    the system font named in the style sheet is used instead."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    _fonts_loaded = True
    for name in FONT_FILES:
        if QFontDatabase.addApplicationFont(str(fonts_dir() / name)) < 0:
            log.warning("Font file could not be loaded: %s", name)


def font(pixels: int, weight: QFont.Weight = QFont.Weight.Normal, condensed: bool = False) -> QFont:
    """A font for text that is painted instead of styled. Its digits all have
    the same width, so running times do not jitter."""
    families = [FONT_CONDENSED] if condensed else []
    result = QFont()
    result.setFamilies([*families, FONT_FAMILY, FONT_FALLBACK])
    result.setPixelSize(pixels)
    result.setWeight(weight)
    if hasattr(result, "setFeature"):  # Qt 6.7 and later
        result.setFeature(QFont.Tag("tnum"), 1)
    return result


def apply_theme(app: QApplication) -> None:
    load_fonts()
    app.setStyle("Fusion")
    colors = tokens()
    palette = QPalette()
    role = QPalette.ColorRole
    for color_role, token in (
        (role.Window, "window"),
        (role.WindowText, "ink"),
        (role.Base, "paper"),
        (role.AlternateBase, "window"),
        (role.Text, "ink"),
        (role.Button, "key"),
        (role.ButtonText, "ink"),
        (role.Highlight, "ink"),
        (role.HighlightedText, "paper"),
        (role.Link, "ink"),
        (role.LinkVisited, "ink"),
        (role.ToolTipBase, "paper"),
        (role.ToolTipText, "ink"),
        (role.PlaceholderText, "muted"),
    ):
        palette.setColor(color_role, QColor(colors[token]))
    if hasattr(role, "Accent"):  # Qt 6.6 and later; otherwise the system's hue
        palette.setColor(role.Accent, QColor(colors["ink"]))
    app.setPalette(palette)
    variant = "dark" if is_dark() else "light"
    app.setStyleSheet(
        _STYLE.format(
            arrow=(assets_dir() / f"arrow-{variant}.png").as_posix(),
            arrow_up=(assets_dir() / f"arrow-up-{variant}.png").as_posix(),
            check=(assets_dir() / f"check-{variant}.png").as_posix(),
            **colors,
        )
    )


def polish_combos(parent) -> None:
    """Give every combo box below ``parent`` a roomy drop-down list.

    By default the Fusion style opens the list on top of the box, as tall as
    a couple of items and with scroll arrows. With a list view and the style
    sheet above, the list opens below the box, shows up to twelve items at a
    comfortable height and scrolls with a normal scroll bar beyond that.
    """
    for combo in parent.findChildren(QComboBox):
        view = QListView(combo)
        view.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        combo.setView(view)
        combo.setMaxVisibleItems(12)


def refresh_style(widget) -> None:
    """Re-evaluate the style sheet after a dynamic property changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
