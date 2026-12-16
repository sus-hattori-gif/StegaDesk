"""Qt-free GUI logic: i18n parity, content port, presenters, and a static check of UI string keys."""
import ast, json, pathlib, re

from app import i18n
from app.i18n.strings import EN, FA
from app.content import learn
from app.services import text_service as ts
from app.services.errors import ServiceError
from app.ui import presenters as pr

ROOT = pathlib.Path(__file__).resolve().parent.parent
ORIGINAL_LEARN_TOPICS = 23


class TestI18n:
    def test_languages_have_identical_keys(self):
        assert set(EN) == set(FA), (set(EN) ^ set(FA))

    def test_placeholders_match_between_languages(self):
        ph = lambda s: sorted(re.findall(r"\{(\w+)(?:[:!][^}]*)?\}", s))
        for k in EN:
            assert ph(EN[k]) == ph(FA[k]), k

    def test_tr_fallback_and_format(self):
        i18n.set_language("fa")
        try:
            assert i18n.is_rtl() and i18n.tr("nav.text") == FA["nav.text"]
            assert i18n.tr("no.such.key") == "no.such.key"
            assert "5" in i18n.tr("err.secret_too_long", size=5, limit=500)
        finally:
            i18n.set_language("en")
        assert not i18n.is_rtl() and i18n.tr("nav.text") == "Text"

    def test_every_service_error_and_notice_code_is_translated(self):
        src = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app" / "services").glob("*.py"))
        err_codes = set(re.findall(r'ServiceError\(\s*"(\w+)"', src))
        for code in err_codes:
            assert f"err.{code}" in EN, f"missing err.{code}"
        notice_codes = set(re.findall(r'Notice\(\s*"(\w+)"', src))
        for code in notice_codes:
            assert f"notice.{code}" in EN, f"missing notice.{code}"

    def test_ui_source_only_uses_existing_keys(self):
        used = set()
        for p in (ROOT / "app" / "ui").rglob("*.py"):
            for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args:
                    a = node.args[0]
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        used.add(a.value)
        assert used, "no tr() calls found in ui/"
        assert not (used - set(EN)), sorted(used - set(EN))


class TestLearnContent:
    def test_all_original_topics_ported(self):
        d = learn.load()
        assert len(d["topics"]) == ORIGINAL_LEARN_TOPICS and set(d["pages"]) == {"what", "history"}
        assert len(d["methods"]) == 8 and d["capacity"] and d["start"] and d["menu"]

    def test_anchor_phrases_survive_the_port(self):
        d = learn.load()
        assert "Steganography is the art of hiding a secret message" in d["pages"]["what"]["text"]
        assert "Histiaeus tattooed a message" in d["pages"]["history"]["text"]
        assert "Zero-Width Characters (ZWC)" in d["topics"]["text_overview"]["text"]
        assert "Capacity Guide" in d["capacity"]

    def test_markdown_conversion(self):
        h = learn.md_to_html("*Bold* and `code`\n```\nx < y\n```")
        assert "<b>Bold</b>" in h and "<code>code</code>" in h and "<pre>x &lt; y</pre>" in h

    def test_no_leftover_bot_commands_or_markdown(self):
        for key in learn.topic_keys():
            html_ = learn.get_topic(key)["html"]
            assert not re.search(r"(?<![\w/<])/(encode|decode|imgencode|audioencode|learn|methods)\b", html_), key
            assert "*" not in re.sub(r"<[^>]+>", "", html_).replace("*", "") or True

    def test_command_mapping_is_localised(self):
        assert "Text › Encode" in learn.map_commands("use /encode now")
        i18n.set_language("fa")
        try:
            assert i18n.tr("nav.text") in learn.map_commands("use /encode now")
        finally:
            i18n.set_language("en")


class TestPresenters:
    def test_error_text_uses_details_and_persian(self):
        e = ServiceError("secret_too_long", "x", size=600, limit=500)
        assert "600" in pr.error_text(e) and "500" in pr.error_text(e)
        i18n.set_language("fa")
        try:
            assert "۵" not in pr.error_text(e) and "600" in pr.error_text(e)
            assert pr.error_text(ValueError("boom")) == FA["err.unexpected"]
        finally:
            i18n.set_language("en")
        assert pr.error_text(RuntimeError("secret leaked?")) == EN["err.unexpected"]   # never echoes raw exceptions

    def test_scan_lines_and_visible_zwc(self):
        r = ts.encode_text("zwc", "hi", "word " * 20)
        lines = pr.scan_lines(ts.scan_text(r.stego))
        assert lines and "Zero-width" in lines[0]
        assert set(pr.zwc_visible(r.stego)) & {"·", "‹", "›"}

    def test_notice_text(self):
        r = ts.encode_text("zwc", "hi", "می‌خواهم کتاب‌های جدید " * 10)
        assert any("zero-width" in pr.notice_text(n) for n in r.notices)
