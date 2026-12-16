import os, shutil

import numpy as np
from scipy.io import wavfile

from app.services import audio_service as au
from stegano.audio_lsb import has_audio_data
from tests.helpers import tmpdir, expect_code, make_wav, listdir_clean

LONG_FA = "این یک پیام فارسی بسیار طولانی است که باید پنهان شود " * 3   # > 125 bytes of 2-byte letters


class TestAudioRoundtrip:
    def test_english_and_persian(self):
        d = tmpdir()
        src = make_wav(os.path.join(d, "in.wav"))
        for secret in ("hello world", "سلام دنیا", "Hello دنیا 123"):
            out = os.path.join(d, "o.wav")
            r = au.encode_audio_file(src, secret, out, overwrite=True)
            assert r.verified and not r.downmixed
            res = au.decode_audio_file(out)
            assert res.found and res.message == secret
        shutil.rmtree(d)

    def test_long_persian_is_found_despite_original_false_negative(self):  # finding D9
        d = tmpdir()
        src = make_wav(os.path.join(d, "in.wav"), samples=80000)
        out = os.path.join(d, "o.wav")
        au.encode_audio_file(src, LONG_FA, out, settings=None) if False else None
        from app.settings import Settings
        au.encode_audio_file(src, LONG_FA, out, settings=Settings(max_secret_bytes=1000))
        assert has_audio_data(out) is False            # original check misses it
        res = au.decode_audio_file(out)
        assert res.found and res.message == LONG_FA
        assert any(n.code == "lenient_detection" for n in res.notices)
        assert au.scan_audio_file(out).data_found
        shutil.rmtree(d)

    def test_clean_audio(self):
        d = tmpdir()
        src = make_wav(os.path.join(d, "in.wav"))
        assert not au.decode_audio_file(src).found
        assert not au.scan_audio_file(src).data_found
        shutil.rmtree(d)


class TestAudioValidation:
    def test_stereo_needs_confirmation(self):
        d = tmpdir()
        src = make_wav(os.path.join(d, "st.wav"), channels=2)
        out = os.path.join(d, "o.wav")
        expect_code("stereo_needs_confirmation", au.encode_audio_file, src, "hi there", out)
        assert not os.path.exists(out)
        r = au.encode_audio_file(src, "hi there", out, accept_mono_downmix=True)
        assert r.downmixed and wavfile.read(out)[1].ndim == 1
        assert au.decode_audio_file(out).message == "hi there"
        shutil.rmtree(d)

    def test_unsupported_sample_formats_rejected(self):
        d = tmpdir()
        for dtype in ("uint8", "int32", "float32"):
            src = make_wav(os.path.join(d, f"{dtype}.wav"), dtype=dtype)
            info = au.inspect_audio(src)
            assert not info.supported and info.reason
            expect_code("unsupported_wav_format", au.encode_audio_file, src, "hi", os.path.join(d, "o.wav"))
        shutil.rmtree(d)

    def test_capacity_guard(self):
        d = tmpdir()
        src = make_wav(os.path.join(d, "in.wav"), samples=500)
        info = au.inspect_audio(src)
        assert info.capacity_bytes == (500 - 32) // 8
        e = expect_code("secret_too_big_for_audio", au.encode_audio_file, src, "x" * 100, os.path.join(d, "o.wav"))
        assert e.details["capacity"] == info.capacity_bytes
        expect_code("empty_secret", au.encode_audio_file, src, "", os.path.join(d, "o.wav"))
        shutil.rmtree(d)

    def test_corrupt_and_missing_files(self):
        d = tmpdir()
        open(os.path.join(d, "text.wav"), "w").write("RIFF but not really")
        open(os.path.join(d, "rand.wav"), "wb").write(os.urandom(4000))
        open(os.path.join(d, "empty.wav"), "wb").close()
        good = make_wav(os.path.join(d, "g.wav"))
        raw = open(good, "rb").read()
        open(os.path.join(d, "trunc.wav"), "wb").write(raw[:30])
        for name in ("text.wav", "rand.wav", "trunc.wav"):
            expect_code("unsupported_wav", au.inspect_audio, os.path.join(d, name))
        expect_code("empty_file", au.inspect_audio, os.path.join(d, "empty.wav"))
        expect_code("file_not_found", au.inspect_audio, os.path.join(d, "nope.wav"))
        shutil.rmtree(d)

    def test_overwrite_protection(self):
        d = tmpdir()
        src = make_wav(os.path.join(d, "in.wav"))
        out = os.path.join(d, "o.wav")
        au.encode_audio_file(src, "one", out)
        expect_code("output_exists", au.encode_audio_file, src, "two", out)
        expect_code("output_is_input", au.encode_audio_file, src, "two", src)
        expect_code("bad_output_extension", au.encode_audio_file, src, "two", os.path.join(d, "o.mp3"))
        assert au.decode_audio_file(out).message == "one"
        assert listdir_clean(d) == ["in.wav", "o.wav"]
        shutil.rmtree(d)
