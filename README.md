# StegaDesk — offline steganography desktop app

A fully offline, standalone desktop version of the StegaBot Telegram bot. All original steganography
algorithms are preserved **byte-for-byte** and run locally: no Telegram account, bot token, internet
connection, server, cloud service, analytics or telemetry.

**Features** (all from the original bot)

| Area | Methods |
|---|---|
| Text | Zero-width characters, SNOW whitespace, acrostic, Unicode homoglyph, variation selector, emoji |
| Image | LSB in PNG (depth 1–3, optional alpha, gzip), **secure mode** (PBKDF2-SHA256 + Fernet/AES-128 + password-scrambled pixel order, no header) |
| Audio | LSB in 16-bit PCM WAV |
| Other | Auto-detection, scanning, password encryption of text secrets, learning center (23 topics), capacity guide, live demos |
| UI | PySide6 GUI, English and Persian (RTL), UTF-8 everywhere |

## Install (Windows 10/11)

1. Install **Python 3.11 or newer** from python.org (tick *Add python.exe to PATH*).
2. Open a terminal in this folder and run:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python run_stegadesk.py
   ```
   (or double-click `run_app.bat` after installing the requirements).

Packages are installed once, then the app never needs the internet again. On macOS/Linux the same
commands work (`source .venv/bin/activate`).

## Standalone .exe (optional)

Run `build_exe.bat` (installs PyInstaller, builds `dist\StegaDesk\StegaDesk.exe`). The folder can be
copied to any Windows PC; no Python needed. Note: scipy makes the folder large (about 300 MB).

## Tests

```
pip install -r requirements-dev.txt
run_tests.bat            (or: python -m pytest -v)
```
What the suite covers is listed honestly in `docs/TEST_REPORT.md`, including what could not be run in
the development environment (real-Qt rendering, the PyInstaller build).

## Project layout

```
stegano/       original algorithms, UNCHANGED (hash-checked by tests)
app/services/  UI-free logic: guards, verification, validation, encryption wiring, file safety
app/ui/        PySide6 pages (thin layer over services)
app/i18n/      English + Persian strings
app/content/   Learn-center content ported from the bot
tests/         original tests + golden vectors + service tests + GUI-logic tests
docs/          USER_MANUAL.md, MIGRATION_NOTES.md, TEST_REPORT.md, analysis/plan, legacy bot docs
tools/         golden-vector and content-port scripts, stand-in test runner
```

See `docs/USER_MANUAL.md` to use the app and `docs/MIGRATION_NOTES.md` for what changed from the bot.
