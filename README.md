# EmuInstaller

**EmuInstaller** is a universal pure-Python **Enigma2** plugin for installing and updating SoftCam binaries (`oscam-icam` / `ncam-icam`), configs, `SoftCam.Key`, and OSCam WebIF CSS styles — complete with a cross-image **Emu Manager**, **auto Emu restart**, **free CCcam reader fetcher**, **BISS Key Adder** with Aglare-style 3D Lite Hex Keyboard and Hotkey support, **5 colored skin themes**, and **14 languages**.

[![Latest Release](https://img.shields.io/github/v/release/popking159/EmuInstaller?label=Latest%20Release)](https://github.com/popking159/EmuInstaller/releases/latest)
[![Release Workflow](https://github.com/popking159/EmuInstaller/actions/workflows/release.yml/badge.svg)](https://github.com/popking159/EmuInstaller/actions/workflows/release.yml)

---

## Features

- **Universal Pure-Python Package (`Architecture: all`)**: Zero `.so` binaries or cross-compilers needed — one IPK works on every Enigma2 receiver.
- **Python 3.15 Ready**: Validated via GitHub Actions across Python **3.12, 3.13, 3.14, and 3.15** (and compatible with Python 3.8+).
- **Built-in Emu Manager**: Self-managed start, stop, and restart across all Enigma2 images (default paths: `/etc/enigma2/EmuInstaller/bin/` and `/etc/enigma2/EmuInstaller/config/`).
- **One-Click Component Updates**: Update `oscam-icam`/`ncam-icam` binaries, emulator config packs, `SoftCam.Key`, and OSCam WebIF CSS styles — with automatic Emu restart after any update.
- **BISS Key Adder**: Automatic BISS (`CAID 2600`) channel detection, OSCam-emu CRC32 hash generation, Aglare-style 3D dual-pane Lite Hex Keyboard (`1`–`8`, `A`–`F`, cursor controls, clear), persistent 10-key history restore, and **Hotkey / ButtonSetup** integration.
- **Free CCcam Reader Fetcher & Manual Reader Entry**: Supports manual reader entry and fetching free lines from multiple providers via the `MENU` button.
- **5 Colored Skin Themes**: Cyan, Gold, Emerald, Purple, and Crimson — with generated selection pixmaps and cross-image scrollbar compatibility.
- **14 Languages**: Built-in gettext localization (`ar`, `cs`, `de`, `el`, `es`, `fr`, `it`, `nl`, `pl`, `pt`, `ro`, `ru`, `tr`, `uk`).
- **Automatic Online Updater**: Checks `update.json` and installs updates directly from the **latest GitHub Release**.

---

## Compatibility

| Requirement | Supported |
| :--- | :--- |
| **Package Architecture** | `all` (Universal pure Python) |
| **Receiver Architectures** | `aarch64`, `armv7ahf-neon`, `cortexa15hf-neon-vfpv4`, `mips32el`, etc. |
| **Python Versions** | Python **3.8 – 3.15+** (CI-validated on **3.12, 3.13, 3.14, 3.15**) |
| **Supported Images** | OpenATV, OpenPLi, OpenBH, OpenViX, OpenSPA, Egami, PurE2, OpenDroid, DreamOS |
| **Package Managers** | `opkg` & `apt`/`dpkg` |

---

## Installation

### One-Liner Installer (Recommended — Always Fetches Latest Release)

Run via Telnet or SSH on your Enigma2 receiver:

```sh
wget -qO - https://raw.githubusercontent.com/popking159/EmuInstaller/main/myinstaller.sh | /bin/sh
```

`myinstaller.sh` automatically resolves the latest release from GitHub Releases, verifies the IPK archive integrity before touching the existing install, cleanly removes any legacy compiled `.so` installation (while preserving `/etc/enigma2/EmuInstaller`), and installs the new universal package.

### Direct Download (Latest Release)

- **Permanent Latest Release IPK:**
  [`enigma2-plugin-extensions-emuinstaller_all.ipk`](https://github.com/popking159/EmuInstaller/releases/latest/download/enigma2-plugin-extensions-emuinstaller_all.ipk)
- **All Releases & Changelogs:**
  [GitHub Releases](https://github.com/popking159/EmuInstaller/releases)

### Manual Installation

```sh
wget -O /tmp/enigma2-plugin-extensions-emuinstaller_all.ipk \
  https://github.com/popking159/EmuInstaller/releases/latest/download/enigma2-plugin-extensions-emuinstaller_all.ipk
opkg install --force-reinstall --force-overwrite /tmp/enigma2-plugin-extensions-emuinstaller_all.ipk
rm -f /tmp/enigma2-plugin-extensions-emuinstaller_all.ipk
```

Restart Enigma2 (GUI) after installing.

---

## Repository Structure

```text
.
├── .github/workflows/release.yml   # CI/CD: validate (Py 3.12-3.15), build IPK, publish Release
├── scripts/build_ipk.sh            # Universal Architecture:all IPK builder (no toolchains)
├── usr/lib/enigma2/python/Plugins/Extensions/EmuInstaller/
│   ├── *.py                        # Pure-Python plugin source modules
│   ├── logo.png                    # Plugin icon
│   ├── images/                     # Active/inactive cam icons & 5 theme selection pixmaps
│   └── locale/                     # EmuInstaller.pot & 14 compiled .po/.mo translations
├── binary/                         # Downloadable oscam-icam / ncam-icam binaries
├── webif_styles/                   # Downloadable OSCam WebIF CSS styles
├── myinstaller.sh                  # Receiver installer (pulls from latest GitHub Release)
├── update.json                     # Online update manifest checked by updater.py
└── README.md
```

---

## Automated Releases (CI/CD Workflow)

Every push to `main` touching the plugin source, `scripts/build_ipk.sh`, `update.json`, `myinstaller.sh`, or `.github/workflows/release.yml` (as well as any `v*` tag or manual `workflow_dispatch`) triggers the **Validate, Build IPK & Publish GitHub Release** workflow:

1. Compiles every `.py` module across Python **3.12, 3.13, 3.14, and 3.15** with `SyntaxWarning` treated as an error.
2. Runs AST checks for removed/deprecated Python 3.15 stdlib APIs and verifies `updater.PLUGIN_VERSION == update.json["version"]`.
3. Validates POSIX shell syntax for `myinstaller.sh` and `scripts/build_ipk.sh`.
4. Builds both the versioned IPK (`enigma2-plugin-extensions-emuinstaller_<VERSION>_all.ipk`) and the stable alias (`enigma2-plugin-extensions-emuinstaller_all.ipk`) plus `SHA256SUMS.txt`.
5. Verifies packaged contents (6 `.py` modules, `logo.png`, 5 theme directories, 14 `.mo` catalogs, zero compiled/cache files) and publishes/updates the GitHub Release `v<VERSION>` with full release notes, compatibility table, checksums, and install commands.

To build locally on Linux/WSL:

```bash
bash scripts/build_ipk.sh
```

---

## License

GPL-2.0 — Maintained by **MNASR** ([popking159](https://github.com/popking159/EmuInstaller)).
