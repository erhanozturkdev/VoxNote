"""Render the screenshots used in the documentation (docs/images/*.png).

    python tools/make_screenshots.py

The real application windows are created and painted into image files. The
speech model is not loaded and the microphone is not opened; the transcript
shown is fixed sample text, inserted through the same code path that live
recognition results use. Settings are read from and written to a temporary
folder, so your own configuration is not touched.
"""

from __future__ import annotations

import math
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["VOXNOTE_HOME"] = tempfile.mkdtemp(prefix="voxnote-shots-")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import main_window  # noqa: E402
from app.audio_recorder import InputDevice  # noqa: E402
from app.help_dialog import HelpDialog  # noqa: E402
from app.i18n import set_language  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app.recording_controller import AppState, RecordingController  # noqa: E402
from app.settings_dialog import SettingsDialog  # noqa: E402
from app.settings_manager import Settings, SettingsManager  # noqa: E402
from app.theme import apply_theme  # noqa: E402
from app.transcriber import DeviceInfo  # noqa: E402
from app.transcript_models import Session, TranscriptSegment  # noqa: E402

OUTPUT = ROOT / "docs" / "images"

# The pictures show the same microphone whatever computer they are made on.
main_window.list_input_devices = lambda refresh=False: [
    InputDevice(0, "Headset Microphone (USB Audio)", True)
]

SAMPLE = [
    (2.0, 5.4, "en", "Yesterday I went to the gym and trained for about one hour."),
    (6.1, 9.0, "en", "After that I was really tired."),
    (10.2, 13.6, "tr", "Sonra arkadaşımı gördüm ve birlikte kahve içmeye gittik."),
    (14.4, 16.9, "tr", "Çok güzel bir gündü."),
    (18.0, 20.1, "en", "We talked for a while."),
]


def sample_session() -> Session:
    session = Session(
        session_id="3f9a1c2e",
        started_at=datetime(2026, 10, 3, 14, 30, 0).astimezone(),
        duration_seconds=24.0,
        model="small",
        device="cuda",
        compute_type="float16",
    )
    return session


def feed_sound(window, speech, until: float, live_from: float | None = None) -> None:
    """Give the strip an invented but plausible level history. ``speech`` is a
    list of ``(start, end)``; ``live_from`` starts a phrase that is still
    being spoken. The microphone is never opened."""
    model = window.transcript_view.model
    phrases = [*speech, *([(live_from, until + 1)] if live_from is not None else [])]
    for start, end in phrases:
        model.set_speech(start, True)
        if end <= until:
            model.set_speech(end, False)
    for step in range(int(until * 10)):
        t = step / 10
        phrase = next(((a, b) for a, b in phrases if a <= t <= b), None)
        peak = 0.004 + 0.002 * abs(math.sin(step * 1.7))
        if phrase:
            wave = abs(math.sin(step * 0.83) * math.cos(step * 0.29) + 0.4 * math.sin(step * 2.1))
            fade = min(1.0, (t - phrase[0]) * 4 + 0.1, (phrase[1] - t) * 4 + 0.1)
            peak = 10 ** ((-38 + 32 * min(1.0, wave) * fade) / 20)
        model.add_level(t, peak)
    window.transcript_view.set_now(until)


def grab(widget, name: str) -> None:
    QApplication.processEvents()
    path = OUTPUT / name
    widget.grab().save(str(path), "PNG")
    print("Wrote", path)


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)
    OUTPUT.mkdir(parents=True, exist_ok=True)

    documents = Path("C:/Users/Alex/Documents/VoxNote")
    for language in ("en", "tr", "de", "dark"):
        # The last pass renders the English interface in the dark variant.
        dark = language == "dark"
        if dark:
            language = "en"
            os.environ["VOXNOTE_THEME"] = "dark"
            apply_theme(app)
        set_language(language)
        settings = Settings(
            ui_language=language,
            save_directory=str(documents),
            spoken_languages=["en", "tr"],
            vocabulary="Gesi, Kayseri",
        )
        controller = RecordingController(settings)
        # Present the model as loaded without loading it.
        controller.transcriber.device_info = DeviceInfo("cuda", "float16")
        controller.model_ready = True
        controller.model_state = "ready"
        window = MainWindow(controller, SettingsManager())
        window.resize(920, 740)
        window.show()
        window._update_model_label()
        suffix = "-dark" if dark else "" if language == "en" else f"-{language}"

        if language == "en" and not dark:
            grab(window, "main-ready.png")

        # Recording
        controller.session = sample_session()
        controller.state = AppState.RECORDING
        controller.session_reset.emit()
        segments = [TranscriptSegment(a, b, code, text, 0.98) for a, b, code, text in SAMPLE]
        window._on_state_changed(AppState.RECORDING)
        window._timer.stop()
        speech = [(a, b) for a, b, _, _ in SAMPLE]
        feed_sound(window, speech[:3], 16.4, live_from=speech[3][0])
        controller._on_recognized(segments[:3], ["en", "tr"])
        window._speech = True
        window._update_controls()
        window.timer_label.setText("00:00:16")
        window.strip.set_level(0.22)
        if language == "en" and not dark:
            grab(window, "main-recording.png")

        # Completed
        window.transcript_view.model.set_speech(16.9, False)
        window._speech = False
        feed_sound(window, speech[4:], 24.0)
        controller._on_recognized(segments[3:], ["en", "tr"])
        controller.state = AppState.COMPLETED
        controller._unsaved = False
        controller.saved_path = documents / "2026-10-03_14-30-00_en-tr.md"
        window._on_state_changed(AppState.COMPLETED)
        window._on_saved(str(controller.saved_path))
        grab(window, f"main-completed{suffix}.png")
        if language == "en" and not dark:
            controller._unsaved = True
            window._ask_to_save()
            grab(window, "main-save-prompt.png")
            controller._unsaved = False
            window._on_saved(str(controller.saved_path))

        if language == "en" and not dark:
            dialog = SettingsDialog(settings, controller, window)
            dialog.show()
            for index, name in enumerate(("general", "recognition", "recording")):
                dialog.tabs.setCurrentIndex(index)
                grab(dialog, f"settings-{name}.png")
            dialog.advanced_toggle.setChecked(True)
            grab(dialog, "settings-recording-advanced.png")
            dialog.close()
            window.show_content_panel()
            grab(window.content_panel, "content-panel.png")
            window.content_panel.hide()
            from app.dock import EdgeDock

            dock = EdgeDock(controller, "right")
            dock.show()
            grab(dock, "edge-bar.png")
            dock.close()
            help_dialog = HelpDialog(window)
            help_dialog.show()
            grab(help_dialog, "help-start.png")
            help_dialog.tabs.setCurrentIndex(1)
            grab(help_dialog, "help-questions.png")
            help_dialog.tabs.setCurrentIndex(2)
            grab(help_dialog, "help-about.png")
            help_dialog.close()
        controller.discard_session()
        controller.state = AppState.READY
        window.close()

    render_multilingual(app, documents)
    render_maximised(app, documents)
    return 0


MULTILINGUAL_SAMPLE = [
    (1.5, 4.2, "en", "Good morning everyone, let's get started."),
    (5.6, 9.1, "de", "Ich habe gestern einen sehr interessanten Artikel gelesen."),
    (10.4, 13.8, "fr", "Ensuite, nous sommes allés au marché pour acheter des légumes."),
    (15.0, 18.3, "tr", "Akşam yemeğinden sonra biraz yürüyüşe çıktık."),
    (19.6, 23.0, "it", "Domani andiamo al mare con tutta la famiglia."),
    (24.2, 27.5, "es", "El próximo verano quiero aprender a tocar la guitarra."),
    (28.8, 32.4, "ru", "Вчера вечером мы долго гуляли по городу."),
]


def render_maximised(app, documents: Path) -> None:
    """The window at full-HD size, to show that the content stays compact."""
    set_language("en")
    controller = RecordingController(Settings(save_directory=str(documents)))
    controller.transcriber.device_info = DeviceInfo("cuda", "float16")
    controller.model_ready = True
    controller.model_state = "ready"
    window = MainWindow(controller, SettingsManager())
    window.resize(1920, 1000)
    window.show()
    window._update_model_label()
    controller.session = sample_session()
    controller.state = AppState.RECORDING
    controller.session_reset.emit()
    segments = [TranscriptSegment(a, b, code, text, 0.98) for a, b, code, text in SAMPLE]
    feed_sound(window, [(a, b) for a, b, _, _ in SAMPLE], 24.0)
    controller._on_recognized(segments, ["en", "tr"])
    controller.state = AppState.COMPLETED
    controller._unsaved = False
    controller.saved_path = documents / "2026-10-03_14-30-00_en-tr.md"
    window._on_state_changed(AppState.COMPLETED)
    window._on_saved(str(controller.saved_path))
    grab(window, "main-maximised.png")
    controller.discard_session()
    controller.state = AppState.READY
    window.close()


def render_multilingual(app, documents: Path) -> None:
    """A session with many languages, to show how language blocks look."""
    os.environ["VOXNOTE_THEME"] = "light"
    apply_theme(app)
    set_language("en")
    controller = RecordingController(Settings(save_directory=str(documents)))
    controller.transcriber.device_info = DeviceInfo("cuda", "float16")
    controller.model_ready = True
    controller.model_state = "ready"
    window = MainWindow(controller, SettingsManager())
    window.resize(920, 1000)
    window.show()
    window._update_model_label()

    controller.session = sample_session()
    controller.session.duration_seconds = 36.0
    controller.state = AppState.RECORDING
    controller.session_reset.emit()
    codes = [code for _, _, code, _ in MULTILINGUAL_SAMPLE]
    segments = [TranscriptSegment(a, b, c, text, 0.98) for a, b, c, text in MULTILINGUAL_SAMPLE]
    feed_sound(window, [(a, b) for a, b, _, _ in MULTILINGUAL_SAMPLE], 36.0)
    controller._on_recognized(segments, codes)
    controller.state = AppState.COMPLETED
    controller._unsaved = False
    controller.saved_path = documents / f"2026-10-03_14-30-00_{'-'.join(codes)}.md"
    window._on_state_changed(AppState.COMPLETED)
    window._on_saved(str(controller.saved_path))
    grab(window, "main-multilingual.png")
    controller.discard_session()
    controller.state = AppState.READY
    window.close()


if __name__ == "__main__":
    raise SystemExit(main())
