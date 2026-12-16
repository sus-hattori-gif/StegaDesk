# StegaDesk User Manual

Pick a section in the left sidebar. Everything happens on your computer. The **Settings** page switches
between English and Persian (فارسی, right-to-left layout).

## Text

**Encode.** Choose a method, paste or load a cover text (not needed for *Acrostic* and *Emoji*), type the
secret, optionally tick *Encrypt the secret with a password*, and press **Encode**. The stego text appears
below; **Copy** it or **Save stego text…** to a UTF-8 file. A green "✓ Round-trip verified" means the app
decoded its own output successfully before showing it.

**Decode.** Paste the text (or load a file). Leave *Auto-detect* or choose the method yourself (needed for
Acrostic, which cannot be auto-detected). If the message was encrypted, enter the password.

**Scan.** Counts hidden-data patterns (zero-width characters, variation selectors, emoji, look-alike letters,
SNOW lines) without decoding.

Method notes

| Method | Needs cover | Notes |
|---|---|---|
| Zero-Width | yes | ~1 bit per cover character of capacity. Persian text already contains ZWNJ (half-space); see below |
| SNOW | yes | 1 bit per line (trailing space/tab). Save as UTF-8 and do not let editors strip trailing spaces |
| Acrostic | no | Letters A–Z only; generates a cover text whose first letters spell the secret |
| Homoglyph | yes | Needs enough a/e/o/p/c/x letters; replaced letters look identical |
| Variation selector | yes | 1 byte per space in the cover |
| Emoji | no | Up to 200 emoji; some non-ASCII secrets cannot be decoded back (the app warns, see below) |

**Persian and zero-width text.** The Persian half-space (ZWNJ, U+200C) is also the zero-width method's "0" bit.
If your cover contains it the app warns you. Receivers can enable *Strict ZWC decode* in Settings, which ignores
stray zero-width characters and reads only the embedded run.

**Emoji and non-ASCII.** Due to a limitation of the original format, secrets containing some bytes
(for example `é`, `ب`, `ت`, `日本語`) cannot be recovered from emoji output. The app refuses by default and
offers *Encode anyway*. Tick *Encrypt* instead: encrypted payloads always work.

**Encryption.** Uses the original scheme (Fernet/AES-128, key derived from the password with SHA-256) so
messages stay compatible with the original bot. Encrypted payloads are about 1.8× larger, so they need a
longer cover; Acrostic cannot carry them.

## Image

**Encode.** Choose a cover image (PNG, JPEG, BMP, GIF, WebP, TIFF). The app shows its size and capacity at each
LSB depth: 1 bit = safest, 3 bits = most capacity but easier to detect. Type the secret, choose the output
(always PNG) and press **Encode**. *Secure mode* adds a password, scrambles which pixels are used and writes
no header, so the image cannot be detected as stego without the password.

**Decode.** Choose the stego PNG. Standard images decode without a password; secure images need one.

**Scan.** Detects standard-mode data only (secure mode is undetectable by design).

Important: keep the PNG as is. Re-saving as JPEG, screenshots, or messenger "photo" compression destroy hidden data.

## Audio

16-bit PCM WAV only. **Encode** a secret into a WAV (output always WAV), **Decode** it back, or **Scan**.
Stereo files are reduced to mono (original behaviour); the app asks first. 8-bit, 24/32-bit and floating-point
WAVs are rejected (the original method would silently corrupt them): convert them to 16-bit PCM first.

## Learn

23 topics ported from the bot's learning center, method cards, a capacity guide, and two live demos.

## Settings

Language, maximum secret size (default 500 bytes), maximum cover length (default 10,000 characters), strict ZWC
decode, default output folder, optional log file. Logs never contain passwords or messages.

## Safety behaviours

- The app never overwrites a file without asking, including the original input file.
- Output is written to a temporary file, verified by decoding it, and only then moved into place.
- Wrong passwords give a generic message; corrupt or unsupported files give a clear error.
- Passwords and hidden messages are never logged or stored by the app.
