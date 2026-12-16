"""Acceptance: the application must work with no Telegram, no network, no cloud."""
import ast, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
FORBIDDEN = {"socket", "urllib", "urllib3", "requests", "http", "httpx", "aiohttp", "telegram", "ftplib", "smtplib",
             "websockets", "dotenv", "ssl", "xmlrpc", "webbrowser"}


class TestOffline:
    def test_no_network_capable_imports(self):
        hits = []
        for p in list((ROOT / "app").rglob("*.py")) + list((ROOT / "stegano").rglob("*.py")):
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else ([n.module] if isinstance(n, ast.ImportFrom) and n.module else [])
                hits += [(p.name, m) for m in mods if m.split(".")[0] in FORBIDDEN]
        assert not hits, hits

    def test_no_telegram_api_usage_in_code(self):
        needles = ("bot_token", "applicationbuilder", "getupdates", "run_polling", "api.telegram.org", "inlinekeyboard")
        for p in list((ROOT / "app").rglob("*.py")) + list((ROOT / "stegano").rglob("*.py")):
            low = p.read_text(encoding="utf-8").lower()
            for n in needles:
                assert n not in low, (p.name, n)

    def test_requirements_do_not_include_network_libraries(self):
        reqs = (ROOT / "requirements.txt").read_text().lower()
        for lib in ("telegram", "requests", "dotenv", "httpx", "aiohttp"):
            assert lib not in reqs
