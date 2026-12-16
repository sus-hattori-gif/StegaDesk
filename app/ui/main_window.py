"""Main window: sidebar navigation + stacked pages. Language changes rebuild the pages."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QWidget

from app import i18n
from app.i18n import tr
from app.logging_setup import setup_logging
from app.settings import Settings
from app.ui.audio_page import AudioPage
from app.ui.dashboard_page import DashboardPage
from app.ui.image_page import ImagePage
from app.ui.learn_page import LearnPage
from app.ui.settings_page import SettingsPage
from app.ui.text_page import TextPage

STYLE = """
QListWidget { border: none; font-size: 14px; }
QListWidget::item { padding: 10px 14px; }
QPushButton { padding: 6px 14px; }
QProgressBar { max-height: 6px; }
"""


class AppContext:
    """What pages may use: the settings object, navigation and a way to apply settings."""

    def __init__(self, window: "MainWindow", settings: Settings):
        self.window, self.settings = window, settings

    def go(self, index: int) -> None:
        self.window.nav.setCurrentRow(index)

    def apply_settings(self) -> None:
        self.window.apply_settings()


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.ctx = AppContext(self, settings)
        self.resize(1000, 720)
        self.setStyleSheet(STYLE)
        self._build(0)

    def _build(self, row: int) -> None:
        i18n.set_language(self.settings.language)
        QApplication.setLayoutDirection(Qt.LayoutDirection.RightToLeft if i18n.is_rtl() else Qt.LayoutDirection.LeftToRight)
        self.setWindowTitle(tr("app.title"))
        central = QWidget()
        lay = QHBoxLayout(central)
        self.nav = QListWidget()
        self.nav.setMaximumWidth(190)
        self.stack = QStackedWidget()
        pages = [(DashboardPage, "nav.dashboard"), (TextPage, "nav.text"), (ImagePage, "nav.image"),
                 (AudioPage, "nav.audio"), (LearnPage, "nav.learn"), (SettingsPage, "nav.settings")]
        for cls, key in pages:
            self.nav.addItem(tr(key))
            self.stack.addWidget(cls(self.ctx))
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        lay.addWidget(self.nav)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)  # Qt deletes the previous central widget
        self.nav.setCurrentRow(row)
        self.statusBar().showMessage(tr("c.ready"))

    def apply_settings(self) -> None:
        setup_logging(self.settings.log_to_file)
        self._build(self.nav.currentRow())
