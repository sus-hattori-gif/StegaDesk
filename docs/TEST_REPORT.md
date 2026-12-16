# Test report (honest status)

Run in the development sandbox (Python 3.12, no PySide6, no Windows, no network):
**190 passed, 0 failed, 3 skipped** (the 3 skipped are the real-Qt tests).

| Area | Result | How |
|---|---|---|
| Original algorithm tests (111 of the original 116) | pass, unmodified | original test files |
| Core unchanged | pass | SHA-256 manifest of `stegano/` |
| Same behaviour as the original | pass | golden vectors generated from original code |
| Cross-compatibility with bot output | pass | frozen bot output decoded by the services |
| Text: all 6 methods, English + Persian | pass | service + UI-logic tests |
| Encryption / wrong password | pass | text, image secure, legacy image payload |
| Image: depths 1–3, RGB/RGBA/gray/JPEG covers, secure mode | pass | service tests |
| Audio: mono, Persian, stereo, 8-bit/int32/float rejected | pass | service tests |
| Invalid/corrupt/empty/missing/truncated files | pass | service tests |
| Overwrite protection, temp-file cleanup | pass | service + UI-logic tests |
| No secrets or passwords in logs | pass | log capture test |
| Offline (no network imports, no Telegram) | pass | static scan test |
| GUI **logic** (page wiring, dialogs, errors, EN/FA switch) | pass | real page code against a fake Qt (`tests/fake_qt.py`) |
| GUI in **real Qt** (rendering, layout, hidden characters in widgets) | **not run here** | `tests/test_ui_qt_smoke.py` — run it on your PC |
| PyInstaller `.exe` | **not built here** | `build_exe.bat` on Windows |
| Windows-specific behaviour | **not run here** | see below |

The 5 retired tests covered Telegram session state (`state.py`), which no longer exists.

## Please run on your Windows machine
1. `run_tests.bat` — the 3 skipped tests should now run and pass. The key one checks that Qt text widgets
   preserve zero-width characters, variation selectors, tabs and trailing spaces exactly.
2. Start the app, switch to Persian, and try one encode/decode per tab.
3. `build_exe.bat`, then launch `dist\StegaDesk\StegaDesk.exe`.
If anything fails, send me the output and I will fix it.
