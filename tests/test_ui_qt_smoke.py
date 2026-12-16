"""Real-Qt smoke test. Skipped where PySide6 is not installed (e.g. CI sandboxes); run it on your PC:

    set QT_QPA_PLATFORM=offscreen      (Windows cmd)   |   $env:QT_QPA_PLATFORM="offscreen"   (PowerShell)
    python -m pytest tests/test_ui_qt_smoke.py -v
"""
import os, unittest

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class TestRealQt:
    def _app(self):
        if not HAVE_QT:
            raise unittest.SkipTest("PySide6 is not installed")
        from PySide6.QtWidgets import QApplication
        return QApplication.instance() or QApplication([])

    def test_window_builds_and_switches_language(self):
        app = self._app()
        from app.settings import Settings
        from app.ui.main_window import MainWindow
        w = MainWindow(Settings())
        assert w.stack.count() == 6
        w.settings.language = "fa"
        w.apply_settings()
        assert w.nav.item(1).text() == "متن"
        w.settings.language = "en"
        w.apply_settings()

    def test_text_widget_preserves_invisible_characters(self):
        self._app()
        from app.ui.widgets import make_text_edit
        sample = "a\u200b\u200c\u200d b \tx \ufe0f\U000E0100\nline \n"
        e = make_text_edit()
        e.setPlainText(sample)
        assert e.toPlainText() == sample, "Qt text widget altered hidden characters"

    def test_end_to_end_text_encode_decode(self):
        self._app()
        from app.settings import Settings
        from app.ui.main_window import MainWindow
        w = MainWindow(Settings())
        p = w.stack.widget(1)
        p.cover_edit.setPlainText("word " * 200)
        p.secret_edit.setPlainText("سلام")
        p.encode_btn.click()
        from PySide6.QtCore import QThreadPool
        QThreadPool.globalInstance().waitForDone(5000)
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        assert p.enc_result.text()
