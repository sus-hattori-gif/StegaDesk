import json, logging, os, shutil

from app.logging_setup import setup_logging
from app.services import text_service as ts, image_service as im, audio_service as au
from app.services.files import read_text_file, read_text_file_exact, write_text_file, check_output_path
from app.settings import Settings
from tests.helpers import tmpdir, expect_code, make_image, make_wav


class TestFiles:
    def test_text_io_is_exact_utf8(self):
        d = tmpdir()
        p = os.path.join(d, "t.txt")
        text = "a \nb\t\nسلام \u200c\u200d"
        write_text_file(p, text)
        assert open(p, "rb").read() == text.encode("utf-8")           # no BOM, no \n -> \r\n translation
        assert read_text_file_exact(p) == text
        expect_code("output_exists", write_text_file, p, "x")
        write_text_file(p, "y", overwrite=True)
        shutil.rmtree(d)

    def test_cover_loading_normalises_crlf_and_bom(self):
        d = tmpdir()
        p = os.path.join(d, "c.txt")
        open(p, "wb").write(b"\xef\xbb\xbfone\r\ntwo\rthree\n")
        assert read_text_file(p) == "one\ntwo\nthree\n"
        open(p, "wb").write(b"\xff\xfe bad")
        expect_code("not_utf8", read_text_file, p)
        shutil.rmtree(d)

    def test_snow_through_file_roundtrip(self):
        d = tmpdir()
        cover = "\n".join(f"line {i}" for i in range(200))
        stego = ts.encode_text("snow", "سلام", cover).stego
        p = os.path.join(d, "s.txt")
        write_text_file(p, stego)
        assert ts.decode_text(read_text_file_exact(p), "snow").message == "سلام"
        shutil.rmtree(d)

    def test_persian_file_names(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "تصویر پوشش.png"))
        out = os.path.join(d, "خروجی.png")
        im.encode_image(cover, "پیام", out)
        assert im.decode_image(out).message == "پیام"
        wav = make_wav(os.path.join(d, "صدا.wav"))
        au.encode_audio_file(wav, "پیام", os.path.join(d, "صدای پنهان.wav"))
        assert au.decode_audio_file(os.path.join(d, "صدای پنهان.wav")).message == "پیام"
        shutil.rmtree(d)


class TestSettings:
    def test_defaults_roundtrip_and_bad_files(self):
        d = tmpdir()
        p = __import__("pathlib").Path(d) / "settings.json"
        s = Settings(language="fa", max_secret_bytes=900)
        s.save(p)
        assert Settings.load(p).language == "fa" and Settings.load(p).max_secret_bytes == 900
        p.write_text("{not json")
        assert Settings.load(p) == Settings()
        p.write_text(json.dumps({"max_secret_bytes": "lots", "unknown": 1, "language": "fa"}))
        loaded = Settings.load(p)
        assert loaded.max_secret_bytes == 500 and loaded.language == "fa"
        shutil.rmtree(d)


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class TestNoSecretsInLogs:
    def test_operations_never_log_secrets_or_passwords(self):
        setup_logging(False, logging.DEBUG)
        cap = _Capture()
        root = logging.getLogger()
        old = root.level
        root.setLevel(logging.DEBUG); root.addHandler(cap)
        logging.getLogger("stegano").setLevel(logging.DEBUG)   # even if core debug logging were enabled
        try:
            d = tmpdir()
            SECRET, PW = "TOPSECRET-پیام-9f3a", "P@ssw0rd-گذر-77"
            r = ts.encode_text("zwc", SECRET, "word " * 400, password=PW)
            ts.decode_text(r.stego, password=PW)
            try:
                ts.decode_text(r.stego, password="bad-" + PW)
            except Exception:
                pass
            cover = make_image(os.path.join(d, "c.png"))
            for secure in (False, True):
                out = os.path.join(d, f"o{secure}.png")
                im.encode_image(cover, SECRET, out, secure=secure, password=PW if secure else None)
                im.decode_image(out, PW if secure else None)
                im.scan_image(out)
            wav = make_wav(os.path.join(d, "a.wav"))
            au.encode_audio_file(wav, SECRET, os.path.join(d, "o.wav"))
            au.decode_audio_file(os.path.join(d, "o.wav"))
            blob = "\n".join(cap.lines)
            assert blob, "expected some log output"
            for needle in (SECRET, PW, "TOPSECRET", "P@ssw0rd", r.stego[:20]):
                assert needle not in blob, f"leaked {needle!r}"
            shutil.rmtree(d)
        finally:
            root.removeHandler(cap); root.setLevel(old)
            logging.getLogger("stegano").setLevel(logging.WARNING)
            logging.getLogger("stegadesk").handlers.clear()
