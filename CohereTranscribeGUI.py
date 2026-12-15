# coding:utf-8
"""Start the Cohere Transcribe subtitle GUI."""

import logging
import os
import sys
import threading

# Keep optional Hub features local even when a dependency starts its own lookup.
if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["USE_HUB_KERNELS"] = "0"

from PySide6.QtWidgets import QApplication

from cohere_gui.app_icon import app_icon
from cohere_gui.i18n import resolve_language, set_language
from cohere_gui.main_window import MainWindow
from cohere_gui.settings import load_settings, settings_path
from cohere_gui.taskbar_icon import use_own_taskbar_entry
from cohere_gui.widget_translations import install_widget_translators


def main() -> int:
    _give_a_windowed_build_output_streams()
    use_own_taskbar_entry()
    app = QApplication(sys.argv)
    app.setApplicationName("CohereTranscribeGUI")
    app.setWindowIcon(app_icon())
    settings_file = settings_path()
    _log_to_file_next_to(settings_file)
    _log_uncaught_errors()

    settings = load_settings(settings_file)
    language = resolve_language(settings.ui_language)
    set_language(language)
    translators = install_widget_translators(app, language)  # noqa: F841, kept alive while the app runs
    window = MainWindow(settings, settings_file)
    window.show()
    return app.exec()


def _give_a_windowed_build_output_streams() -> None:
    # The released .exe has no console, so sys.stdout and sys.stderr are None; libraries that print
    # progress would then fail with AttributeError.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def _log_uncaught_errors() -> None:
    # The released .exe has no console, so an error nobody catches would otherwise leave no trace.
    log = logging.getLogger("uncaught")
    sys.excepthook = lambda kind, error, trace: log.error("uncaught error", exc_info=(kind, error, trace))
    threading.excepthook = lambda hook: log.error(
        "uncaught error in a thread", exc_info=(hook.exc_type, hook.exc_value, hook.exc_traceback))


def _log_to_file_next_to(settings_file: str) -> None:
    folder = os.path.dirname(settings_file)
    os.makedirs(folder, exist_ok=True)
    logging.basicConfig(
        filename=os.path.join(folder, "app.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


if __name__ == "__main__":
    sys.exit(main())
