"""Application entry point. Fully offline: no network access is made anywhere in this program."""
from __future__ import annotations

import sys


def main(argv=None) -> int:
    from PySide6.QtWidgets import QApplication

    from app import i18n
    from app.logging_setup import setup_logging
    from app.settings import Settings
    from app.ui.main_window import MainWindow

    settings = Settings.load()
    i18n.set_language(settings.language)
    setup_logging(settings.log_to_file)
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("StegaDesk")
    win = MainWindow(settings)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
