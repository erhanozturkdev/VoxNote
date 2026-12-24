"""Main application window."""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from itertools import pairwise
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME
from app.audio_recorder import AudioError, list_input_devices
from app.content_panel import ContentPanel
from app.export_manager import ExportError, check_directory
from app.exporters import EXPORTERS
from app.filename_template import render_filename
from app.i18n import has, set_language, tr
from app.icons import clear_cache, icon_size, set_button_icon
from app.language_names import language_list
from app.logging_config import log_file
from app.motion import reduced_motion
from app.recording_controller import AppState, RecordingController
from app.settings_manager import Settings, SettingsManager
from app.strip import MAX_TEXT_WIDTH, SoundStrip, TranscriptView
from app.theme import (
    THEME_MODES,
    apply_theme,
    font,
    polish_combos,
    refresh_style,
    set_mode,
)
from app.transcript_models import format_clock
from app.widgets import ElidedComboBox, ElidedLabel, HeadButton, Message, ask

log = logging.getLogger(__name__)

# Widths of the columns: times, tape, space before the text, right margin.
GEOMETRY = (104, 208, 28, 24)
GEOMETRY_NARROW = (88, 176, 20, 16)
NARROW_BELOW = 880
# Extra width beyond this goes to the outer edges, so on a large screen the
# controls stay together and lines stay short. See docs/DESIGN_RATIONALE.md.
MAX_CONTENT_WIDTH = GEOMETRY[0] + GEOMETRY[1] + GEOMETRY[2] + MAX_TEXT_WIDTH + GEOMETRY[3]

# Milliseconds between two steps of the tape: one pixel at a time, or once a
# second if the user asked the system for less motion.
TICK_MS = 100
TICK_MS_REDUCED = 1000


def error_text(code: str, detail: str = "") -> str:
    """Localized, user-facing message for an error code."""
    key = f"error.{code}"
    if not has(key):
        key = "error.unknown"
    return tr(key, detail=detail, log=str(log_file()))


def reveal_in_file_manager(path: Path) -> None:
    """Open the folder containing ``path`` and select the file if possible."""
    if sys.platform == "win32" and path.is_file():
        try:
            subprocess.Popen(["explorer", "/select,", str(path)])
            return
        except OSError:
            pass
    folder = path if path.is_dir() else path.parent
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def device_text(info) -> str:
    """Short description of the device used for recognition."""
    if info.device == "cuda":
        return tr("device.gpu", compute_type=info.compute_type)
    return tr("device.cpu", compute_type=info.compute_type)


class MainWindow(QMainWindow):
    def __init__(self, controller: RecordingController, settings_manager: SettingsManager) -> None:
        super().__init__()
        self.controller = controller
        self.settings_manager = settings_manager
        self._close_when_idle = False
        self._speech = False
        self._pending_seconds = 0.0
        self._started_at = 0.0
        self._refocus_record = False
        # Messages are stored as (kind, key, values, actions) so they can be
        # re-rendered when the interface language changes.
        self._banner_state: tuple | None = None
        self._result_state: tuple | None = None
        # Created by enable_desktop_integration(); absent in tests.
        self.dock = None
        self.hotkeys = None

        self._build_ui()
        polish_combos(self)
        self._connect()
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS_REDUCED if reduced_motion() else TICK_MS)
        self._timer.timeout.connect(self._update_timer)

        self.retranslate()
        self.refresh_devices()
        self._update_controls()
        self.setMinimumSize(720, 580)
        self.resize(920, 740)
        self._apply_geometry()
        self.record_button.setFocus()

    @property
    def settings(self) -> Settings:
        return self.controller.settings

    # -- construction ----------------------------------------------------

    def _icon_button(self, name: str) -> QPushButton:
        button = QPushButton()
        button.setProperty("iconName", name)
        button.setIconSize(icon_size())
        button.setObjectName("icon")
        return button

    def _build_ui(self) -> None:
        """Past, present and future from top to bottom: the tape with the
        transcript, the "now" line with everything that happens at this
        moment, and below it where the document will go."""
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)

        # Past: tape and transcript
        self.transcript_view = TranscriptView()
        self.strip = SoundStrip(self.transcript_view)
        past = QHBoxLayout()
        past.setSpacing(0)
        past.addWidget(self.strip)
        right = QVBoxLayout()
        right.setSpacing(0)
        self._header = QHBoxLayout()
        self._header.setSpacing(8)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addStretch(1)
        self.languages_label = ElidedLabel(Qt.TextElideMode.ElideRight)
        self.restriction_label = ElidedLabel(Qt.TextElideMode.ElideRight)
        self.restriction_label.setObjectName("hint")
        names.addWidget(self.languages_label)
        names.addWidget(self.restriction_label)
        names.addStretch(1)
        self.theme_button = QPushButton()
        self.help_button = QPushButton()
        self.settings_button = QPushButton()
        self._header.addLayout(names, 1)
        for button in (self.theme_button, self.help_button, self.settings_button):
            self._header.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        right.addLayout(self._header)
        self._banner_row = QHBoxLayout()
        self.banner = Message()
        self._banner_row.addWidget(self.banner)
        right.addLayout(self._banner_row)
        right.addWidget(self.transcript_view, 1)
        past.addLayout(right, 1)
        root.addLayout(past, 1)

        # Now: timer, record button, status and microphone
        self._now = QFrame()
        self._now.setObjectName("now")
        self._now.setFixedHeight(90)
        row = QHBoxLayout(self._now)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.timer_label = QLabel("00:00:00")
        self.timer_label.setObjectName("timer")
        self.timer_label.setFont(font(21))  # digits of equal width
        self.timer_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.timer_label.setContentsMargins(0, 0, 11, 0)
        self.record_button = HeadButton()
        row.addWidget(self.timer_label)
        row.addWidget(self.record_button)
        self._now_column = QVBoxLayout()
        self._now_column.setSpacing(6)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        self.copy_button = QPushButton()
        self.save_as_button = QPushButton()
        self.save_button = QPushButton()
        self.save_button.setObjectName("primary")
        line.addWidget(self.status_label, 1)
        line.addWidget(self.copy_button)
        line.addWidget(self.save_as_button)
        line.addWidget(self.save_button)
        self._now_column.addLayout(line)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.mic_label = QLabel()
        self.mic_combo = ElidedComboBox()
        self.mic_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.mic_combo.setMinimumContentsLength(14)
        self.mic_combo.setMaximumWidth(420)
        self.mic_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.mic_label.setBuddy(self.mic_combo)
        self.mic_refresh = self._icon_button("refresh")
        line.addWidget(self.mic_label)
        line.addWidget(self.mic_combo, 1)
        line.addWidget(self.mic_refresh)
        line.addStretch(0)
        self._now_column.addLayout(line)
        row.addLayout(self._now_column, 1)
        root.addWidget(self._now)

        # Future: name, folder and form of the document
        self._output = QFrame()
        self._output.setObjectName("output")
        grid = QGridLayout(self._output)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        self._output_grid = grid

        def caption() -> QLabel:
            label = QLabel()
            label.setObjectName("caption")
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
            return label

        self.filename_label = caption()
        self.filename_hint = ElidedLabel()
        self.filename_hint.setMinimumHeight(32)
        self.result_banner = Message(closable=False, caption=self.filename_label)
        grid.addWidget(self.filename_label, 0, 0)
        grid.addWidget(self.filename_hint, 0, 1)
        grid.addWidget(self.result_banner, 0, 1)

        self.folder_label = caption()
        self.folder_value = ElidedLabel()
        self.open_folder_button = self._icon_button("folder-open")
        self.folder_button = QPushButton()
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(self.folder_value, 1)
        line.addWidget(self.open_folder_button)
        line.addWidget(self.folder_button)
        grid.addWidget(self.folder_label, 2, 0)
        grid.addLayout(line, 2, 1)

        self.format_label = caption()
        self.format_combo = QComboBox()
        for format_id, exporter in EXPORTERS.items():
            self.format_combo.addItem(exporter.label, format_id)
        self.format_label.setBuddy(self.format_combo)
        self.content_button = QPushButton()
        self.content_panel: ContentPanel | None = None
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(self.format_combo)
        line.addStretch(1)
        line.addWidget(self.content_button)
        grid.addWidget(self.format_label, 3, 0)
        grid.addLayout(line, 3, 1)

        # Speech model on the left; short confirmations take its place.
        self.status_message = QLabel()
        self.status_message.setWordWrap(True)
        self._message_timer = QTimer(self)
        self._message_timer.setSingleShot(True)
        self._message_timer.timeout.connect(self._end_flash)
        self.model_progress = QProgressBar()
        self.model_progress.setRange(0, 0)
        self.model_progress.setFixedWidth(60)
        self.model_progress.setTextVisible(False)
        self.model_label = ElidedLabel(Qt.TextElideMode.ElideRight)
        self.model_label.setObjectName("hint")
        self.autosave_check = QCheckBox()
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(self.model_progress)
        line.addWidget(self.model_label, 1)
        line.addWidget(self.status_message, 1)
        line.addSpacing(4)
        line.addWidget(self.autosave_check)
        self.status_message.hide()
        grid.addLayout(line, 4, 1)
        root.addWidget(self._output)

        order = (
            self.record_button,
            self.mic_combo,
            self.mic_refresh,
            self.copy_button,
            self.save_as_button,
            self.save_button,
            self.transcript_view,
            self.open_folder_button,
            self.folder_button,
            self.format_combo,
            self.content_button,
            self.autosave_check,
            self.theme_button,
            self.help_button,
            self.settings_button,
        )
        for first, second in pairwise(order):
            self.setTabOrder(first, second)

    # -- layout ----------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_geometry()

    def _apply_geometry(self) -> None:
        """Fit the columns to the width of the window."""
        width = self.width()
        narrow = width < NARROW_BELOW
        gutter, tape, pad, margin = GEOMETRY_NARROW if narrow else GEOMETRY
        spare = max(0, width - MAX_CONTENT_WIDTH)
        gutter += spare // 2
        margin += spare - spare // 2
        self.strip.set_geometry(gutter, tape, pad)
        self.timer_label.setFixedWidth(gutter)
        self.record_button.setFixedWidth(tape)
        self._header.setContentsMargins(0, 8, margin, 8)
        self._banner_row.setContentsMargins(0, 4, margin, 10)
        self._now_column.setContentsMargins(pad, 8, margin, 8)
        self._output_grid.setContentsMargins(0, 10, margin, 10)
        for label in (self.filename_label, self.folder_label, self.format_label):
            label.setFixedWidth(gutter + tape + pad)
            label.setContentsMargins(8, 6, pad + 12, 0)
        for widget in (self.timer_label, self.record_button):
            if widget.property("narrow") != ("true" if narrow else "false"):
                widget.setProperty("narrow", "true" if narrow else "false")
                refresh_style(widget)
        self._label_header_buttons(narrow)
        self._fit_now_line()

    def _label_header_buttons(self, narrow: bool) -> None:
        """In a narrow window appearance and help are reduced to icons, so
        there is room for the languages. Their names stay in the tooltip."""
        for button, icon_name, text in (
            (self.theme_button, f"theme-{self.settings.theme}", tr(f"theme.{self.settings.theme}")),
            (self.help_button, "help", tr("main.help")),
        ):
            self._name_button(button, "icon" if narrow else "")
            button.setText("" if narrow else text)
            if narrow:
                set_button_icon(button, icon_name)
            else:
                button.setIcon(QIcon())

    def _connect(self) -> None:
        c = self.controller
        c.state_changed.connect(self._on_state_changed)
        c.model_status.connect(self._on_model_status)
        c.model_download_progress.connect(self._on_model_download_progress)
        c.model_failed.connect(self._on_model_failed)
        c.device_changed.connect(lambda _info: self._update_model_label())
        c.segments_added.connect(self._on_segments_added)
        c.languages_changed.connect(self._on_languages_changed)
        c.session_reset.connect(self._on_session_reset)
        c.level.connect(self._on_level)
        c.speech_active.connect(self._on_speech_active)
        c.pending_changed.connect(self._on_pending_changed)
        c.notice.connect(self._on_notice)
        c.saved.connect(self._on_saved)
        c.error.connect(self._on_error)

        self.record_button.clicked.connect(self._on_record_clicked)
        self.settings_button.clicked.connect(self.open_settings)
        self.help_button.clicked.connect(self.open_help)
        self.theme_button.clicked.connect(self.cycle_theme)
        # In "system" mode, follow the operating system while running.
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_system_scheme_changed)
        except AttributeError:
            pass  # older Qt versions have no such signal
        self.mic_refresh.clicked.connect(lambda: self.refresh_devices(rescan=True))
        self.mic_combo.activated.connect(self._on_mic_selected)
        self.format_combo.activated.connect(self._on_format_selected)
        self.folder_button.clicked.connect(self.choose_folder)
        self.copy_button.clicked.connect(self.copy_transcript)
        self.open_folder_button.clicked.connect(self.open_folder)
        self.save_button.clicked.connect(self.save_now)
        self.save_as_button.clicked.connect(self.save_as)
        self.content_button.clicked.connect(self.show_content_panel)
        self.autosave_check.toggled.connect(self._on_autosave_toggled)

        # Shortcuts for frequent users; each one is also shown in a tooltip.
        for sequence, slot in (
            ("Ctrl+R", self.start_recording),
            ("Ctrl+E", self.stop_recording),
            ("Ctrl+,", self.open_settings),
            ("F1", self.open_help),
            ("Ctrl+T", self.cycle_theme),
            ("Ctrl+Shift+S", self.save_as),
            ("Ctrl+Shift+C", self.copy_transcript),
            ("Ctrl+O", self.open_folder),
        ):
            QShortcut(QKeySequence(sequence), self, activated=slot)

    # -- texts and icons -------------------------------------------------

    def _apply_icons(self) -> None:
        for button in self.findChildren(QPushButton):
            name = button.property("iconName")
            if name:
                set_button_icon(button, name)

    def retranslate(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.settings_button.setText(tr("main.settings"))
        self.settings_button.setToolTip(tr("main.settings.tip", shortcut="Ctrl+,"))
        self.help_button.setToolTip(tr("main.help.tip", shortcut="F1"))
        theme_name = tr(f"theme.{self.settings.theme}")
        self.theme_button.setToolTip(tr("main.theme.tip", mode=theme_name, shortcut="Ctrl+T"))
        self.theme_button.setAccessibleName(tr("main.theme.tip", mode=theme_name, shortcut="Ctrl+T"))
        self.mic_label.setText(tr("main.microphone"))
        self.mic_refresh.setToolTip(tr("main.refresh.tip"))
        self.mic_refresh.setAccessibleName(tr("main.refresh"))
        self.strip.setToolTip(tr("strip.tip"))
        self.strip.setAccessibleName(tr("strip.name"))
        self.strip.setAccessibleDescription(tr("strip.tip"))
        self.transcript_view.set_placeholder(tr("main.transcript.placeholder"))
        self.transcript_view.setAccessibleName(tr("main.transcript"))
        self.transcript_view.show_times = self.settings.include_timestamps
        self.copy_button.setAccessibleName(tr("main.copy"))
        self.copy_button.setToolTip(tr("main.copy.tip", shortcut="Ctrl+Shift+C"))
        self.folder_label.setText(tr("main.folder"))
        self.folder_button.setText(tr("main.folder.change"))
        self.folder_button.setToolTip(tr("main.folder.change.tip"))
        self.format_label.setText(tr("main.format"))
        self.open_folder_button.setToolTip(tr("main.open_folder.tip", shortcut="Ctrl+O"))
        self.open_folder_button.setAccessibleName(tr("main.open_folder"))
        self.save_button.setText(tr("main.save"))
        self.save_button.setToolTip(tr("main.save.tip"))
        self.save_as_button.setText(tr("main.save_as"))
        self.save_as_button.setToolTip(tr("main.save_as.tip", shortcut="Ctrl+Shift+S"))
        self.autosave_check.setText(tr("main.autosave"))
        self.autosave_check.setToolTip(tr("main.autosave.tip"))
        self.autosave_check.blockSignals(True)
        self.autosave_check.setChecked(self.settings.auto_save)
        self.autosave_check.blockSignals(False)
        self.content_button.setText(tr("main.content"))
        self.content_button.setToolTip(tr("main.content.tip"))
        self.content_panel = None  # rebuilt in the current language when opened
        if self.dock is not None:
            self.dock.refresh()
        self.banner.close_button.setToolTip(tr("main.dismiss"))
        self.banner.close_button.setAccessibleName(tr("main.dismiss"))
        self.timer_label.setAccessibleName(tr("main.elapsed"))
        self.timer_label.setToolTip(tr("main.elapsed"))
        self.help_button.setAccessibleName(tr("main.help"))
        self._label_header_buttons(self.width() < NARROW_BELOW)
        self._apply_icons()
        self._refresh_default_device_text()
        self._update_output_fields()
        self._update_languages()
        self._update_model_label()
        self._update_controls()
        if self._banner_state:
            self._show_banner(*self._banner_state)
        if self._result_state:
            self._show_result(*self._result_state)

    def _flash(self, text: str, milliseconds: int = 4000) -> None:
        """Show a short confirmation in place of the speech model."""
        self.status_message.setText(text)
        self.status_message.show()
        self.model_label.hide()
        self._message_timer.stop()
        if milliseconds:
            self._message_timer.start(milliseconds)

    def _end_flash(self) -> None:
        self.status_message.hide()
        self.status_message.clear()
        self.model_label.show()

    def _render(self, key: str, values: dict) -> str:
        if key in ("@error", "@model"):
            return error_text(values["code"], values.get("detail", ""))
        return tr(key, **values)

    def _actions(self, specs) -> list:
        """Turn ``(label key, primary, callback)`` into translated actions."""
        return [(tr(label_key), primary, callback) for label_key, primary, callback in specs]

    def _show_banner(self, kind: str, key: str, values: dict, actions=()) -> None:
        self._banner_state = (kind, key, values, actions)
        caption = tr("state.error") if kind == "error" else ""
        self.banner.show_message(self._render(key, values), kind, self._actions(actions), caption)

    def _show_result(self, kind: str, key: str, values: dict, actions=()) -> None:
        """Show how the session ended, in the place of the file name."""
        self._result_state = (kind, key, values, actions)
        is_path = key == "result.saved"
        if is_path:
            text, caption = values["path"], tr(key, path="").strip()
        else:
            text = self._render(key, values)
            caption = tr("state.error") if kind == "error" else ""
        self.filename_hint.hide()
        self.result_banner.show_message(text, kind, self._actions(actions), caption, is_path)

    def _clear_result(self) -> None:
        self._result_state = None
        self.result_banner.hide()
        self.filename_label.setProperty("kind", "")
        refresh_style(self.filename_label)
        self.filename_hint.show()
        self._update_output_fields()

    def _clear_banner(self) -> None:
        self._banner_state = None
        self.banner.hide()

    # -- devices and output fields ---------------------------------------

    def _refresh_default_device_text(self) -> None:
        if self.mic_combo.count():
            self.mic_combo.setItemText(0, tr("main.microphone.default"))

    def refresh_devices(self, rescan: bool = False) -> None:
        if self.controller.is_busy:
            return
        self.mic_combo.blockSignals(True)
        self.mic_combo.clear()
        self.mic_combo.addItem(tr("main.microphone.default"), "")
        try:
            devices = list_input_devices(refresh=rescan)
        except AudioError as exc:
            devices = []
            self._show_banner("error", "@error", {"code": exc.code, "detail": exc.detail})
        for device in devices:
            self.mic_combo.addItem(device.name, device.name)
        index = self.mic_combo.findData(self.settings.microphone)
        self.mic_combo.setCurrentIndex(max(index, 0))
        self.mic_combo.blockSignals(False)
        if not devices and not self._banner_state:
            self._show_banner("warning", "@error", {"code": "no_microphone"})
        elif devices and self._banner_state and self._banner_state[2].get("code") == "no_microphone":
            self._clear_banner()
        if rescan and devices:
            self._flash(tr("main.refresh.done", count=len(devices)), 4000)

    def _update_output_fields(self) -> None:
        self.folder_value.set_full_text(str(self.settings.resolved_save_directory()))
        index = self.format_combo.findData(self.settings.export_format)
        self.format_combo.setCurrentIndex(max(index, 0))
        example = render_filename(self.settings.filename_template, self.controller.session)
        extension = EXPORTERS[self.settings.export_format].extension
        # Before anything was recorded the name is only an example.
        in_session = self.controller.is_busy or self.controller.has_transcript
        key = "main.filename_hint" if in_session else "main.filename_example"
        self.filename_hint.set_full_text(f"{example}.{extension}")
        if self._result_state is None:
            self.filename_label.setText(tr(key, name="").strip())

    def _persist(self) -> None:
        try:
            self.settings_manager.save(self.settings)
        except OSError as exc:
            log.exception("Settings could not be saved")
            self._show_banner("warning", "error.settings_save_failed", {"detail": str(exc)})

    def _on_mic_selected(self, index: int) -> None:
        self.settings.microphone = self.mic_combo.itemData(index) or ""
        self._persist()

    def _on_format_selected(self, index: int) -> None:
        self.settings.export_format = self.format_combo.itemData(index)
        self._persist()
        self._update_output_fields()

    def choose_folder(self) -> None:
        if self.controller.state is AppState.SAVING:
            return
        start = self.settings.resolved_save_directory()
        while not start.exists() and start != start.parent:
            start = start.parent
        chosen = QFileDialog.getExistingDirectory(self, tr("main.folder.dialog"), str(start))
        if not chosen:
            return
        try:
            check_directory(Path(chosen))
        except ExportError as exc:
            self._show_result("error", "@error", {"code": exc.code, "detail": exc.detail})
            return
        self.settings.save_directory = chosen
        self._persist()
        self._update_output_fields()
        self._flash(tr("main.folder.changed"), 4000)

    # -- recording -------------------------------------------------------

    def start_recording(self) -> None:
        if not self.controller.can_start:
            if not self.controller.is_busy:
                self._come_forward()  # the window says what it is waiting for
            return
        if self.controller.has_unsaved_transcript:
            self._come_forward()
            answer = ask(
                self,
                tr("dialog.unsaved.title"),
                tr("dialog.unsaved.text"),
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        # Find out about an unusable folder before the user speaks, not after.
        try:
            check_directory(self.settings.resolved_save_directory(), create=True)
        except ExportError as exc:
            self._come_forward()
            self._show_banner(
                "error",
                "@error",
                {"code": exc.code, "detail": exc.detail},
                (("main.folder.change", True, self.choose_folder),),
            )
            return
        self._clear_banner()
        self._clear_result()
        self.controller.start()

    def stop_recording(self) -> None:
        self.controller.stop()

    def _on_record_clicked(self) -> None:
        """Start and Stop share one button, so a double click on Start must
        not end the recording it has just begun."""
        if not self.controller.can_stop:
            self.start_recording()
        elif time.monotonic() - self._started_at > QApplication.doubleClickInterval() / 1000:
            self.stop_recording()

    def _on_state_changed(self, state: AppState) -> None:
        recording = state is AppState.RECORDING
        if recording:
            self._started_at = time.monotonic()
            self._timer.start()
        else:
            if self._timer.isActive() and state is AppState.PROCESSING:
                self._update_timer()
            self._timer.stop()
        self.strip.set_live(recording)
        if state in (AppState.COMPLETED, AppState.ERROR) and self.controller.session.duration_seconds:
            duration = self.controller.session.duration_seconds
            self.timer_label.setText(format_clock(duration))
            self.transcript_view.finish(duration)
        self._update_controls()
        self._update_output_fields()
        if self._close_when_idle and not self.controller.is_busy:
            if state is AppState.COMPLETED:
                self.close()
            else:
                self._close_when_idle = False  # saving failed; keep the window open

    def _update_timer(self) -> None:
        elapsed = self._elapsed()
        self.timer_label.setText(format_clock(elapsed))
        self.transcript_view.set_now(elapsed)

    def _elapsed(self) -> float:
        return max(0.0, time.monotonic() - self.controller.started_monotonic)

    def _update_controls(self) -> None:
        c = self.controller
        state = c.state
        idle = not c.is_busy
        self._update_record_button()

        self.mic_combo.setEnabled(idle)
        self.mic_refresh.setEnabled(idle)
        self.format_combo.setEnabled(state is not AppState.SAVING)
        self.folder_button.setEnabled(state is not AppState.SAVING)
        self.settings_button.setEnabled(idle)
        self.copy_button.setEnabled(c.has_transcript)
        self.save_as_button.setEnabled(idle and c.has_transcript)
        self.save_as_button.setVisible(idle and c.has_transcript and not self._asking)
        # "Save" is only offered when the automatic save did not happen, and
        # not a second time next to the question whether to save.
        self.save_button.setVisible(idle and c.has_unsaved_transcript and not self._asking)
        self.transcript_view.show_placeholder(idle and not c.session.segments)

        text = tr(f"state.{state.value}")
        if state is AppState.RECORDING and self._speech:
            text = tr("state.recording.speech")
        elif state is AppState.PROCESSING and self._pending_seconds >= 1:
            text = tr("state.processing.pending", seconds=int(self._pending_seconds))
        self.status_label.setText(text)
        self.status_label.setAccessibleName(tr("main.status", status=text))
        if self.status_label.property("state") != state.value:
            self.status_label.setProperty("state", state.value)
            refresh_style(self.status_label)
            self._now.setProperty("recording", state is AppState.RECORDING)
            refresh_style(self._now)

        self._fit_now_line()

    def _fit_now_line(self) -> None:
        """The status is never cut off. Where it and the buttons do not fit
        side by side, copying is reduced to its icon."""
        self.copy_button.setText(tr("main.copy"))
        self.copy_button.setIcon(QIcon())
        self._name_button(self.copy_button, "")
        margins = self._now_column.contentsMargins()
        available = self.width() - self.timer_label.width() - self.record_button.width()
        available -= margins.left() + margins.right()
        self.status_label.ensurePolished()
        needed = self.status_label.sizeHint().width()
        for button in (self.copy_button, self.save_as_button, self.save_button):
            if button.isVisibleTo(self._now):
                needed += button.sizeHint().width() + 8
        if needed > available:
            self._name_button(self.copy_button, "icon")
            self.copy_button.setText("")
            set_button_icon(self.copy_button, "copy")

    def _name_button(self, button: QPushButton, name: str) -> None:
        if button.objectName() != name:
            button.setObjectName(name)
            refresh_style(button)

    @property
    def _asking(self) -> bool:
        """Whether the question about saving is on screen."""
        return self._result_state is not None and self._result_state[1] == "notice.save_prompt"

    def _update_record_button(self) -> None:
        c, button = self.controller, self.record_button
        stop = c.can_stop
        enabled = stop or c.can_start
        if not enabled and self.focusWidget() is button:
            # A disabled button loses the keyboard focus to whatever comes
            # next. Park it on the transcript and take it back afterwards.
            self._refocus_record = True
            self.transcript_view.setFocus()
        button.setEnabled(enabled)
        if enabled and self._refocus_record:
            self._refocus_record = False
            if self.focusWidget() is self.transcript_view:
                button.setFocus()
        button.set_label(tr("main.stop") if stop else tr("main.start"))
        if button.property("mode") != ("stop" if stop else "start"):
            button.setProperty("mode", "stop" if stop else "start")
            refresh_style(button)
        if stop:
            button.setToolTip(tr("main.stop.tip", shortcut="Ctrl+E"))
        elif enabled:
            button.setToolTip(tr("main.start.tip", shortcut="Ctrl+R"))
        elif not c.model_ready and not c.is_busy:
            button.setToolTip(tr("main.start.tip.model"))
        else:
            button.setToolTip(tr("main.start.tip.busy"))

    def _on_level(self, peak: float) -> None:
        # The level is only stored here; the timer paints it.
        if self.controller.can_stop:
            self.transcript_view.model.add_level(self._elapsed(), peak)
            self.strip.set_level(peak)

    def _on_speech_active(self, active: bool) -> None:
        self._speech = active
        now = self.transcript_view.model.now
        if self.controller.can_stop:
            now = max(now, self._elapsed())
        self.transcript_view.model.set_speech(now, active)
        self._update_controls()

    def _on_pending_changed(self, seconds: float) -> None:
        self._pending_seconds = seconds
        if seconds <= 0:
            self.transcript_view.model.all_processed()
            self.strip.update()
        if self.controller.state is AppState.PROCESSING:
            self._update_controls()

    # -- document content ------------------------------------------------

    def show_content_panel(self) -> None:
        """Open the panel that decides what saved documents contain."""
        if self.content_panel is None:
            self.content_panel = ContentPanel(self.settings, self)
            self.content_panel.changed.connect(self._on_content_changed)
        panel = self.content_panel
        panel.load()
        panel.adjustSize()
        anchor = self.content_button.mapToGlobal(self.content_button.rect().topRight())
        panel.move(anchor.x() - panel.width(), anchor.y() - panel.height() - 6)
        panel.show()

    def _on_content_changed(self) -> None:
        self._persist()
        self._rebuild_transcript()  # the preview follows the timestamp option

    def _rebuild_transcript(self) -> None:
        self.transcript_view.show_times = self.settings.include_timestamps
        self.transcript_view.restyle()

    # -- desktop integration ---------------------------------------------

    def toggle_recording(self) -> None:
        """Start a recording, or stop the one in progress."""
        if self.controller.can_stop:
            self.stop_recording()
        else:
            self.start_recording()

    def _come_forward(self) -> None:
        """Show the window if the user is in another program. Recording can be
        started from there, and somebody who is not told that it did not start
        or has ended keeps talking for nothing."""
        if QApplication.activeWindow() is None:
            self.bring_to_front()

    def _ask_for_attention(self) -> None:
        """Mark the taskbar entry. For news that can wait."""
        if QApplication.activeWindow() is None:
            QApplication.alert(self)

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def enable_desktop_integration(self) -> None:
        """Create the edge bar and the global hotkey. Called once at start-up."""
        from app.global_hotkeys import GlobalHotkeys

        self.hotkeys = GlobalHotkeys(QApplication.instance())
        self.hotkeys.toggle_recording.connect(self.toggle_recording)
        self._apply_integration_settings()

    def _apply_integration_settings(self) -> None:
        if self.hotkeys is None:
            return
        from app.dock import EdgeDock
        from app.global_hotkeys import TOGGLE_RECORDING

        if self.settings.global_hotkeys:
            if not self.hotkeys.enable():
                self._show_banner(
                    "warning", "notice.hotkey_unavailable", {"shortcut": TOGGLE_RECORDING[3]}
                )
        else:
            self.hotkeys.disable()

        edge = self.settings.dock_edge
        if edge == "off":
            if self.dock is not None:
                self.dock.close()
                self.dock.deleteLater()
                self.dock = None
        elif self.dock is None:
            self.dock = EdgeDock(self.controller, edge)
            self.dock.start_requested.connect(self.start_recording)
            self.dock.stop_requested.connect(self.stop_recording)
            self.dock.show_window_requested.connect(self.bring_to_front)
            self.dock.show()
        else:
            self.dock.set_edge(edge)

    # -- appearance ------------------------------------------------------

    def apply_appearance(self) -> None:
        """Re-style everything for the current theme mode."""
        set_mode(self.settings.theme)
        apply_theme(QApplication.instance())
        clear_cache()
        self.retranslate()
        # The transcript carries its colours inline, so it is rendered again.
        self._rebuild_transcript()

    def cycle_theme(self) -> None:
        """Switch between system, light and dark appearance."""
        current = THEME_MODES.index(self.settings.theme) if self.settings.theme in THEME_MODES else 0
        self.settings.theme = THEME_MODES[(current + 1) % len(THEME_MODES)]
        self._persist()
        self.apply_appearance()
        self._flash(tr("main.theme.changed", mode=tr(f"theme.{self.settings.theme}")))

    def _on_system_scheme_changed(self, *_args) -> None:
        if self.settings.theme == "system":
            self.apply_appearance()

    # -- transcript ------------------------------------------------------

    def _on_session_reset(self) -> None:
        self.transcript_view.reset()
        self._pending_seconds = 0.0
        self.timer_label.setText("00:00:00")
        self._update_languages()
        self._update_output_fields()

    def _on_segments_added(self, segments: list) -> None:
        self.transcript_view.add_segments(segments)
        self._update_controls()

    def _on_languages_changed(self, _codes: list) -> None:
        self._update_languages()
        self._update_output_fields()

    def _update_languages(self) -> None:
        names = language_list(self.controller.session.languages)
        self.languages_label.set_full_text(
            names or tr("main.languages.none"), tr("main.languages.tip")
        )
        self.languages_label.setAccessibleName(
            tr("main.languages", languages=names or tr("main.languages.none"))
        )
        # Remind the user when recognition is limited to certain languages;
        # anything else they say is written in one of those.
        allowed = language_list(self.settings.spoken_languages)
        self.restriction_label.setVisible(bool(allowed))
        self.restriction_label.set_full_text(
            # The dot joined this to the languages when both were on one line.
            tr("main.languages.limited", languages=allowed).lstrip("· "),
            tr("main.languages.limited.tip"),
        )

    def copy_transcript(self) -> None:
        if not self.controller.has_transcript:
            return
        text = "\n".join(s.text for s in self.controller.session.segments if s.text.strip())
        QGuiApplication.clipboard().setText(text)
        self._flash(tr("main.copy.done"), 4000)

    # -- saving ----------------------------------------------------------

    def _on_saved(self, path: str) -> None:
        self._show_result(
            "success",
            "result.saved",
            {"path": path},
            (
                ("main.open_file", False, self.open_saved_file),
                ("main.open_folder", False, self.open_folder),
            ),
        )
        self._update_controls()
        if self.settings.open_after_save and not self._close_when_idle:
            self.open_saved_file()

    def _on_error(self, code: str, detail: str) -> None:
        if code in ("no_microphone", "microphone_open_failed", "audio_backend_unavailable"):
            self._come_forward()
            self._show_banner("error", "@error", {"code": code, "detail": detail})
        else:
            self._ask_for_attention()
            self._show_result("error", "@error", {"code": code, "detail": detail})
        self._update_controls()

    def _on_notice(self, code: str) -> None:
        if code == "no_speech":
            self._show_result("info", "notice.no_speech", {})
        elif code == "save_prompt":
            self._ask_for_attention()
            self._ask_to_save()
        elif code == "session_recovered":
            self._flash(tr("notice.session_recovered"), 6000)
        else:
            if code in ("microphone_disconnected", "backlog_limit", "silent_input"):
                self._come_forward()
            self._show_banner("warning", f"notice.{code}", {})

    def _on_autosave_toggled(self, enabled: bool) -> None:
        self.settings.auto_save = enabled
        self._persist()

    def _ask_to_save(self) -> None:
        """Automatic saving is off: let the user decide what happens."""
        self._show_result(
            "question",
            "notice.save_prompt",
            {},
            (
                ("main.save", True, self.save_now),
                ("main.save_as", False, self.save_as),
                ("main.discard", False, self.discard_transcript),
            ),
        )
        self._update_controls()

    def discard_transcript(self) -> None:
        if self.controller.discard_transcript():
            self._clear_result()
            self._flash(tr("notice.discarded"))
            self._update_controls()

    def save_now(self) -> None:
        self._clear_result()
        self.controller.save()

    def save_as(self) -> None:
        c = self.controller
        if c.is_busy or not c.has_transcript:
            return
        filters = {exporter.label: fid for fid, exporter in EXPORTERS.items()}
        current = EXPORTERS[self.settings.export_format]
        stem = render_filename(self.settings.filename_template, c.session)
        start = self.settings.resolved_save_directory()
        if not start.exists():
            start = Path.home()
        chosen, selected = QFileDialog.getSaveFileName(
            self,
            tr("main.save_as.dialog"),
            str(start / f"{stem}.{current.extension}"),
            ";;".join(f"{label} (*.{EXPORTERS[fid].extension})" for label, fid in filters.items()),
            f"{current.label} (*.{current.extension})",
        )
        if not chosen:
            return
        format_id = next(
            (fid for label, fid in filters.items() if selected.startswith(label)),
            self.settings.export_format,
        )
        target = Path(chosen)
        extension = EXPORTERS[format_id].extension
        if target.suffix.lower() != f".{extension}":
            target = target.with_name(f"{target.name}.{extension}")
        self._clear_result()
        c.save_as(target, format_id)

    def open_saved_file(self) -> None:
        path = self.controller.saved_path
        if path is None or not path.exists():
            self._show_result("warning", "result.file_missing", {})
            self._update_controls()
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self._show_result("warning", "result.open_failed", {"path": str(path)})

    def open_folder(self) -> None:
        path = self.controller.saved_path
        if path is not None and path.exists():
            reveal_in_file_manager(path)
            return
        folder = self.settings.resolved_save_directory()
        if not folder.is_dir():
            self._show_result("warning", "@error", {"code": "directory_missing", "detail": str(folder)})
            return
        reveal_in_file_manager(folder)

    # -- model -----------------------------------------------------------

    def _on_model_status(self, code: str) -> None:
        self._update_model_label()
        self._update_controls()
        if code == "ready" and self._banner_state and self._banner_state[1] == "@model":
            self._clear_banner()

    def _on_model_download_progress(self, megabytes: int) -> None:
        if self.controller.model_state == "downloading":
            self.model_label.set_full_text(tr("model.downloading.progress", megabytes=megabytes))

    def _on_model_failed(self, code: str, detail: str) -> None:
        self._show_banner(
            "error",
            "@model",
            {"code": code, "detail": detail},
            (("model.retry", True, self.controller.load_model),),
        )

    def _update_model_label(self) -> None:
        c = self.controller
        state = c.model_state
        info = c.device_info
        self.model_progress.setVisible(state in ("checking", "downloading", "initializing"))
        tooltip = tr("model.tip")
        if state == "ready" and info is not None:
            text = tr("model.ready", model=c.transcriber.model_name, device=device_text(info))
            if info.fallback_reason and has(f"device.reason.{info.fallback_reason}"):
                tooltip = tr(f"device.reason.{info.fallback_reason}")
        elif state == "idle":
            text = tr("model.idle")
        else:
            text = tr(f"model.{state}")
        self.model_label.set_full_text(text, tooltip)

    # -- dialogs and lifecycle -------------------------------------------

    def open_settings(self) -> None:
        if self.controller.is_busy:
            return
        from app.settings_dialog import SettingsDialog

        dialog = SettingsDialog(self.settings, self.controller, self)
        if dialog.exec() != SettingsDialog.DialogCode.Accepted:
            return
        new_settings = dialog.result_settings()
        language_changed = new_settings.ui_language != self.settings.ui_language
        theme_changed = new_settings.theme != self.settings.theme
        self.controller.apply_settings(new_settings)
        self._persist()
        if language_changed:
            set_language(new_settings.ui_language)
        if theme_changed:
            self.apply_appearance()
        else:
            self.retranslate()
        self._apply_integration_settings()
        self._flash(tr("settings.saved"), 4000)

    def open_help(self, tab: int = 0) -> None:
        from app.help_dialog import HelpDialog

        HelpDialog(self, start_tab=tab if isinstance(tab, int) else 0).exec()

    def show_first_run_help(self) -> None:
        """Show the short introduction once, on the first start."""
        if self.settings.tutorial_seen:
            return
        self.settings.tutorial_seen = True
        self._persist()
        self.open_help(0)

    def check_recovery(self) -> None:
        """Offer to restore transcripts that were never saved (after a crash)."""
        journals = self.controller.recoverable_journals()
        if not journals:
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr("dialog.recover.title"))
        box.setText(tr("dialog.recover.text", count=len(journals)))
        recover = box.addButton(tr("dialog.recover.recover"), QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton(tr("dialog.recover.discard"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(tr("dialog.recover.later"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(recover)
        box.exec()
        if box.clickedButton() is recover:
            self.controller.recover(journals)
        elif box.clickedButton() is discard:
            self.controller.discard_journals(journals)

    def closeEvent(self, event) -> None:
        c = self.controller
        if c.state is AppState.RECORDING:
            box = QMessageBox(self)
            box.setWindowTitle(tr("dialog.close.title"))
            box.setText(tr("dialog.close.recording"))
            stop = box.addButton(tr("dialog.close.stop_save"), QMessageBox.ButtonRole.AcceptRole)
            box.addButton(tr("dialog.close.keep"), QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(stop)
            box.exec()
            if box.clickedButton() is stop:
                self._close_when_idle = True
                c.stop()
            event.ignore()
            return
        if c.is_busy:
            # Speech is still being recognised or the file is being written.
            self._close_when_idle = True
            self._flash(tr("dialog.close.wait"), 0)
            event.ignore()
            return
        if c.has_unsaved_transcript:
            answer = ask(
                self,
                tr("dialog.unsaved.title"),
                tr("dialog.close.unsaved"),
                QMessageBox.StandardButton.Close | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Close:
                event.ignore()
                return
        c.shutdown()
        if self.dock is not None:
            self.dock.close()
        if self.hotkeys is not None:
            self.hotkeys.disable()
        event.accept()
