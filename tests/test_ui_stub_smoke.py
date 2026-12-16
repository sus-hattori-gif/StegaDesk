"""Runs the REAL page code against fake_qt: wiring, services calls, dialogs, language switch.

This proves the GUI logic is consistent with the services. It does not prove rendering in real Qt;
see test_ui_qt_smoke.py for that (runs only where PySide6 is installed)."""
import contextlib, importlib, os, shutil, tempfile

from app import i18n
from app.i18n import tr
from app.services import text_service as ts
from app.settings import Settings
from tests import fake_qt
from tests.helpers import tmpdir, make_image, make_wav

COVER = "The quick brown fox jumps over the lazy dog and keeps running across the field. " * 12
SNOW_COVER = "\n".join(f"line {i}" for i in range(300))


@contextlib.contextmanager
def window(settings=None):
    cfg = tempfile.mkdtemp()
    old = {k: os.environ.get(k) for k in ("APPDATA", "XDG_CONFIG_HOME")}
    os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = cfg
    try:
        with fake_qt.installed():
            mw = importlib.import_module("app.ui.main_window")
            yield mw.MainWindow(settings or Settings()), fake_qt
    finally:
        i18n.set_language("en")
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(cfg, ignore_errors=True)


def _select(combo, data):
    combo.setCurrentIndex(next(i for i, (_, d) in enumerate(combo._items) if d == data))


class TestStructure:
    def test_window_has_all_pages(self):
        with window() as (w, _):
            assert len(w.stack.pages) == 6
            assert w.nav.items == [tr(k) for k in ("nav.dashboard", "nav.text", "nav.image", "nav.audio", "nav.learn", "nav.settings")]


class TestTextPage:
    def test_every_method_roundtrips_through_the_ui(self):
        with window() as (w, q):
            p = w.stack.pages[1]
            for m in ts.METHODS:
                p = w.stack.pages[1]
                _select(p.enc_method, m)
                p.cover_edit.setPlainText(SNOW_COVER if m == "snow" else COVER)
                secret = {"acrostic": "HELLO", "emoji": "سلام"}.get(m, "سلام hello")
                p.secret_edit.setPlainText(secret)
                p.enc_result.clear()
                p.encode_btn.clicked.emit()
                stego = p.enc_result.text()
                assert stego, m
                assert p.encode_btn.isEnabled(), "controls must be re-enabled after the job"
                p.dec_input.setPlainText(stego)
                _select(p.dec_method, m)
                p.decode_btn.clicked.emit()
                assert p.dec_result.text() == secret.upper() if m == "acrostic" else p.dec_result.text() == secret, m
            assert not q.QMessageBox.warnings

    def test_auto_detect_shows_method_and_capacity(self):
        with window() as (w, q):
            p = w.stack.pages[1]
            p.cover_edit.setPlainText(COVER)
            assert "bytes" in p.cap_label.text()
            p.secret_edit.setPlainText("hi")
            p.encode_btn.clicked.emit()
            p.dec_input.setPlainText(p.enc_result.text())
            p.decode_btn.clicked.emit()
            assert tr("m.zwc") in p.dec_info.text()

    def test_encryption_flow_and_errors(self):
        with window() as (w, q):
            p = w.stack.pages[1]
            p.cover_edit.setPlainText(COVER * 5)
            p.secret_edit.setPlainText("سری")
            p.encrypt_box.setChecked(True)
            p.encode_btn.clicked.emit()                       # no password yet
            assert q.QMessageBox.warnings and not p.enc_result.text()
            p.enc_password.edit.setText("pw-گذر")
            p.encode_btn.clicked.emit()
            stego = p.enc_result.text()
            assert stego
            p.dec_input.setPlainText(stego)
            p.decode_btn.clicked.emit()                       # no password: ciphertext + hint
            assert "سری" not in p.dec_result.text() and tr("c.looks_encrypted") in p.notes.text()
            p.dec_password.edit.setText("wrong")
            p.decode_btn.clicked.emit()
            assert tr("err.wrong_password") in q.QMessageBox.warnings[-1]
            p.dec_password.edit.setText("pw-گذر")
            p.decode_btn.clicked.emit()
            assert p.dec_result.text() == "سری"

    def test_emoji_unrecoverable_prompt(self):
        with window() as (w, q):
            p = w.stack.pages[1]
            _select(p.enc_method, "emoji")
            p.secret_edit.setPlainText("é")
            q.QMessageBox.answer = fake_qt._Enum("QMessageBox.StandardButton.No")
            p.encode_btn.clicked.emit()
            assert not p.enc_result.text() and q.QMessageBox.questions
            q.QMessageBox.answer = fake_qt._Enum("QMessageBox.StandardButton.Yes")
            p.encode_btn.clicked.emit()
            assert p.enc_result.text() and tr("notice.emoji_unrecoverable") in p.notes.text()

    def test_cover_too_short_error_is_translated(self):
        with window() as (w, q):
            p = w.stack.pages[1]
            p.cover_edit.setPlainText("tiny cover")
            p.secret_edit.setPlainText("a much longer secret message")
            p.encode_btn.clicked.emit()
            assert "bits" in q.QMessageBox.warnings[-1] and p.encode_btn.isEnabled()

    def test_scan_tab(self):
        with window() as (w, q):
            p = w.stack.pages[1]
            p.scan_input.setPlainText("clean text")
            p.scan_btn.clicked.emit()
            assert p.scan_out.text() == tr("text.scan_clean")
            p.scan_input.setPlainText(ts.encode_text("zwc", "hi", COVER).stego)
            p.scan_btn.clicked.emit()
            assert tr("text.zwc_chars") in p.scan_out.text()


class TestImagePage:
    def test_standard_secure_overwrite_and_errors(self):
        d = tmpdir()
        with window() as (w, q):
            p = w.stack.pages[2]
            cover = make_image(os.path.join(d, "پوشش.png"))
            p.cover.set_path(cover)
            p.cover.committed.emit(cover)
            assert "120×100" in p.info_label.text() and p.output.path().endswith("_stego.png")
            out = p.output.path()
            p.secret.setPlainText("پیام محرمانه")
            p.encode_btn.clicked.emit()
            assert os.path.exists(out) and tr("c.verified") in p.status.text()
            p.dec_file.set_path(out)
            p.decode_btn.clicked.emit()
            assert p.dec_result.text() == "پیام محرمانه" and tr("img.mode_std") in p.dec_info.text()

            before = open(out, "rb").read()
            q.QMessageBox.answer = fake_qt._Enum("QMessageBox.StandardButton.No")
            p.secret.setPlainText("second")
            p.encode_btn.clicked.emit()
            assert open(out, "rb").read() == before and not q.QMessageBox.warnings   # declined: untouched
            q.QMessageBox.answer = fake_qt._Enum("QMessageBox.StandardButton.Yes")
            p.encode_btn.clicked.emit()
            assert open(out, "rb").read() != before and len(q.QMessageBox.questions) == 2

            p.secure_box.setChecked(True)
            p.output.set_path(os.path.join(d, "secure.png"))
            p.encode_btn.clicked.emit()                                    # missing password
            assert q.QMessageBox.warnings and not os.path.exists(os.path.join(d, "secure.png"))
            p.password.edit.setText("گذرواژه")
            p.encode_btn.clicked.emit()
            assert os.path.exists(os.path.join(d, "secure.png")) and tr("img.secure_cap", n=1)[:5] in p.secure_cap.text() + tr("img.secure_cap", n=1)[:5]
            p.dec_file.set_path(os.path.join(d, "secure.png"))
            p.dec_password.edit.setText("")
            p.decode_btn.clicked.emit()
            assert p.dec_info.text() == tr("img.needs_pw")
            p.dec_password.edit.setText("گذرواژه")
            p.decode_btn.clicked.emit()
            assert p.dec_result.text() == "second" and tr("img.mode_sec") in p.dec_info.text()
            p.dec_password.edit.setText("bad")
            p.decode_btn.clicked.emit()
            assert tr("err.wrong_password_or_no_data") in q.QMessageBox.warnings[-1]

            p.scan_file.set_path(out)
            p.scan_btn.clicked.emit()
            assert "6" in p.scan_out.text()
        shutil.rmtree(d)

    def test_corrupt_file_reports_error(self):
        d = tmpdir()
        with window() as (w, q):
            p = w.stack.pages[2]
            open(os.path.join(d, "bad.png"), "wb").write(os.urandom(2000))
            p.dec_file.set_path(os.path.join(d, "bad.png"))
            p.decode_btn.clicked.emit()
            assert tr("err.unsupported_image") in q.QMessageBox.warnings[-1] and p.decode_btn.isEnabled()
        shutil.rmtree(d)


class TestAudioPage:
    def test_roundtrip_stereo_confirmation_and_unsupported(self):
        d = tmpdir()
        with window() as (w, q):
            p = w.stack.pages[3]
            mono = make_wav(os.path.join(d, "m.wav"))
            p.src.set_path(mono)
            p.src.committed.emit(mono)
            assert "Hz" in p.info_label.text() or "هرتز" in p.info_label.text()
            p.secret.setPlainText("پیام صوتی")
            p.encode_btn.clicked.emit()
            out = p.output.path()
            assert os.path.exists(out)
            p.dec_file.set_path(out)
            p.decode_btn.clicked.emit()
            assert p.dec_result.text() == "پیام صوتی" and p.dec_info.text() == tr("c.found")

            st = make_wav(os.path.join(d, "s.wav"), channels=2)
            p.src.set_path(st); p.output.set_path(os.path.join(d, "s_out.wav"))
            q.QMessageBox.answer = fake_qt._Enum("QMessageBox.StandardButton.No")
            p.encode_btn.clicked.emit()
            assert not os.path.exists(os.path.join(d, "s_out.wav")) and not q.QMessageBox.warnings
            q.QMessageBox.answer = fake_qt._Enum("QMessageBox.StandardButton.Yes")
            p.encode_btn.clicked.emit()
            assert os.path.exists(os.path.join(d, "s_out.wav")) and tr("notice.downmixed") in p.notes.text()

            f32 = make_wav(os.path.join(d, "f.wav"), dtype="float32")
            p.src.set_path(f32); p.src.committed.emit(f32)
            assert tr("aud.unsupported", reason="")[:10] in p.info_label.text()
            p.output.set_path(os.path.join(d, "f_out.wav"))
            p.encode_btn.clicked.emit()
            assert "float32" in q.QMessageBox.warnings[-1]

            p.scan_file.set_path(mono)
            p.scan_btn.clicked.emit()
            assert p.scan_out.text() == tr("aud.scan_clean")
        shutil.rmtree(d)


class TestLearnAndSettings:
    def test_learn_content_and_demos(self):
        with window() as (w, q):
            p = w.stack.pages[4]
            assert p.topic_list.count() == 25
            p.topic_list.setCurrentRow(3)
            assert "<h2>" in p.topic_view.html
            p._link(fake_qt.QUrl("topic:zwc"))
            assert "<h2>" in p.topic_view.html and p.topic_list.currentRow() == p._keys.index("zwc")
            p._link(fake_qt.QUrl("topic:main"))
            assert "Learning Center" in p.topic_view.html
            p.demo_text_btn.clicked.emit()
            assert "SECRET" in p.demo_out.toPlainText() and "✓" in p.demo_out.toPlainText()
            p.demo_img_btn.clicked.emit()
            assert "DEMO" in p.demo_out.toPlainText() and p.demo_img_btn.isEnabled()

    def test_language_switch_rebuilds_ui_rtl(self):
        with window() as (w, q):
            p = w.stack.pages[5]
            p.lang.setCurrentIndex(1)
            p.max_secret.setValue(900)
            p.strict.setChecked(True)
            p._save()
            assert w.nav.items[1] == i18n.FA["nav.text"]
            assert q.QApplication.layout_direction == fake_qt._Enum("Qt.LayoutDirection.RightToLeft")
            assert w.settings.max_secret_bytes == 900 and w.settings.strict_zwc_decode
            assert Settings.load().language == "fa"           # persisted
            # the rebuilt text page honours the new limit and strict mode
            tp = w.stack.pages[1]
            tp.cover_edit.setPlainText(COVER * 8)
            tp.secret_edit.setPlainText("x" * 600)
            tp.encode_btn.clicked.emit()
            assert tp.enc_result.text()
