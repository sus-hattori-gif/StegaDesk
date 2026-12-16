"""Guardrails R1/R3: the migrated core must be byte-identical to, and behave exactly like, the original."""
import hashlib, json, pathlib

from tests import golden_cases

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden"


class TestManifest:
    def test_core_files_unchanged(self):
        expected = {}
        for line in (GOLDEN / "stegano_manifest.sha256").read_text().splitlines():
            digest, name = line.split(None, 1)
            expected[name.strip()] = digest
        actual = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT / "stegano").glob("*.py")}
        assert actual == expected, "stegano/ differs from the original bot code"


class TestGoldenVectors:
    @classmethod
    def _vectors(cls):
        return json.loads((GOLDEN / "vectors.json").read_text(encoding="utf-8"))

    def test_all_outputs_match_original(self):
        frozen = self._vectors()
        now = golden_cases.compute()
        for group in ("text", "acrostic", "image", "secure", "audio"):
            for key, value in frozen[group].items():
                assert now[group][key] == value, f"{group}/{key} differs from original"
            assert set(now[group]) == set(frozen[group])

    def test_original_fernet_token_still_decrypts(self):
        from stegano.crypto import decrypt_secret
        assert decrypt_secret(self._vectors()["crypto_token"], "pw-ä") == "سلام دنیا"
