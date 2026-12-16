# StegaBot → Offline Desktop App: Analysis & Migration Plan

Status: analysis and plan as approved. Execution results: see MIGRATION_NOTES.md and TEST_REPORT.md.
Scope examined: all 5,416 lines of Python in `stegabot-master` (bot, handlers, `stegano/` core, tests, docs).

## 1. Method and baseline

- Read every module, handler, test list and doc file.
- Ran the original test suite with a stand-in runner (pytest cannot be installed offline in the sandbox): **116 passed, 0 failed**, matching the README's claim.
- Probed edge cases by executing the original code (Persian text, emoji, audio/image formats, timing). Results are in section 5.
- Sandbox limits: no network, no Windows, **PySide6 is not installed**. I can test the core and service layers here. I cannot launch the GUI or build the `.exe` here (see section 7).

## 2. Component classification

**Core (reuse unchanged)** — `stegano/`: `utils`, `crypto`, `zwc`, `snow`, `acrostic`, `homoglyph`, `variation_selector`, `emoji`, `image_lsb`, `image_lsb_secure`, `audio_lsb`, `detect`. These have no Telegram imports.

**Telegram-specific (remove / replace)** — `bot.py` (polling, routers, command menu), `handlers/*` (UI flow, inline keyboards, file transfer), `state.py` (per-chat session machine), `ratelimit.py`, `config.py` (bot token, `python-dotenv`), `.env.example`.

**Mixed: logic hidden in handlers (must be preserved in a service layer)**:
- Capacity guard before encoding (`capacity_check`). This is load-bearing: SNOW and homoglyph silently truncate if capacity is insufficient.
- Round-trip verification after encoding.
- Size limits (500-byte secret, 10,000-char cover).
- Convert-to-PNG step for image input.
- Decode flows: standard LSB first, then secure LSB with passphrase, plus the legacy "standard LSB payload encrypted with `crypto.py`" path.
- Audio checks: `.wav` extension, `has_audio_data` pre-check.

**Educational content** — `learn.py` (20 topics), `methods.py`, `capacity.py`, `start.py`, `demo.py`. Telegram Markdown text that moves into an in-app Learn section.

## 3. Feature inventory

| # | Feature | Module | Key facts |
|---|---|---|---|
| 1 | Zero-width chars | `zwc` | bit 0=U+200C, 1=U+200D, byte separator U+200B; inserted after first space; ~1 bit/char |
| 2 | SNOW whitespace | `snow` | trailing space=0, tab=1, one bit per line; no length header |
| 3 | Acrostic | `acrostic` | generates cover from a word bank (random choice, A–Z only); decode = first letters, uppercase |
| 4 | Homoglyph | `homoglyph` | a,e,o,p,c,x ↔ Cyrillic; bit 1 = substitute |
| 5 | Variation selector | `variation_selector` | 1 byte per space, U+FE00–FE0F / U+E0100–E01EF |
| 6 | Emoji | `emoji` | 64-emoji pool = 6 bits + skin tone = 2 bits per byte; 🔑 terminator; max 200 emoji |
| 7 | Image LSB (standard) | `image_lsb` | 8-byte magic header `LS`, depth 1–3, gzip if >50 B and smaller, optional alpha, PNG out |
| 8 | Image LSB (secure) | `image_lsb_secure` | no magic header; PBKDF2-SHA256 (100k, 16-byte salt) → Fernet key + shuffle seeds; decoder tries depth × channels |
| 9 | Audio LSB | `audio_lsb` | 16-bit PCM WAV, 32-bit length header in first 32 sample LSBs |
| 10 | Auto-detect (text) | `detect` | priority order: ZWC → VS → emoji → homoglyph → SNOW |
| 11 | Detect/scan | handlers | text scan, image scan (standard mode only), audio scan |
| 12 | Text encryption | `crypto` | Fernet, key = SHA-256(passphrase), base64 wrapped; used by text flow and legacy image decode |
| 13 | Learn / methods / capacity / demos | handlers | 20 learn topics, method cards, capacity guide, text and image demos |

Languages: all text paths are UTF-8; Persian secrets round-trip through ZWC, VS, SNOW, emoji (with caveats below), standard and secure image, and audio.

## 4. Telegram → desktop mapping

| Telegram | Desktop equivalent |
|---|---|
| `/start` | Dashboard |
| `/encode`, `/decode`, `/detect` | Text page: Encode / Decode / Scan tabs |
| `/imgencode`, `/imgdecode`, `/imgdetect`, `/imgdemo` | Image page (depth selector, secure-mode toggle, passphrase) |
| `/audioencode`, `/audiodecode`, `/audiodetect` | Audio page |
| `/encrypt on\|off` | Per-operation "Encrypt" checkbox + password field |
| `/methods`, `/learn`, `/capacity`, `/demo` | Learn page, capacity calculator, demo buttons |
| Send-as-document warnings | Removed; files are read and written locally |
| Rate limiter, session state | Removed (single local user; widget state) |

## 5. Findings in the original (preserve, or decide explicitly)

1. **Text encryption never ran in the bot.** `/encode` resets the session (clearing the encrypt flag), and no code ever sets `passphrase`. `crypto.py` works and is tested, but the flow was dead. The text decode flow also has no decryption step.
2. **Persian ZWNJ collides with ZWC.** U+200C is a normal Persian character. Clean Persian text is flagged `zwc` by detection, and a Persian cover containing ZWNJ corrupts ZWC decoding (confirmed: decoded "hi" came back as garbage).
3. **Emoji method fails for many non-ASCII secrets.** Bytes 0x98–0x9F, 0xA8–0xAB, 0xC0–0xC3 map to pool emoji that are two code points (☀️ ❄️ ✈️ ❤️), which the decoder never matches. Confirmed failures: `é`, `café`, `ب`, `تست`, `日本語`. `سلام` happens to work. Persian letters ب ت ث are affected.
4. **Homoglyph decode appends NUL characters** (it reads every eligible letter after the payload). The bot's own `.strip()` verification would report a mismatch. Also, bit 1 on an uppercase letter becomes a lowercase homoglyph (case change).
5. **Acrostic has no decode entry point** in the bot (function exists, not auto-detected) and supports A–Z only; spaces, digits and Persian return `None`.
6. **Audio silently mangles non-16-bit input**: 8-bit WAV is not rescaled, float32 WAV becomes near-silence, int32 is truncated, stereo is reduced to mono (channel 2 dropped).
7. **VS detection false-positives on ordinary emoji** (U+FE0F is a variation selector).
8. **Encryption overhead**: `encrypt_secret` base64-wraps Fernet output twice, so a 5-char secret becomes about 136 bytes to hide. That exceeds emoji capacity sooner, and acrostic cannot carry base64 at all.
9. **`/detect` scan omits VS and emoji** even though decode supports them.
10. **Dependencies**: `requirements.txt` omits Pillow, numpy, scipy, which the code imports.
11. **Logging**: `imgdecode` handler logs the first 50 chars of decoded content (Telegram-side only; must not carry over).
12. **Cross-version risk**: secure-mode pixel order depends on CPython's `random.Random.shuffle`. I'll add golden vectors from the original code so any drift is caught.
13. **Crypto strength**: `crypto.py` uses unsalted SHA-256 key derivation. Kept for compatibility (no replacing established implementations); see decision D6.

14. **(found during migration) Audio `has_audio_data` false negative:** it decodes only the first 1,000 payload bits as strict UTF-8, so long Persian messages (cut mid-character) are reported as "no hidden data" although `decode_audio` recovers them. Handled in the service layer (D9).
15. **(found during migration) ZWNJ-only decode:** clean Persian text with 8+ ZWNJ decodes "successfully" to NUL bytes. The service layer treats NUL-only output as "no payload".
16. **(found during migration) gzip timestamps:** compressed image payloads embed the current time in the gzip header, so identical inputs give different bytes from second to second. Harmless; the golden-vector harness freezes the clock.

Performance (original pure-Python loops): 3 MP image ≈ 1.8 s standard encode, 0.8 s secure encode. Acceptable with a worker thread and busy indicator.

## 6. Target architecture

```
stegadesk/
├─ stegano/            ORIGINAL algorithms, byte-identical (SHA-256 manifest test enforces this)
├─ app/
│  ├─ services/        text, image, audio, crypto, detect services (capacity guards, verification,
│  │                   limits, validation, overwrite checks): all former handler logic, UI-free
│  ├─ settings.py      JSON config in user profile (limits, language, default output dir)
│  ├─ logging_setup.py never logs passwords or content
│  ├─ i18n/            en + fa strings, RTL switching
│  ├─ content/         Learn / methods / capacity text migrated from handlers
│  └─ ui/              PySide6: main window, pages, QThread workers, dialogs
├─ tests/              original tests untouched + golden vectors + service + GUI smoke (offscreen)
├─ docs/               user manual, legacy SPEC/ARCHITECTURE archived and updated
├─ requirements.txt, requirements-dev.txt, stegadesk.spec (PyInstaller), README.md
```

Guardrails:
- **R1** `stegano/*.py` is never edited. Any fix lives in the service layer, or is a separately approved, versioned change.
- **R2** The original tests run unmodified. `test_state.py` (5 tests) covers Telegram session state and retires with it, leaving 111 core tests that must stay green.
- **R3** Golden vectors are generated from the original code now (seeding the random acrostic and the secure-mode salt) and checked on every run.
- **R4** Cross-compatibility: stego output from the bot decodes in the desktop app and vice versa.

## 7. Staged plan (each stage gated by tests)

| Stage | Work | Gate |
|---|---|---|
| S0 | Golden vectors + hash manifest from original | vectors committed |
| S1 | Copy `stegano/` + tests verbatim | 111/111 pass |
| S2 | Services layer (guards, verification, limits, validation) | service tests + golden vectors |
| S3 | Headless end-to-end tests: text/image/audio, Persian + English, wrong password, corrupt/unsupported files | all green |
| S4 | GUI shell, i18n/RTL, Text page | offscreen smoke tests |
| S5–S6 | Image page, Audio page | smoke tests |
| S7 | Dashboard, Learn, Settings | smoke tests |
| S8 | Hardening: overwrite confirmation, no-secret-logging test, fuzz on corrupt files | green |
| S9 | PyInstaller spec, Windows run instructions | built on your machine |
| S10 | README, manual, final acceptance matrix | matrix filled with *tested* items only |

Honest limits: GUI stages (S4–S7) can be written here but not executed, because PySide6 is absent. I will mark them "implemented, not run in sandbox" until you run the provided smoke tests on Windows. The `.exe` must be built on your Windows machine (scipy makes it large).

## 8. Decisions needed before S2

- **D1 Persian ZWNJ + ZWC:** (a) warn when the cover contains zero-width characters and recommend another method; (b) also add an opt-in "strict decode" reading only the contiguous embedded run. *Recommend a + b, strict off by default.*
- **D2 Text encryption:** wire it up properly (password at encode, decrypt at decode), using the unchanged `crypto.py`. *Recommend yes.*
- **D3 Audio input:** reject non-16-bit WAV with a clear message, and warn before stereo→mono. *Recommend yes.*
- **D4 Homoglyph NULs:** strip trailing NULs at the service layer for display and verification; raw output stays available. *Recommend yes.*
- **D5 Emoji bug:** keep original encoding (compatible), but warn or block secrets containing affected bytes, and offer encrypted (base64) payloads as the workaround. Fixing the decoder would be a format change. *Recommend warn + document; fix only if you approve a versioned change.*
- **D6 Stronger KDF for text encryption:** defer; changing it breaks decryption of existing messages.
- **D7 Limits:** keep 500 B / 10,000 chars as defaults, but configurable in Settings.
- **D8 Decode UX:** keep original auto-detect order, and add a manual method override plus "all matching methods" display (additive).
