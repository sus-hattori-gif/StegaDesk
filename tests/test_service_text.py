"""Text service: guards, verification, encryption, Persian/English, D1/D2/D4/D5/D8 behaviour."""
import json, pathlib

from app.services import text_service as ts
from app.settings import Settings
from tests import golden_cases
from tests.helpers import expect_code

COVER_EN = golden_cases.COVER_EN
COVER_FA = golden_cases.COVER_FA
SNOW = golden_cases.SNOW_COVER
SECRETS = ["hello", "سلام", "Hello دنیا 123"]
ZWNJ_COVER = "می‌خواهم کتاب‌های جدید را بخوانم و همچنین می‌خواهم فیلم‌های خوب را ببینم تا وقتی که همه چیز تمام شود. " * 3


BIG_SNOW = "x\n" * 1500


def cover_for(method, big=False):
    if method == "snow":
        return BIG_SNOW if big else "\n".join(f"line {i}" for i in range(300))
    return COVER_EN * (20 if big else 3)


class TestRoundtrip:
    def test_every_method_english_and_persian(self):
        for method in ("zwc", "snow", "homoglyph", "variation_selector"):
            for secret in SECRETS:
                cover = cover_for(method)
                r = ts.encode_text(method, secret, cover)
                assert r.verified, (method, secret, r.notices)
                d = ts.decode_text(r.stego, method)
                assert d.found and d.message == secret, (method, secret, d.message)

    def test_auto_detect_matches_original_order(self):
        for method in ("zwc", "snow", "homoglyph", "variation_selector"):
            r = ts.encode_text(method, "hello", cover_for(method))
            d = ts.decode_text(r.stego)
            assert d.method == method and d.message == "hello"

    def test_emoji_and_acrostic(self):
        r = ts.encode_text("emoji", "سلام")
        assert r.verified and ts.decode_text(r.stego).message == "سلام"
        r = ts.encode_text("acrostic", "Hello")
        assert r.verified and ts.decode_text(r.stego, "acrostic").message == "HELLO"

    def test_homoglyph_trailing_nuls_removed(self):
        r = ts.encode_text("homoglyph", "hello", COVER_EN * 3)
        assert ts.decode_text(r.stego).message == "hello"  # raw core output would end with NULs (D4)


class TestGuards:
    def test_capacity_guard(self):
        e = expect_code("cover_too_short", ts.encode_text, "zwc", "x" * 50, "tiny cover")
        assert e.details["needed_bits"] > e.details["capacity_bits"]
        expect_code("cover_too_short", ts.encode_text, "variation_selector", "x" * 30, "a b c")
        expect_code("cover_too_short", ts.encode_text, "snow", "hello", "one\ntwo")
        expect_code("cover_too_short", ts.encode_text, "homoglyph", "hello", "zzz yyy")

    def test_limits_and_empty_inputs(self):
        expect_code("secret_too_long", ts.encode_text, "zwc", "x" * 501, COVER_EN)
        expect_code("cover_too_long", ts.encode_text, "zwc", "x", "a " * 6000)
        expect_code("empty_secret", ts.encode_text, "zwc", "", COVER_EN)
        expect_code("empty_cover", ts.encode_text, "zwc", "x", "   ")
        expect_code("unknown_method", ts.encode_text, "rot13", "x", COVER_EN)
        expect_code("empty_input", ts.decode_text, "")

    def test_limits_are_configurable_with_original_defaults(self):
        s = Settings()
        assert (s.max_secret_bytes, s.max_cover_chars) == (500, 10_000)
        expect_code("secret_too_long", ts.encode_text, "zwc", "abcdef", COVER_EN, settings=Settings(max_secret_bytes=5))
        assert ts.encode_text("zwc", "x" * 600, COVER_EN * 40, settings=Settings(max_secret_bytes=1000, max_cover_chars=50000)).verified

    def test_acrostic_charset(self):
        for bad in ("hi there", "abc1", "سلام"):
            expect_code("acrostic_charset", ts.encode_text, "acrostic", bad)


class TestEncryption:
    def test_roundtrip_all_cover_methods(self):
        for method in ("zwc", "snow", "homoglyph", "variation_selector", "emoji"):
            cover = cover_for(method, big=True)
            r = ts.encode_text(method, "Hello دنیا", cover, password="گذرواژه-pw")
            assert r.encrypted and r.verified, method
            hidden_only = ts.decode_text(r.stego, method)
            assert hidden_only.looks_encrypted and "Hello" not in hidden_only.message
            d = ts.decode_text(r.stego, method, password="گذرواژه-pw")
            assert d.decrypted and d.message == "Hello دنیا"

    def test_wrong_password(self):
        r = ts.encode_text("zwc", "secret", COVER_EN * 8, password="right")
        expect_code("wrong_password", ts.decode_text, r.stego, "zwc", password="wrong")

    def test_acrostic_cannot_be_encrypted(self):
        expect_code("acrostic_no_encryption", ts.encode_text, "acrostic", "HELLO", password="pw")


class TestPersianZeroWidth:
    """D1: ZWNJ is normal Persian text and collides with the ZWC method."""

    def test_clean_persian_detected_as_zwc_like_original_but_empty(self):
        d = ts.decode_text(ZWNJ_COVER)
        assert d.method == "zwc" and not d.found
        assert any(n.code == "zwc_no_payload" for n in d.notices)

    def test_warning_on_encode_and_strict_decode(self):
        r = ts.encode_text("zwc", "hi", ZWNJ_COVER)
        assert any(n.code == "cover_has_zero_width" for n in r.notices)
        plain = ts.decode_text(r.stego, "zwc")
        assert plain.message != "hi"                       # original behaviour: corrupted
        strict = ts.decode_text(r.stego, "zwc", settings=Settings(strict_zwc_decode=True))
        assert strict.found and strict.message == "hi"
        assert r.verified and any(n.code == "needs_strict_zwc" for n in r.notices)

    def test_strict_auto_skips_false_zwc(self):
        r = ts.encode_text("variation_selector", "hello", ZWNJ_COVER)
        assert ts.decode_text(r.stego).method == "zwc"      # original auto order, unchanged
        d = ts.decode_text(r.stego, settings=Settings(strict_zwc_decode=True))
        assert d.method == "variation_selector" and d.message == "hello"

    def test_strict_matches_plain_on_normal_output(self):
        r = ts.encode_text("zwc", "Hello دنیا", COVER_EN)
        s = Settings(strict_zwc_decode=True)
        assert ts.decode_text(r.stego, "zwc", settings=s).message == ts.decode_text(r.stego, "zwc").message == "Hello دنیا"


class TestEmojiGuard:
    """D5: original emoji format cannot round-trip some bytes; we refuse by default."""

    def test_blocked_then_forced_then_encrypted(self):
        for bad in ("é", "ب", "日本語"):
            expect_code("emoji_unrecoverable", ts.encode_text, "emoji", bad)
        r = ts.encode_text("emoji", "é", force=True)
        assert not r.verified and any(n.code == "emoji_unrecoverable" for n in r.notices)
        ok = ts.encode_text("emoji", "é", password="pw")
        assert ok.verified and ts.decode_text(ok.stego, password="pw").message == "é"

    def test_too_long(self):
        expect_code("emoji_too_long", ts.encode_text, "emoji", "a" * 500, settings=Settings(max_secret_bytes=1000))


class TestDetectAndScan:
    def test_scan_counts(self):
        stego = ts.encode_text("zwc", "hi", COVER_EN).stego
        rep = ts.scan_text(stego)
        assert rep.zwc > 0 and not rep.clean
        assert ts.scan_text("plain clean text").clean
        assert ts.scan_text(ts.encode_text("variation_selector", "hi", COVER_EN).stego).variation_selector == 2
        assert ts.scan_text(ts.encode_text("emoji", "hi").stego).emoji >= 2

    def test_detect_all_lists_multiple(self):
        both = ts.encode_text("zwc", "hi", COVER_EN).stego
        both = ts.encode_text("variation_selector", "yo", both).stego
        assert ts.detect_all(both)[:2] == ["zwc", "variation_selector"]

    def test_snow_survives_crlf(self):
        stego = ts.encode_text("snow", "hello", SNOW).stego
        assert ts.decode_text(stego.replace("\n", "\r\n"), "snow").message == "hello"


class TestOriginalBotCompatibility:
    """R4: output frozen from the original bot must decode in the desktop services."""

    def test_frozen_text_vectors(self):
        frozen = json.loads((pathlib.Path(__file__).parent / "golden" / "vectors.json").read_text(encoding="utf-8"))["text"]
        for i, secret in enumerate(SECRETS):
            for key, method in (("zwc_en", "zwc"), ("zwc_fa", "zwc"), ("snow", "snow"), ("homoglyph", "homoglyph"),
                                ("vs_en", "variation_selector"), ("vs_fa", "variation_selector"), ("emoji", "emoji")):
                d = ts.decode_text(frozen[f"{key}_{i}"], method)
                if key == "snow" and i == 2:  # 80-line cover: the ORIGINAL core silently truncated this one
                    assert d.found and d.message.startswith("Hello"), d.message
                    continue
                assert d.found and d.message == secret, (key, i, d.message)
                assert ts.decode_text(frozen[f"{key}_{i}"]).method in ts.METHODS
