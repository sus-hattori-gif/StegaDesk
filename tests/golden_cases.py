"""Deterministic cases whose outputs are frozen from the ORIGINAL Telegram bot code.

compute() is run once against the original code (tools/make_golden.py) to produce
tests/golden/vectors.json, and again by tests/test_golden.py against the migrated core.
Any difference means algorithm behaviour changed.
"""
import hashlib, io, os, random, tempfile
import numpy as np

COVER_EN = ("The quick brown fox jumps over the lazy dog and keeps running across every "
            "field because the weather in the valley is nice today and everyone is happy. ") * 3
COVER_FA = "این یک متن آزمایشی برای پنهان نگاری است و باید به اندازه کافی طولانی باشد تا پیام را در خود جای دهد. " * 4
SNOW_COVER = "\n".join(f"line number {i} of the cover text" for i in range(80))
SECRETS = ["hello", "سلام", "Hello دنیا 123"]


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _cover_array(w, h, mode):
    rs = np.random.RandomState(7)
    return rs.randint(0, 256, (h, w, len(mode)), dtype=np.uint8)


def compute():
    import time
    _real_time = time.time
    time.time = lambda: 1_700_000_000.0  # gzip headers embed mtime; freeze it for reproducible bytes
    try:
        return _compute()
    finally:
        time.time = _real_time


def _compute():
    from PIL import Image
    from scipy.io import wavfile
    from stegano.zwc import encode_zwc, decode_zwc
    from stegano.snow import encode_snow, decode_snow
    from stegano.homoglyph import encode_homoglyph
    from stegano.variation_selector import encode_vs
    from stegano.emoji import encode_emoji
    from stegano.acrostic import encode_acrostic
    from stegano import image_lsb, image_lsb_secure
    from stegano.audio_lsb import encode_audio
    from stegano.crypto import encrypt_secret

    out = {"text": {}, "image": {}, "secure": {}, "audio": {}, "acrostic": {}}
    for i, s in enumerate(SECRETS):
        out["text"][f"zwc_en_{i}"] = encode_zwc(COVER_EN, s)
        out["text"][f"zwc_fa_{i}"] = encode_zwc(COVER_FA, s)
        out["text"][f"snow_{i}"] = encode_snow(SNOW_COVER, s)
        out["text"][f"homoglyph_{i}"] = encode_homoglyph(COVER_EN * 2, s)
        out["text"][f"vs_en_{i}"] = encode_vs(COVER_EN, s)
        out["text"][f"vs_fa_{i}"] = encode_vs(COVER_FA, s)
        out["text"][f"emoji_{i}"] = encode_emoji(s)

    random.seed(1234)
    out["acrostic"]["HELLOWORLD"] = encode_acrostic("HELLOWORLD")

    d = tempfile.mkdtemp()
    for mode in ("RGB", "RGBA"):
        arr = _cover_array(90, 70, mode)
        cp = os.path.join(d, f"c_{mode}.png")
        Image.fromarray(arr, mode).save(cp)
        for depth in (1, 2, 3):
            for compress in (True, False):
                sp = os.path.join(d, "s.png")
                secret = "Hello دنیا " * (10 if compress else 1)
                image_lsb.encode_lsb(cp, secret, sp, depth=depth, compress=compress, use_alpha=(mode == "RGBA"))
                out["image"][f"{mode}_d{depth}_c{int(compress)}"] = _sha(Image.open(sp).tobytes())

    # secure mode: freeze the random salt so output is deterministic
    real = os.urandom
    image_lsb_secure.os.urandom = lambda n: bytes(range(n))
    try:
        for mode in ("RGB", "RGBA"):
            cp = os.path.join(d, f"c_{mode}.png")
            for depth in (1, 2, 3):
                sp = os.path.join(d, "ss.png")
                image_lsb_secure.encode_lsb_secure(cp, "سلام secret " * 5, sp, "pässwörd", depth=depth,
                                                   use_alpha=(mode == "RGBA"))
                out["secure"][f"{mode}_d{depth}"] = _sha(Image.open(sp).tobytes())
    finally:
        image_lsb_secure.os.urandom = real

    rs = np.random.RandomState(11)
    pcm = rs.randint(-3000, 3000, 12000).astype(np.int16)
    wp = os.path.join(d, "in.wav"); wavfile.write(wp, 8000, pcm)
    op = os.path.join(d, "out.wav")
    encode_audio(wp, "Hello دنیا", op)
    _, res = wavfile.read(op)
    out["audio"]["mono16"] = _sha(res.tobytes())

    # a Fernet token made now, frozen: later runs must still decrypt it
    out["crypto_token"] = encrypt_secret("سلام دنیا", "pw-ä")
    return out
