# WeChat Photo Exporter

> Export original photos and videos from the local cache of WeChat (Weixin) 4.x for Windows,
> organized by contact / group / date. **Fully offline — no network, no upload, no third-party login.**

<p align="center">
  <img src="https://img.shields.io/badge/local--only-no%20telemetry-blue.svg" alt="local only">
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-lightgrey.svg" alt="platform">
  <img src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg" alt="python">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="license">
</p>

[中文](README.md) | **English**

---

## ⚠️ Disclaimer — read this first

This tool does **one thing**: it reads the media files that **your own** WeChat client has
**already cached** on **your own** computer, and reorganizes them into readable folders.

- ✅ Reads local files only. Fully offline. **No upload / telemetry code exists in this repo.**
- ✅ Does not and will never provide "read someone else's chat history" or remote access.
- ❌ Does not bypass login, does not touch server-side data, cannot recover media you never downloaded.
- ⚠️ Extracting the database key requires reading another process's memory, which is reverse
  engineering and may violate the WeChat Terms of Service. **Use at your own risk.**
- ⚠️ Do not use this for invading privacy, corporate espionage, or any illegal purpose.

If your use case isn't "organize my own photos on my own machine," this project isn't for you.

## Why this exists

WeChat for Windows stores photos as random `xxxxxxxx.dat` files inside directories named
`md5(session)`. Finding a picture someone sent three years ago means scrolling back through
chat history and saving them one by one.

This project aims to:

1. **Recognize people** — show real nicknames and group names, not `wxid_xxx`
2. **Get the original** — prefer the high-res version, skip thumbnails, dedupe by MD5
3. **Just work** — a single exe, no Python install needed

## Features

| Capability | Detail |
|---|---|
| Real names | Resolved from local `contact.db`: remark > nickname > alias |
| Grouped by date | Photos grouped per day; export path is `photos/2026-12-07/` |
| Original quality | Prefers `_h` (HD) over `_t` (thumbnail), dedupes by content MD5 |
| HEVC support | WeChat's `wxgf` HEVC stills (~23% of samples) decoded **in-process**, no external ffmpeg |
| Videos | mp4s scattered in `msg/video/` are mapped back to sessions by size + timestamp proximity |
| Time window | Last 3 / 7 / 30 / 90 days / all — one click to rescan |
| Selective export | Export only the thumbnails you ticked, or everything |
| Multi-account | Handles every WeChat account ever logged in on this machine |

## Screenshot

![screenshot](docs/screenshot.png)

> Rendered from fictional data (`docs/demo.html`). No real user information.

## Quick start

### Option 1: installer (recommended)

1. Grab the latest `*_installer_vX.Y.Z.exe` from [Releases](../../releases)
2. Install — it goes into `%LOCALAPPDATA%\Programs`, **no admin rights needed**
3. Keep WeChat **logged in**, then launch the app
4. First run unpacks + does an initial sync; give it 5–10 seconds

> Antivirus may flag it. Reason: the program reads another process's memory to extract the
> SQLCipher key — behaviorally identical to malware. The source is fully open; audit it or build it yourself.

### Option 2: from source

```bash
git clone <this-repo>
cd wechat_photo
pip install -r requirements.txt
python app.py            # native window (WebView2)
# or
python server.py         # browser mode → http://127.0.0.1:8765
```

Requirements: Windows 10/11, Python 3.9+, WeChat for Windows **4.x**,
**administrator rights** for the first key extraction, WeChat logged in.

### Build your own exe

```bash
pip install pyinstaller
python make_icon.py
pyinstaller --onefile --windowed --name "WeChatPhotoExporter" --icon build/icon.ico \
  --add-data "web;web" --collect-all webview --collect-all av \
  --hidden-import webview.platforms.edgechromium --hidden-import wcdb \
  --hidden-import zstandard --exclude-module imageio_ffmpeg --exclude-module imageio \
  app.py
```

## How it works

### Account discovery

WeChat 4.x stores data under `xwechat_files/`. Each subdirectory is a logged-in account, named
inconsistently:

```
wxid_abcd1234_0a1b     → wxid_abcd1234
alice_4796             → alice
13800138000_0a1b       → 13800138000
```

`wxid_candidates()` generates every plausible wxid and self-validates each one
(decrypted bytes must match an image magic number).

### Database decryption (SQLCipher / WCDB)

| Step | Method |
|---|---|
| Locate key | Scan the WeChat process memory for the `com.Tencent.WCDB.Config.Cipher` anchor, reconstruct the 32-byte raw key |
| Verify | HMAC page-by-page; one bad page → try next candidate |
| Decrypt | Per-page AES-CBC + reserve-area XOR, rebuild into a plain SQLite file |
| Cache | Plaintext DB cached in `%LOCALAPPDATA%\WeChatPhoto\dbcache\` |

`md5(username)` equals both the `msg/attach/` directory name and the `Msg_<hash>` table name —
that's what links sessions to media.

### Image decryption (V2 format)

```
dat = [AES-128-ECB encrypted header] + [unencrypted middle] + [tail with single-byte XOR]
```

- Key: `aes_key = MD5(str(code) + wxid)[:16]`, where `code` lives in the filename under
  `%APPDATA%\Tencent\xwechat\net*\kvcomm\`
- Header starts with `\x07\x08V2\x08\x07`, followed by a `<6sLLx>` struct holding plaintext length

### About wxgf (HEVC stills)

Earlier versions mistakenly treated `wxgf` as a proprietary animated format that needed
`VoipEngine.dll`. **Wrong.**

```
wxgf file = 32–600 byte custom header + standard HEVC elementary stream
```

- The header length is **not fixed** (observed 32 / 38 / 40 / 42 / 458 / 601 / 613 bytes) —
  you cannot slice at a constant offset
- Reliable cut: find the **VPS start code** `00 00 00 01 40 01`; everything after it is valid HEVC
- Images with alpha carry **two** HEVC layers: a small grayscale mask (`pix_fmt=gray`) followed
  by the color image — take the last segment ≥ 2 KB
- Always **single-frame**: 64/64 samples report `nb_read_frames=1`
- Decoded **in-process with PyAV** (`av.open(io.BytesIO(payload), format="hevc")`), 0.02–0.1 s each

#### Why not call ffmpeg as a subprocess

Originally we did. Worked 73/73 in dev, then **failed 34/55 consistently** in the packaged exe
with `rc=5` and empty stderr. Hypotheses tested:

| Hypothesis | Result |
|---|---|
| ffmpeg not found | No — `/api/env` showed a valid path |
| stdin pipe broken in windowed mode | Switched to temp files, still `rc=5` |
| `CREATE_NO_WINDOW` conflict | Minimal repro: all four variants returned 0 |
| `_MEIPASS` polluting PATH → wrong DLL | PATH trimmed to System32 only, still `rc=5` |
| **Antivirus blocking** | **Yes.** `rc=5` = ERROR_ACCESS_DENIED |

Antivirus heuristics flag "PyInstaller app spawns external exe repeatedly." A minimal repro
calling it 4 times was fine; the real app calling it per-image tripped it.

Switching to in-process PyAV sidestepped it entirely and was 4–20× faster (0.43 s → 0.05 s).
Cost: exe grew from 32 MB to 61 MB (PyAV bundles its own ffmpeg libs).

## Known limitations

| Item | Detail |
|---|---|
| Logged-out accounts have no names | The DB key only exists in memory while that account is logged in |
| Video attribution is inferred | WeChat stores all videos in `msg/video/<YYYYMM>/` with **no session subdirectory**. We match by message file size + timestamp proximity. A video forwarded to multiple groups appears in all of them (intuitively correct). Rarely, two *identical-sized* videos may be swapped |
| Undownloaded originals are gone | WeChat only caches the quality that was displayed in chat |
| Left groups / deleted friends | Not in the contact DB → falls back to `xxxxx@chatroom` |
| WeChat 4.x only | 3.x uses a completely different storage format |
| Windows only | macOS would need `task_for_pid` + path rewrite (PRs welcome) |

## FAQ

**Does it upload my photos?**
No. There is no outbound request anywhere in the codebase; the server binds `127.0.0.1` only.
Grep for yourself, or check `.github/workflows/ci.yml` which fails the build if a network
library ever appears in `requirements.txt`.

**Antivirus flags it.**
Whitelist it, or build from source. Reading another process's memory legitimately looks like malware.

**Why admin rights?**
To read WeChat's process memory. Only needed once; afterwards the key is cached.

**Can it recover deleted chats?**
No. It only handles files that already exist in the local cache.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The single most important rule: **never commit real
user data** — no screenshots with real names, no `.dat` samples, no `dbkeys.json`.

Run `python scripts/guard.py` before every commit; CI enforces it.

## License

[MIT](LICENSE). Use it however you like; don't blame me.

One more time: **only for organizing your own data on your own machine.**
