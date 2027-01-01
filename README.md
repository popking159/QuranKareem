# QuranKareem

A universal pure-Python Enigma2 plugin by **MNASR** for browsing, streaming, downloading, and bookmarking Holy Quran recitations powered by the **MP3Quran API v3** — compatible with **Python 3.8 – 3.15+** across all Enigma2 receiver architectures (no `.so` binaries or cross-compilation toolchains required).

---

## Features

- **Browse by Arabic Letter**: Quickly find reciters, moshafs (narration styles), and all 114 surahs.
- **Built-in Audio Player**: Full playback controls (Play/Pause, Next/Previous, Repeat modes: Off / Track / All), live progress bar, bitrate probe, and local caching.
- **Favorites System**: Bookmark favorite reciters, moshafs, and surahs.
- **Batch Surah Downloader**: Multi-select surahs and download them directly to external storage (`/media/hdd`, `/media/usb`, `/media/mmc`, or custom folder).
- **Enigma2 Bouquet Integration**: Add any surah stream directly to a reciter TV bouquet.
- **Auto FHD & WQHD Scaling**: Automatically adapts UI layout and assets for **1920x1080** and **2560x1440** screens.
- **Reliable Bundled Font Registration**: Safely registers `almarai.ttf` (and any additional `.ttf`/`.otf` font placed in `font/`) using both 4-arg and 5-arg `addFont()` signatures with `getFontFaces()` fallback to `"Regular"` so Arabic text never disappears.
- **Automatic Online Update Check**: Checks `update.json` and installs updates cleanly via `/bin/sh` from the latest GitHub Release.

---

## Compatibility

| Requirement | Supported |
| :--- | :--- |
| **Package Architecture** | `all` (Universal pure Python) |
| **Receiver Architectures** | `aarch64`, `armv7ahf-neon`, `cortexa15hf-neon-vfpv4`, `mips32el`, and more |
| **Python Versions** | Python **3.8 – 3.15+** (CI-validated on **3.12, 3.13, 3.14, 3.15**) |
| **Supported Images** | OpenATV, OpenPLi, OpenBH, OpenViX, OpenSPA, Egami, PurE2, OpenDroid, DreamOS |
| **Package Managers** | `opkg` & `apt`/`dpkg` |

---

## Installation

### One-Liner Installer (Recommended — Always Fetches Latest Release)

Run via Telnet or SSH on your Enigma2 receiver:

```sh
wget -qO - https://raw.githubusercontent.com/popking159/QuranKareem/main/myinstaller.sh | /bin/sh
```

`myinstaller.sh` resolves the latest release from GitHub Releases, validates the downloaded IPK archive (`!<arch>`) before removing any previous version, cleans up legacy compiled `.so` files from older installs, and installs the universal package.

### Direct Download (Latest Release)

- **Permanent Latest Release IPK:**
  [`enigma2-plugin-extensions-qurankareem_all.ipk`](https://github.com/popking159/QuranKareem/releases/latest/download/enigma2-plugin-extensions-qurankareem_all.ipk)
- **All Releases & Changelogs:**
  [GitHub Releases](https://github.com/popking159/QuranKareem/releases)

### Manual Installation

```sh
wget -O /tmp/enigma2-plugin-extensions-qurankareem_all.ipk \
  https://github.com/popking159/QuranKareem/releases/latest/download/enigma2-plugin-extensions-qurankareem_all.ipk
opkg install --force-reinstall --force-overwrite /tmp/enigma2-plugin-extensions-qurankareem_all.ipk
rm -f /tmp/enigma2-plugin-extensions-qurankareem_all.ipk
```

*(On DreamOS / apt images: `dpkg -i /tmp/enigma2-plugin-extensions-qurankareem_all.ipk && apt-get install -f -y`)*

Restart Enigma2 (GUI) after installation.

---

## Repository Structure

```text
.
├── .github/workflows/release.yml   # CI/CD: validate (Py 3.12-3.15), build IPK, publish Release
├── scripts/build_ipk.sh            # Universal Architecture:all IPK builder (no toolchains)
├── usr/lib/enigma2/python/Plugins/Extensions/QuranKareem/
│   ├── *.py                        # Pure-Python plugin source modules
│   ├── user_agents.json            # HTTP User-Agent pool
│   ├── font/                       # Bundled Arabic TTF font (almarai.ttf)
│   └── img/                        # FHD & WQHD PNG UI assets
├── myinstaller.sh                  # Receiver installer (pulls from latest GitHub Release)
├── update.json                     # Online release manifest
└── README.md
```

---

## Automated Releases (CI/CD Workflow)

Every push to `main` touching plugin sources, `scripts/build_ipk.sh`, `update.json`, `myinstaller.sh`, or `.github/workflows/release.yml` (as well as any `v*` tag or manual `workflow_dispatch`) triggers **Validate, Build IPK & Publish GitHub Release**:

1. Compiles every `.py` module under `usr/lib/enigma2/python/Plugins/Extensions/QuranKareem` across Python **3.12, 3.13, 3.14, and 3.15** with `SyntaxWarning` treated as an error.
2. Runs AST checks for removed/deprecated Python 3.15 APIs (`removed_stdlib`, `codecs.open()`, `datetime.utcnow()`, `datetime.utcfromtimestamp()`, `getdefaultlocale`, `wrap_socket`, `getargspec`, `isAlive`, control flow inside `finally` / PEP 765) and verifies `plugin.py` `PLUGIN_VERSION` matches `update.json["version"]`.
3. Validates POSIX shell syntax for `myinstaller.sh` and `scripts/build_ipk.sh`.
4. Builds the versioned IPK (`enigma2-plugin-extensions-qurankareem_<VERSION>_all.ipk`), the stable alias (`enigma2-plugin-extensions-qurankareem_all.ipk`), and `SHA256SUMS.txt`.
5. Verifies package integrity (required plugin modules, `user_agents.json`, `font/almarai.ttf`, PNG assets, and zero `.so`/`.pyc`/`.pyo`/`.c`/`__pycache__`) and creates/updates GitHub Release `v<VERSION>` with full notes, compatibility table, checksums, and latest-release download links.

To build locally on Linux/WSL:

```bash
bash scripts/build_ipk.sh
```

---

## License

GPL-2.0 — Maintained by **MNASR** ([popking159](https://github.com/popking159/QuranKareem)).
