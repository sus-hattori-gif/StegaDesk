import os, shutil

from PIL import Image

from app.services import image_service as im
from app.settings import Settings
from stegano.crypto import encrypt_secret
from stegano.image_lsb import encode_lsb, capacity_lsb
from tests.helpers import tmpdir, expect_code, make_image, listdir_clean

FA = "این یک پیام محرمانه فارسی است 🔐"


class TestImageRoundtrip:
    def test_standard_all_depths_and_modes(self):
        d = tmpdir()
        for mode in ("RGB", "RGBA"):
            cover = make_image(os.path.join(d, f"c_{mode}.png"), mode=mode)
            for depth in (1, 2, 3):
                out = os.path.join(d, f"s_{mode}_{depth}.png")
                r = im.encode_image(cover, FA + " hello", out, depth=depth, use_alpha=(mode == "RGBA"))
                assert r.verified and not r.secure
                res = im.decode_image(out)
                assert res.found and res.mode == "standard" and res.message == FA + " hello"
        shutil.rmtree(d)

    def test_secure_with_persian_password(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"), mode="RGBA")
        for depth in (1, 2, 3):
            out = os.path.join(d, f"s{depth}.png")
            im.encode_image(cover, FA, out, depth=depth, secure=True, password="گذرواژه ۱۲۳", use_alpha=True)
            res = im.decode_image(out, "گذرواژه ۱۲۳")
            assert res.found and res.mode == "secure" and res.message == FA
        shutil.rmtree(d)

    def test_secure_needs_password_and_wrong_password(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"))
        out = os.path.join(d, "s.png")
        im.encode_image(cover, "top secret", out, secure=True, password="right")
        res = im.decode_image(out)
        assert not res.found and res.needs_password
        expect_code("wrong_password_or_no_data", im.decode_image, out, "wrong")
        expect_code("password_required", im.encode_image, cover, "x", os.path.join(d, "x.png"), secure=True)
        shutil.rmtree(d)

    def test_legacy_encrypted_standard_payload(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"))
        out = os.path.join(d, "legacy.png")
        encode_lsb(cover, encrypt_secret("legacy سلام", "pw"), out)  # what the old decrypt flow expected
        res = im.decode_image(out)
        assert res.found and res.looks_encrypted and "legacy" not in res.message
        res = im.decode_image(out, "pw")
        assert res.decrypted and res.message == "legacy سلام"
        expect_code("wrong_password", im.decode_image, out, "nope")
        shutil.rmtree(d)

    def test_clean_image_not_found(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"))
        assert not im.decode_image(cover).found
        rep = im.scan_image(cover)
        assert not rep.standard_data_found and any(n.code == "secure_undetectable" for n in rep.notices)
        shutil.rmtree(d)

    def test_scan_finds_standard_data(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"))
        out = os.path.join(d, "s.png")
        im.encode_image(cover, "hidden " * 30, out)
        rep = im.scan_image(out)
        assert rep.standard_data_found and rep.message_length == len("hidden " * 30) and len(rep.preview) == 100
        shutil.rmtree(d)


class TestImageSafety:
    def test_overwrite_protection_and_extension(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"))
        out = os.path.join(d, "s.png")
        im.encode_image(cover, "one", out)
        expect_code("output_exists", im.encode_image, cover, "two", out)
        assert im.decode_image(out).message == "one"                      # untouched
        expect_code("output_is_input", im.encode_image, cover, "two", cover)
        im.encode_image(cover, "two", out, overwrite=True)
        assert im.decode_image(out).message == "two"
        expect_code("bad_output_extension", im.encode_image, cover, "x", os.path.join(d, "s.jpg"))
        expect_code("output_dir_missing", im.encode_image, cover, "x", os.path.join(d, "nope", "s.png"))
        assert listdir_clean(d) == ["c.png", "s.png"], listdir_clean(d)   # no temp files left behind
        shutil.rmtree(d)

    def test_too_big_leaves_no_output(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"), size=(20, 20))
        out = os.path.join(d, "s.png")
        import random
        rnd = random.Random(5)
        noise = "".join(chr(rnd.randrange(33, 127)) for _ in range(400))  # incompressible
        expect_code("secret_too_big_for_image", im.encode_image, cover, noise, out, settings=Settings(max_secret_bytes=1000))
        assert listdir_clean(d) == ["c.png"]
        expect_code("secret_too_long", im.encode_image, cover, "x" * 501, out)
        expect_code("bad_depth", im.encode_image, cover, "x", out, depth=4)
        expect_code("empty_secret", im.encode_image, cover, "", out)
        shutil.rmtree(d)

    def test_invalid_inputs(self):
        d = tmpdir()
        out = os.path.join(d, "o.png")
        expect_code("file_not_found", im.inspect_image, os.path.join(d, "missing.png"))
        open(os.path.join(d, "empty.png"), "wb").close()
        expect_code("empty_file", im.inspect_image, os.path.join(d, "empty.png"))
        open(os.path.join(d, "text.png"), "w").write("not an image at all")
        expect_code("unsupported_image", im.inspect_image, os.path.join(d, "text.png"))
        open(os.path.join(d, "rand.png"), "wb").write(os.urandom(5000))
        expect_code("unsupported_image", im.decode_image, os.path.join(d, "rand.png"))
        good = make_image(os.path.join(d, "g.png"), size=(200, 200))
        raw = open(good, "rb").read()
        open(os.path.join(d, "trunc.png"), "wb").write(raw[: len(raw) // 2])
        expect_code(("unsupported_image", "image_error"), im.encode_image, os.path.join(d, "trunc.png"), "x", out)
        expect_code("not_a_file", im.inspect_image, d)
        expect_code("image_too_large", im.inspect_image, good, Settings(max_image_megapixels=0))
        shutil.rmtree(d)

    def test_jpeg_gets_lossy_notice(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"))
        out = os.path.join(d, "s.png")
        im.encode_image(cover, "hello", out)
        Image.open(out).convert("RGB").save(os.path.join(d, "s.jpg"), quality=95)
        res = im.decode_image(os.path.join(d, "s.jpg"))
        assert not res.found and any(n.code == "lossy_format" for n in res.notices)
        shutil.rmtree(d)

    def test_jpeg_and_grayscale_covers_are_accepted(self):
        d = tmpdir()
        make_image(os.path.join(d, "j.png")); Image.open(os.path.join(d, "j.png")).save(os.path.join(d, "j.jpg"))
        Image.new("L", (60, 60), 100).save(os.path.join(d, "g.png"))
        for name in ("j.jpg", "g.png"):
            out = os.path.join(d, "o_" + name + ".png")
            im.encode_image(os.path.join(d, name), "ok", out)
            assert im.decode_image(out).message == "ok"
        shutil.rmtree(d)


class TestCapacity:
    def test_matches_original_capacity_function(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"), size=(150, 90))
        info = im.inspect_image(cover)
        for depth in (1, 2, 3):
            assert info.capacity_chars[depth] == capacity_lsb(cover, depth=depth)["capacity_chars"]
        shutil.rmtree(d)

    def test_secure_estimate_is_achievable(self):
        d = tmpdir()
        cover = make_image(os.path.join(d, "c.png"), size=(60, 60))
        info = im.inspect_image(cover)
        n = im.secure_capacity_estimate(info, 1)
        assert 0 < n < info.capacity_chars[1]
        secret = "".join(chr(33 + (i * 7919) % 90) for i in range(n))
        im.encode_image(cover, secret, os.path.join(d, "o.png"), secure=True, password="p",
                        settings=Settings(max_secret_bytes=100000))
        assert im.decode_image(os.path.join(d, "o.png"), "p").message == secret
        shutil.rmtree(d)
