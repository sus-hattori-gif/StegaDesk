# Migration notes: Telegram bot → StegaDesk

## Architecture
```
Telegram bot                       StegaDesk
------------------------------     ---------------------------------------------
stegano/*  (algorithms)    ──────► stegano/*  byte-identical (tests/test_core_integrity.py enforces)
handlers/* (flow + logic)  ──────► app/services/*  logic (guards, verification, limits)   + app/ui/*  screens
state.py, ratelimit.py     ──────► removed (single local user; widget state)
bot.py, config.py, .env    ──────► removed (no token, no polling)
learn/methods/capacity/…   ──────► app/content/learn_content.json (extracted by tools/port_learn.py)
```
Rule: **algorithms are never edited.** Every fix or guard lives in `app/services/`.

## Decisions applied (approved)
| # | Decision |
|---|---|
| D1 | ZWNJ/Persian + ZWC: warn on encode/scan/decode; opt-in *Strict ZWC decode* (off by default) reading only the longest contiguous zero-width run |
| D2 | Text encryption wired up: password at encode (`encrypt_secret`), at decode (`decrypt_secret`); same crypto module as the bot |
| D3 | Audio: reject non-16-bit WAV; confirmation before stereo→mono |
| D4 | Homoglyph decode: trailing NULs stripped in the service layer (raw core output unchanged) |
| D5 | Emoji: secrets the format cannot recover are refused by default, with *Encode anyway*; encryption avoids the problem |
| D6 | Key derivation for text encryption **unchanged** (SHA-256 of the password) for compatibility |
| D7 | Limits kept (500 B / 10,000 chars) but configurable |
| D8 | Auto-detect keeps the original priority order; added manual method choice and "all matching methods" |
| D9 | Audio detection no longer misses long non-ASCII messages (`has_audio_data` false negative worked around) |

## Differences a user can notice
- Encrypted text payloads: the bot's flow never actually encrypted text (session reset bug); the app does.
- Image/audio encodes are now verified by decoding before the file is saved (additive).
- Text scan also reports variation selectors and emoji (additive).
- Telegram wording in Learn content: command names (`/encode`…) are mapped to the matching pages. Some topics
  still mention Telegram where it is educational (for example platforms that strip whitespace).
- The 5 `test_state.py` tests (Telegram session state) retired with that code.

## Known limitations inherited from the original algorithms (documented, not silently changed)
Emoji non-ASCII issue; homoglyph changes the case of replaced letters; SNOW and homoglyph have no length header;
acrostic is A–Z only and random; secure-mode pixel order depends on CPython's `random.shuffle`; SHA-256 key
derivation for text encryption is weaker than PBKDF2 (a versioned upgrade is possible if you approve breaking
compatibility); audio output is mono. Pure-Python loops make 10+ megapixel images take several seconds.

## Compatibility guarantee and how it is checked
`tests/golden/vectors.json` holds outputs produced by the **original** code (all text methods in English and
Persian, image standard/secure at every depth, audio, acrostic with fixed seed, a Fernet token). The migrated
code must reproduce or decode every one of them.
