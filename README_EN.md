# WeChat Photo Exporter

<p align="center">
  <img src="docs/screenshot.svg" width="920" alt="WeChat Photo Exporter UI">
</p>

<h3 align="center">Turn WeChat's scrambled local cache into a photo album you can actually browse.</h3>

<p align="center">
  Export originals by <b>contact / group / date</b> · Double-click to run · 100% offline
</p>

<p align="center">
  <a href="#-disclaimer"><img src="https://img.shields.io/badge/local--only-no%20telemetry-blue.svg" alt="local only"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-lightgrey.svg" alt="platform">
  <img src="https://img.shields.io/badge/WeChat-4.x-07C160.svg" alt="wechat 4.x">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="license">
</p>

<p align="center">
  <a href="README.md">中文</a> · <b>English</b> · <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <sub>No network · No upload · No access to anyone else's data · Fully open source</sub>
</p>

---

## What is this

A small Windows tool. WeChat for Windows quietly caches every image you've ever viewed — but it stores them as unreadable `a1b2c3d4.dat` files:

- Filenames are random hashes — no clue what they are
- Folder names are `md5(session)` — `7f3a9c...`, no clue who it is
- The images themselves are in a proprietary encrypted format — double-click does nothing
- You can scroll back through chat history, but there's no "export all"

**This tool translates that mess into folders you can open, copy, and back up directly.**

After one run you get a tree like this:

```
export/
├── Product Team/
│   ├── photos/
│   │   ├── 2026-12/20261201_090511_e5f6a7b8.jpg
│   │   └── 2026-11/20261120_183000_1a4dd70a.jpg
│   └── videos/
│       └── 2026-11/20261118_142233_9c8d1e2f.mp4
└── Alice/
    └── photos/
        └── 2026-12/20261210_164420_4b5a6c7d.png
```

Date, source, original quality — all preserved. Browse it in any photo viewer, sync it to any cloud drive, copy it to a USB stick.

## When you'd want this

Not everyone needs it. But in these situations it beats scrolling through chat history:

| Scenario | The old way | With this |
|---|---|---|
| **Backing up before switching PCs** | Three years, a dozen groups, saving one image at a time | Pick "All", export once, sorted by group and day |
| **Finding an image you half-remember** | "Some group, sometime last year" → two hours of scrolling | Search the group, check the date, find it in seconds |
| **WeChat is eating 80GB** | Settings just says "clear cache" with no detail | Export first, see what's actually there, then decide |
| **Collecting client assets from groups** (e-commerce, media) | Product photos scattered across chat, no way to archive | One folder per client, assets auto-organized |
| **A real backup of family photos** | WeChat's album is cloud storage — not *your* files | Plain JPGs on your disk, in your backup |
| **Keeping important screenshots** | Contracts and receipts buried in chat | Archived by date, easy to find |

## Why it's good

| | |
|---|---|
| **Recognizes people** | Shows real nicknames and group names, not `wxid_xxx`. Remark > nickname > alias |
| **Originals, not thumbnails** | WeChat stores several quality tiers per image; the tool picks the best one and dedupes by MD5 |
| **Double-click and go** | Installer included. No Python, no command line, no configuration |
| **Your photos never leave** | Zero outbound network code. Server binds to `127.0.0.1` only. Grep it yourself |
| **Free, open source, no ads** | MIT. No "free version limited to 20 images", no QR-code login, no subscription |
| **Handles weird formats** | ~23% of WeChat images are HEVC. Many tools export them broken; this one decodes them |

## Features

| Capability | Detail |
|---|---|
| Real names | Resolved from local `contact.db`: remark > nickname > alias |
| Grouped by date | Photos grouped per day; export path is `photos/2026-12-07/` |
| Original quality | Prefers `_h` (HD) over `_t` (thumbnail), dedupes by content MD5 |
| HEVC support | WeChat's `wxgf` HEVC stills (~23% of samples) decoded **in-process**, no external ffmpeg |
| Videos too | Matches loose `msg/video/` mp4s back to sessions by file size + nearest timestamp |
| Time window | 3 days / 7 days / 1 month / 3 months / all — one click to rescan |
| Selective export | Export only the images you ticked, or everything |
| Multi-account | Lists every WeChat account that has ever logged in on this PC |
| Friends/groups split | Left pane separates friends, groups, and others, with counts and sticky headers |

## Quick start

### Option 1: Installer (recommended)

1. Download the latest `WeChatPhotoExporter-vX.Y.Z-Setup.exe` from [Releases](../../releases)
2. Run it — installs per-user, **no admin rights needed**
3. Keep WeChat **logged in**, then launch the app from the Start menu or desktop
4. First launch initializes and syncs; wait 5–10 seconds

> Antivirus may flag it. Reason: the tool reads another process's (WeChat's) memory to extract the
> database key — behaviorally identical to malware. The entire source is open; audit it or build it yourself.

### Option 2: From source

```bash
git clone https://github.com/beizhaiai-gif/wechat-photo-exporter.git
cd wechat-photo-exporter
pip install -r requirements.txt
python app.py            # native window (WebView2)
# or
python server.py         # browser mode, open http://127.0.0.1:8765
```

Requirements:

- Windows 10 / 11 (needs WebView2 — preinstalled on modern Windows)
- Python 3.9+
- WeChat for Windows 4.x (3.x uses a completely different storage format)
- First key extraction needs **admin rights** and WeChat being logged in

### Build the exe yourself

```bash
pip install pyinstaller
python make_icon.py
pyinstaller --onefile --windowed --name "微信图片整理" --icon build/icon.ico \
  --add-data "web;web" --collect-all webview --collect-all av \
  --hidden-import webview.platforms.edgechromium --hidden-import wcdb \
  --hidden-import zstandard --exclude-module imageio_ffmpeg --exclude-module imageio \
  app.py
```

Or just double-click `打包.bat` on Windows.

## How to use

1. **Top** — one card per WeChat account: nickname, avatar, session/image/video counts. Click to filter; the card stays highlighted
2. **Top right** — switch the sync time window; clicking rescans immediately
3. **Left** — friends / groups / others in three sections with counts and sticky headers; searchable
4. **Right** — open a session, images grouped by date, each one tickable, select-all / clear on top
5. **Export** — nothing ticked exports everything; ticked exports only those images

## How it works

<details>
<summary>Technical details (click to expand)</summary>

### 1. Accounts and data root

WeChat 4.x stores data under `xwechat_files/` (can be on `C:\`, `D:\Program Files (x86)\`, etc.).
Each subfolder is a previously-logged-in account, named like:

```
wxid_abcd1234_0a1b     → wxid_abcd1234
alice_4796             → alice
13800138000_0a1b       → 13800138000
```

The naming isn't consistent, so `wxid_candidates()` generates every plausible wxid and
self-validates each one (decryption must produce the image magic bytes).

### 2. Databases (SQLCipher / WCDB)

`contact.db` / `session.db` / `head_image.db` are SQLCipher-encrypted:

| Step | Approach |
|---|---|
| Locate key | Scan WeChat process memory for the `com.Tencent.WCDB.Config.Cipher` anchor, reconstruct the 32-byte raw key |
| Verify | HMAC-check page by page; on any mismatch try the next candidate |
| Decrypt | Per-page AES-CBC + reserve-area XOR, rebuild a plaintext SQLite file |
| Cache | Cache plaintext DBs under `%LOCALAPPDATA%\WeChatPhoto\dbcache\` so later runs skip memory reads |

`md5(username)` equals both the `msg/attach/` subfolder name and the `Msg_<hash>` table name —
that's the link between sessions and media files.

### 3. Images (V2 format)

```
dat = [AES-128-ECB encrypted header] + [unencrypted middle] + [single-byte XOR tail]
```

- Key: `aes_key = MD5(str(code) + wxid)[:16]`; `code` is in filenames under `%APPDATA%\Tencent\xwechat\net*\kvcomm\`
- Header starts with `\x07\x08V2\x08\x07` followed by a `<6sLLx>` struct containing plaintext length
- Tail XOR key = `code & 0xFF`

### 4. `wxgf` — WeChat's HEVC stills

Early versions wrongly concluded `wxgf` was a proprietary animation format requiring
`VoipEngine.dll` and thus undecodable. **That was wrong.**

```
wxgf = 32~600 bytes custom header + standard HEVC elementary stream
```

- Header length is **not fixed** (observed 32 / 38 / 40 / 42 / 458 / 601 / 613 bytes) — fixed offsets don't work
- Reliable split point: find the **VPS start code** `00 00 00 01 40 01`; everything after is valid HEVC
- Alpha images contain **two** HEVC streams: a grayscale mask (`pix_fmt=gray`) then the colour main image — take the last segment ≥2KB
- Always **single frame**: 64/64 samples had `nb_read_frames=1`. No animation. First frame is the original
- Decoded **in-process via PyAV** (`av.open(io.BytesIO(payload), format="hevc")`), 0.02–0.1s each

#### Why not an ffmpeg subprocess (war story)

Originally used `subprocess` + ffmpeg: 73/73 fine in dev, but the packaged exe **failed 34/55 with
`rc=5` and empty stderr**. What was ruled out:

| Hypothesis | Result |
|---|---|
| ffmpeg not found | No — `/api/env` showed the correct path |
| stdin pipe broken in windowed mode | Switched to a temp file — still `rc=5` |
| `CREATE_NO_WINDOW` conflict | Minimal repro: all four methods returned `rc=0` |
| `_MEIPASS` polluting PATH, wrong DLL | Stripped PATH to System32 only — still `rc=5` |
| **AV interception** (360 Total Security) | **Yes.** `rc=5` = ERROR_ACCESS_DENIED |

AV vendors flag "PyInstaller binary repeatedly spawning external executables". The minimal repro
only spawned 4 times and passed; the real app spawned once per image and got blocked.

Switching to in-process PyAV sidestepped it entirely: no child process, nothing to block, and 4–20×
faster (0.43s → 0.05s). Cost: exe grew from 32MB to 61MB.

</details>

## Known limitations

| Item | Detail |
|---|---|
| Logged-out accounts | The DB key only exists in memory **while that account is logged in**. Logged-out accounts show "not logged in"; images still decode but you must identify them manually |
| Video attribution is inferred | WeChat stores all videos under `msg/video/<YYYY-MM>/`, **not per session**. Matching uses file size + nearest timestamp. A video forwarded to several groups appears in all of them (intended); rare exact-size collisions may mismatch |
| Undownloaded originals can't be recovered | WeChat only caches the quality tier that was **displayed**. Full-res images never opened don't exist locally |
| Left groups / deleted friends | Not in the contact DB; falls back to `xxxxx@chatroom` |
| WeChat 4.x only | 3.x uses a completely different format |
| Windows only | macOS support requires rewriting path discovery and process-memory reading — **PRs very welcome** |

## FAQ

**Q: Does this upload my photos?**
A: No. There is no outbound `requests` / `urllib` call anywhere. The server binds to `127.0.0.1`. Grep to verify.

**Q: My antivirus flags it.**
A: Whitelist it, or build from source. Reading another process's memory is genuinely the same behavior as malware — false positives are expected.

**Q: Why admin rights?**
A: To read another process's memory. Only needed for that one step; afterwards the cache is reused.

**Q: Some exported images won't open.**
A: Rare decode failures leave the raw file under `photos/_未解码wxam/`. Open an issue with it — **redact personal data first**.

**Q: I moved to a new PC / reinstalled WeChat.**
A: Works — copy the `xwechat_files` folder over. You'll need to log in once to re-extract the key.

**Q: Can it recover deleted chats?**
A: No. It only processes files **already present in the local cache**.

## Let's make it better together

This started as "I had a problem". Plenty of rough edges remain. **If you find it useful, contributions are very welcome.**

Where help is most needed:

| Area | What's involved | Difficulty |
|---|---|---|
| **macOS support** | Rewrite path discovery + process memory reading (`vm_read` instead of `ReadProcessMemory`) | Medium-hard |
| **Better video attribution** | Current "size + nearest timestamp" is a heuristic; real message references would make it exact | Medium |
| **Newer WeChat versions** | Tencent changes storage layout between major versions; needs compatibility work | Medium |
| **UI i18n** | Chinese-first today; an English UI would help | Easy |
| **Docs / write-ups** | "How I archived three years of group photos" posts are worth more than you'd think | Easy |
| **Bug reports** | Your WeChat version, errors, screenshots — all valuable | Easy |

How to join:

- Have an idea → open an [Issue](../../issues) with *Feature request*
- Found a bug → open an Issue with *Bug report*, include the output of `/api/env` and `/api/diag_images` — **do not attach `.dat` files**
- Want to write code → read [CONTRIBUTING.md](CONTRIBUTING.md); the three red lines are at the top

A **Star** is also appreciated — it's the simplest way to help others find this.

## Disclaimer

This tool does **one thing**: it reads media files that **your own** WeChat client has **already
cached** on **your own** computer, and reorganizes them into readable folders.

- Reads local files only. Fully offline. **No upload or telemetry code exists in this repo.**
- Does not and will never provide "read someone else's chat history" or remote access
- Does not bypass login, does not touch server-side data, cannot recover media you never downloaded
- Extracting the database key requires reading another process's memory, which is reverse
  engineering and may violate the WeChat Terms of Service. **Use at your own risk.**
- Do not use this for invading privacy, corporate espionage, or any illegal purpose

If your use case isn't "organize my own photos on my own machine", this project isn't for you.

## License

[MIT](LICENSE) — do whatever you want, no warranty.

---

<p align="center">
  <sub>For organizing your own data on your own machine · Not for invading anyone's privacy</sub>
</p>
