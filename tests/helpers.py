import os, shutil, tempfile
import numpy as np
from PIL import Image
from scipy.io import wavfile

from app.services.errors import ServiceError


def tmpdir():
    return tempfile.mkdtemp(prefix="stegadesk_test_")


def expect_code(code, fn, *args, **kwargs):
    """Assert fn raises ServiceError with the given code (or any code in a set/tuple)."""
    codes = {code} if isinstance(code, str) else set(code)
    try:
        fn(*args, **kwargs)
    except ServiceError as e:
        assert e.code in codes, f"expected {codes}, got {e.code}: {e.message}"
        return e
    raise AssertionError(f"did not raise ServiceError {codes}")


def make_image(path, size=(120, 100), mode="RGB", seed=1):
    arr = np.random.RandomState(seed).randint(0, 256, (size[1], size[0], len(mode)), dtype=np.uint8)
    Image.fromarray(arr, mode).save(path)
    return path


def make_wav(path, samples=40000, channels=1, dtype="int16", rate=8000, seed=3):
    rs = np.random.RandomState(seed)
    shape = (samples,) if channels == 1 else (samples, channels)
    if dtype == "int16":
        data = rs.randint(-3000, 3000, shape).astype(np.int16)
    elif dtype == "uint8":
        data = rs.randint(0, 255, shape).astype(np.uint8)
    elif dtype == "int32":
        data = (rs.randint(-3000, 3000, shape) * 65536).astype(np.int32)
    else:
        data = rs.uniform(-1, 1, shape).astype(np.float32)
    wavfile.write(path, rate, data)
    return path


def listdir_clean(d):
    return sorted(os.listdir(d))
