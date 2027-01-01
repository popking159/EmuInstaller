# -*- coding: utf-8 -*-
from __future__ import print_function

import os
import re
import json
import shutil
import tarfile
import tempfile
import socket
import threading

try:
    import ssl
except Exception:
    ssl = None

try:
    from urllib.request import urlopen, Request
    from urllib.parse import urlencode
except Exception:
    from urllib2 import urlopen, Request  # type: ignore
    from urllib import urlencode  # type: ignore

from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.Sources.List import List
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.config import ConfigText, getConfigListEntry
from Components.ConfigList import ConfigListScreen
from enigma import getDesktop  # type: ignore

try:
    from enigma import loadPNG  # type: ignore
except Exception:
    loadPNG = None

try:
    from enigma import eTimer  # type: ignore
except Exception:
    eTimer = None

try:
    from . import _
except Exception:
    try:
        from __init__ import _  # type: ignore
    except Exception:
        def _(s):
            return s

try:
    from .updater import (
        PLUGIN_NAME,
        PLUGIN_VERSION,
        OnlineUpdateMixin,
    )
except Exception:
    from updater import (  # type: ignore
        PLUGIN_NAME,
        PLUGIN_VERSION,
        OnlineUpdateMixin,
    )

try:
    from .theme import (
        apply_theme_to_skin,
        get_theme_display_name,
        get_theme_palette,
    )
except Exception:
    from theme import (  # type: ignore
        apply_theme_to_skin,
        get_theme_display_name,
        get_theme_palette,
    )

try:
    from .emu_manager import (
        is_emu_manager_enabled,
        is_restart_ext_enabled,
        is_auto_restart_enabled,
        get_skin_theme,
        get_cam_dir,
        get_cam_config_dir,
        get_active_cam,
        ensure_manager_dirs,
        autostart_emu,
        restart_active_emu,
        auto_restart_emu,
        retune_current_service,
        EmuManagerScreen,
        EmuManagerSetupScreen,
    )
except Exception:
    from emu_manager import (  # type: ignore
        is_emu_manager_enabled,
        is_restart_ext_enabled,
        is_auto_restart_enabled,
        get_skin_theme,
        get_cam_dir,
        get_cam_config_dir,
        get_active_cam,
        ensure_manager_dirs,
        autostart_emu,
        restart_active_emu,
        auto_restart_emu,
        retune_current_service,
        EmuManagerScreen,
        EmuManagerSetupScreen,
    )

try:
    from .biss_manager import (
        BissKeyBoardScreen,
        find_existing_biss_key,
        format_biss_key_grouped,
        get_current_channel_biss_info,
        save_biss_history_entry,
        write_biss_key_to_softcam,
    )
except Exception:
    from biss_manager import (  # type: ignore
        BissKeyBoardScreen,
        find_existing_biss_key,
        format_biss_key_grouped,
        get_current_channel_biss_info,
        save_biss_history_entry,
        write_biss_key_to_softcam,
    )

def get_plugin_info():
    return _(
        "%s v%s\n"
        "Created by MNASR\n"
        "Supported images: egami, atv, pli, opd, obh, spa, pure2, vix\n"
        "OK button: Emu Manager (Start/Stop/Restart/Setup)\n"
        "Yellow button: Update binary / config / SoftCam.Key / CSS / plugin\n"
        "Blue button: Plugin Settings (Skin, Auto-restart, Emu Mgr)\n"
        "Menu button: Add reader (manual) or fetch free CCcam:\n"
        "  - CCCamIPTV.tv       (returns OSCam reader)\n"
        "  - cccam.net          (returns C-line, converted)\n"
        "  - cccampri.me        (returns C-line, converted)\n"
        "  - cccamsate.com      (returns C-line, converted)\n"
        "  - cccam-premium.pro  (returns C-line, converted)\n"
        "  - testcline.com      (captcha – manual entry)"
    ) % (PLUGIN_NAME, PLUGIN_VERSION)


PLUGIN_INFO = get_plugin_info()

BIN_PATHS = {
    "egami": "/usr/bin", "atv": "/usr/bin", "opd": "/usr/bin",
    "pli": "/usr/bin", "obh": "/usr/bin", "spa": "/usr/bin",
    "pure2": "/usr/bin/cam", "vix": "/usr/softcams",
}
SCRIPT_PATHS = {
    "egami": "/usr/emu_scripts", "atv": "/etc/init.d", "opd": "/etc/init.d",
    "pli": "/etc/init.d", "obh": "/usr/camscript", "pure2": "/usr/script/cam",
    "vix": "/etc/init.d", "spa": "/usr/script",
}
CONFIG_PATH = "/etc/tuxbox/config"

BASE_URL = "https://raw.githubusercontent.com/popking159/softcam/refs/heads/master"
SCRIPT_URL_TEMPLATE = BASE_URL + "/script/{image}/emuscript.tar.gz"
BIN_URL = BASE_URL + "/emubin.tar.gz"
CONFIG_URL = BASE_URL + "/emuconfig.tar.gz"
SOFTCAM_KEY_URL = BASE_URL + "/SoftCam.Key"

BINARY_RAW_BASE = "https://raw.githubusercontent.com/popking159/EmuInstaller/main/binary"
BINARY_NAMES = ("oscam-icam", "ncam-icam")

WEBIF_STYLES_API_URL = "https://api.github.com/repos/popking159/EmuInstaller/contents/webif_styles"
WEBIF_STYLES_PAGE_URL = "https://github.com/popking159/EmuInstaller/tree/main/webif_styles"
WEBIF_STYLES_RAW_BASE = "https://raw.githubusercontent.com/popking159/EmuInstaller/main/webif_styles"
DEFAULT_WEBIF_CSS_STYLES = (
    "MNASR_android_3d_black.css",
    "MNASR_club_borussia_dortmund_3d.css",
    "MNASR_club_chelsea_3d.css",
    "MNASR_club_liverpool_3d.css",
    "MNASR_club_man_city_3d.css",
    "MNASR_club_real_madrid_3d.css",
    "MNASR_ice_snow_3d.css",
    "MNASR_premium_cyber_aurora.css",
    "MNASR_premium_matrix_3d.css",
    "MNASR_premium_royal_sunset.css",
    "MNASR_premium_spiderman_3d.css",
)

IMAGE_VERSION_FILE = "/etc/image-version"

# ---- Free CCcam sources ----------------------------------------------
FREE_CCCAM_IPTV_URL = "https://cccamiptv.tv/cccamfree-24h/"
FREE_CCCAM_IPTV_ACTION = "cit_free_cline"
FREE_CCCAM_NET_URL = "https://cccam.net/freecccam"
FREE_CCCAM_PRI_URL = "https://cccampri.me/cccam24h.php"
FREE_CCCAMSATE_URL = "https://cccamsate.com/free"
FREE_CCCAM_PREMIUM_URL = "https://cccam-premium.pro/free-cccam/"

TESTCLINE_URL = "https://testcline.com/cccam_reseller_panel_free.php"
TESTCLINE_CAPTCHA_URL = "https://testcline.com/test/cp.php"
TESTCLINE_CAPTCHA_PATH = "/tmp/testcline_captcha.png"

FREE_CCCAM_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/157.0.0.0 Safari/537.36"
)

FREE_CCCAM_HEADERS = {
    "User-Agent": FREE_CCCAM_UA,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "Accept-Language": "en-US,en;q=0.9,ar-EG;q=0.8,ar;q=0.7",
    "Cache-Control": "max-age=0",
}


def read_file(path):
    try:
        with open(path, "r") as f:
            return f.read()
    except Exception:
        return ""


def detect_image_key():
    data = read_file(IMAGE_VERSION_FILE).lower() + " " + \
        read_file("/etc/issue").lower()
    if "egami" in data:
        return "egami"
    if "openatv" in data or "atv" in data:
        return "atv"
    if "opendroid" in data:
        return "opd"
    if "openspa" in data:
        return "spa"
    if "openpli" in data or "pli" in data:
        return "pli"
    if "openbh" in data or "obh" in data:
        return "obh"
    if "pure2" in data:
        return "pure2"
    if "openvix" in data or "vix" in data:
        return "vix"
    return None


def _make_ssl_context():
    if not ssl:
        return None
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    except Exception:
        try:
            return ssl._create_unverified_context()
        except Exception:
            return None


def download_to(url, out_path, timeout=20):
    headers = {
        "User-Agent": FREE_CCCAM_UA,
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    req = Request(url, headers=headers)
    ctx = _make_ssl_context()
    if ctx is not None:
        fh = urlopen(req, timeout=timeout, context=ctx)
    else:
        fh = urlopen(req, timeout=timeout)
    try:
        data = fh.read()
    finally:
        fh.close()
    with open(out_path, "wb") as f:
        f.write(data)


def safe_copy_file(src, dst, mode=None):
    parent = os.path.dirname(dst)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    tmp_dst = dst + ".emu_tmp"
    try:
        shutil.copy2(src, tmp_dst)
        if mode is not None:
            try:
                os.chmod(tmp_dst, mode)
            except Exception:
                pass
        try:
            os.replace(tmp_dst, dst)
        except AttributeError:
            os.rename(tmp_dst, dst)
    except Exception:
        try:
            if os.path.exists(tmp_dst):
                os.remove(tmp_dst)
        except Exception:
            pass
        raise


def extract_to_target(tar_path, target_dir, executable=False):
    if not os.path.exists(target_dir):
        os.makedirs(target_dir)

    extracted = []
    mode = 0o755 if executable else None
    tmpdir = tempfile.mkdtemp(prefix="emuextract_")
    try:
        with tarfile.open(tar_path, "r:gz") as tf:
            try:
                tf.extractall(tmpdir, filter="data")
            except TypeError:
                tf.extractall(tmpdir)

        for item in os.listdir(tmpdir):
            src = os.path.join(tmpdir, item)
            dst = os.path.join(target_dir, item)

            if os.path.isdir(src):
                for root, dirs, files in os.walk(src):
                    rel_path = os.path.relpath(root, src)
                    target_path = os.path.join(
                        dst, rel_path) if rel_path != '.' else dst
                    if not os.path.exists(target_path):
                        os.makedirs(target_path)
                    for file in files:
                        src_file = os.path.join(root, file)
                        dst_file = os.path.join(target_path, file)
                        safe_copy_file(src_file, dst_file, mode=mode)
                        extracted.append(os.path.relpath(dst_file, target_dir))
            else:
                safe_copy_file(src, dst, mode=mode)
                extracted.append(item)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return sorted(extracted)


def generate_reader_label(protocol, filepath):
    base = "Custom_CCcam_" if protocol == "cccam" else "Custom_NewCamd_"
    max_num = 0
    if os.path.exists(filepath):
        with open(filepath, "r") as f:
            for line in f:
                if line.strip().startswith("label") and base in line:
                    try:
                        num = int(line.split("=")
                                  [-1].strip().replace(base, ""))
                        max_num = max(max_num, num)
                    except Exception:
                        pass
    return base + str(max_num + 1)


def append_reader_to_file(filepath, reader_block):
    dirname = os.path.dirname(filepath)
    if not os.path.exists(dirname):
        os.makedirs(dirname)
    block = reader_block.rstrip("\n") + "\n"
    with open(filepath, "a") as f:
        if os.path.getsize(filepath) > 0:
            f.write("\n")
        f.write(block)


def install_feed_packages(session):
    if not os.path.exists('/usr/bin/opkg'):
        session.open(MessageBox, _("opkg not found. Cannot install from feed."),
                     MessageBox.TYPE_WARNING, timeout=5)
        return False
    try:
        session.open(MessageBox, _("Updating package list..."),
                     MessageBox.TYPE_INFO, timeout=2)
        ret = os.system('opkg update >/dev/null 2>&1')
        if ret != 0:
            session.open(MessageBox, _("opkg update failed. Continuing anyway..."),
                         MessageBox.TYPE_WARNING, timeout=5)
        session.open(MessageBox, _("Installing softcam-support and libdvbcsa..."),
                     MessageBox.TYPE_INFO, timeout=2)
        ret = os.system(
            'opkg install softcam-support libdvbcsa >/dev/null 2>&1')
        if ret == 0:
            session.open(MessageBox, _("softcam-support and libdvbcsa installed successfully."),
                         MessageBox.TYPE_INFO, timeout=3)
        else:
            session.open(MessageBox, _("softcam-support or libdvbcsa not found in feed.\nContinuing..."),
                         MessageBox.TYPE_WARNING, timeout=5)
    except Exception as e:
        session.open(MessageBox, _("Error installing from feed: %s") % str(e),
                     MessageBox.TYPE_WARNING, timeout=5)
    return True


def get_screen_width():
    try:
        return getDesktop(0).size().width()
    except Exception:
        return 1280


# -------------------------------------------------------------------
# Free CCcam helpers
# -------------------------------------------------------------------
def detect_oscam_config_dir():
    candidates = [
        "/var/volatile/tmp/.oscam/oscam.version",
        "/tmp/.oscam/oscam.version",
        "/var/tuxbox/config/.oscam/oscam.version",
    ]
    content = ""
    for path in candidates:
        content = read_file(path)
        if content:
            break
    for line in content.splitlines():
        if "ConfigDir" in line and ":" in line:
            path = line.split(":", 1)[1].strip()
            if path and os.path.isdir(path):
                return path.rstrip("/")
    return None


def detect_ncam_config_dir():
    candidates = [
        "/var/volatile/tmp/.ncam/ncam.version",
        "/tmp/.ncam/ncam.version",
        "/var/tuxbox/config/.ncam/ncam.version",
    ]
    content = ""
    for path in candidates:
        content = read_file(path)
        if content:
            break
    for line in content.splitlines():
        if "ConfigDir" in line and ":" in line:
            path = line.split(":", 1)[1].strip()
            if path and os.path.isdir(path):
                return path.rstrip("/")
    return None


def _discover_config_dirs(
    marker_files=(),
    include_usr_keys=False,
    include_ncam=True,
    cam_subdirs=("oscam-icam", "ncam-icam"),
    fallback_subdir=None,
):
    dirs = []
    seen = set()

    def _add_dir(path):
        if not path:
            return
        norm = os.path.normpath(path)
        if norm not in seen:
            seen.add(norm)
            dirs.append(norm)

    _add_dir(detect_oscam_config_dir())
    if include_ncam:
        _add_dir(detect_ncam_config_dir())

    bases = []
    if is_emu_manager_enabled():
        bases.append(get_cam_config_dir())
    if os.path.normpath(CONFIG_PATH) not in [os.path.normpath(b) for b in bases]:
        bases.append(CONFIG_PATH)

    for base in bases:
        for sub in cam_subdirs:
            candidate = os.path.join(base, sub)
            if os.path.isdir(candidate):
                _add_dir(candidate)

        if os.path.isdir(base):
            try:
                for entry in sorted(os.listdir(base)):
                    sub_path = os.path.join(base, entry)
                    if os.path.isdir(sub_path) and any(
                        os.path.isfile(os.path.join(sub_path, m)) for m in marker_files
                    ):
                        _add_dir(sub_path)
            except Exception:
                pass

        if any(os.path.isfile(os.path.join(base, m)) for m in marker_files):
            _add_dir(base)

    if not dirs:
        default_base = bases[0] if bases else CONFIG_PATH
        _add_dir(os.path.join(default_base, fallback_subdir) if fallback_subdir else default_base)

    if include_usr_keys and os.path.isdir("/usr/keys"):
        _add_dir("/usr/keys")

    return dirs


def get_softcam_key_targets():
    return [
        os.path.join(d, "SoftCam.Key")
        for d in _discover_config_dirs(("SoftCam.Key",), include_usr_keys=True)
    ]


def _make_temp_file(prefix, suffix):
    fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
    os.close(fd)
    return path


def update_binary_files(target_dir):
    tmp_file = _make_temp_file("emubin_", ".tar.gz")
    try:
        download_to(BIN_URL, tmp_file)
        files = extract_to_target(tmp_file, target_dir, executable=True)
        return {"target": target_dir, "files": files}
    finally:
        try:
            os.remove(tmp_file)
        except Exception:
            pass


def update_binary_from_repo(binary_names, target_dir):
    if not binary_names:
        raise Exception(_("No binary selected."))
    if not os.path.exists(target_dir):
        os.makedirs(target_dir)

    updated_files = []
    sizes = {}
    for name in binary_names:
        url = BINARY_RAW_BASE + "/" + name
        tmp_file = _make_temp_file(name + "_", ".bin")
        try:
            download_to(url, tmp_file)
            file_size = os.path.getsize(tmp_file)
            if file_size <= 0:
                raise Exception(_("Downloaded %s is empty.") % name)
            with open(tmp_file, "rb") as f:
                magic = f.read(4)
            if magic != b"\x7fELF":
                raise Exception(_("Downloaded %s is not a valid ELF binary.") % name)

            dst = os.path.join(target_dir, name)
            safe_copy_file(tmp_file, dst, mode=0o755)
            updated_files.append(name)
            sizes[name] = file_size
        finally:
            try:
                os.remove(tmp_file)
            except Exception:
                pass

    return {"target": target_dir, "files": updated_files, "sizes": sizes}


def update_config_files(target_dir=None):
    target = target_dir or CONFIG_PATH
    tmp_file = _make_temp_file("emuconfig_", ".tar.gz")
    try:
        download_to(CONFIG_URL, tmp_file)
        files = extract_to_target(tmp_file, target, executable=False)
        return {"target": target, "files": files}
    finally:
        try:
            os.remove(tmp_file)
        except Exception:
            pass


def install_managed_emus(bin_dir, cfg_dir):
    bin_res = update_binary_files(bin_dir)
    cfg_res = update_config_files(cfg_dir)
    return {
        "bin_dir": bin_dir,
        "cfg_dir": cfg_dir,
        "bin_files": bin_res.get("files") or [],
        "cfg_files": cfg_res.get("files") or [],
    }


def update_softcam_key(target_paths=None):
    tmp_file = _make_temp_file("softcam_", ".Key")
    try:
        download_to(SOFTCAM_KEY_URL, tmp_file)
        file_size = os.path.getsize(tmp_file)
        if file_size <= 0:
            raise Exception(_("Downloaded SoftCam.Key is empty."))
        with open(tmp_file, "rb") as f:
            head = f.read(512).decode("latin-1", "ignore").lower()
        if "<html" in head or "<!doctype" in head or "404: not found" in head:
            raise Exception(_("Invalid SoftCam.Key response from server."))

        targets = list(target_paths) if target_paths is not None else get_softcam_key_targets()
        for dst in targets:
            safe_copy_file(tmp_file, dst, mode=0o644)
        return {"targets": targets, "size": file_size}
    finally:
        try:
            os.remove(tmp_file)
        except Exception:
            pass


def format_css_style_label(filename):
    base = re.sub(r"\.css$", "", str(filename or ""), flags=re.IGNORECASE)
    tokens = [t for t in base.split("_") if t]
    formatted = []
    for tok in tokens:
        low = tok.lower()
        if low == "mnasr":
            formatted.append("MNASR")
        elif low == "3d":
            formatted.append("3D")
        else:
            formatted.append(tok.capitalize())
    return " ".join(formatted) if formatted else str(filename)


def _read_url_text(url, timeout=15):
    headers = {
        "User-Agent": FREE_CCCAM_UA,
        "Accept": "application/json,text/html,*/*;q=0.8",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    req = Request(url, headers=headers)
    ctx = _make_ssl_context()
    if ctx is not None:
        fh = urlopen(req, timeout=timeout, context=ctx)
    else:
        fh = urlopen(req, timeout=timeout)
    try:
        raw = fh.read()
    finally:
        fh.close()
    if hasattr(raw, "decode"):
        return raw.decode("utf-8", "replace")
    return raw


def fetch_webif_css_styles(timeout=15):
    styles = []
    seen = set()

    def _add_style(name, url=None):
        if not name or not name.lower().endswith(".css"):
            return
        if name in seen:
            return
        seen.add(name)
        styles.append({
            "name": name,
            "label": format_css_style_label(name),
            "url": url or (WEBIF_STYLES_RAW_BASE + "/" + name),
        })

    try:
        items = json.loads(_read_url_text(WEBIF_STYLES_API_URL, timeout=timeout))
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, dict) and entry.get("type") == "file":
                    _add_style(entry.get("name", ""), entry.get("download_url"))
    except Exception:
        pass

    if not styles:
        try:
            html = _read_url_text(WEBIF_STYLES_PAGE_URL, timeout=timeout)
            for match in re.findall(r"webif_styles/([A-Za-z0-9._-]+\.css)", html):
                _add_style(match)
        except Exception:
            pass

    if not styles:
        for name in DEFAULT_WEBIF_CSS_STYLES:
            _add_style(name)

    styles.sort(key=lambda item: item["name"].lower())
    return styles


def get_css_target_dirs():
    return _discover_config_dirs(
        ("oscam.conf",),
        include_usr_keys=False,
        include_ncam=False,
        cam_subdirs=("oscam-icam",),
        fallback_subdir="oscam-icam",
    )


def apply_httpcss_to_conf(conf_path, css_path):
    if not os.path.isfile(conf_path):
        return False
    with open(conf_path, "r") as f:
        lines = f.read().splitlines()

    webif_idx = None
    for idx, line in enumerate(lines):
        if re.match(r"^\s*\[webif\]\s*$", line, re.IGNORECASE):
            webif_idx = idx
            break
    if webif_idx is None:
        return False

    new_line = "httpcss                       = %s" % css_path
    replaced = False
    for idx in range(webif_idx + 1, len(lines)):
        stripped = lines[idx].strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            break
        if re.match(r"^\s*httpcss\s*=", lines[idx], re.IGNORECASE):
            lines[idx] = new_line
            replaced = True
            break

    if not replaced:
        lines.insert(webif_idx + 1, new_line)

    tmp_dst = conf_path + ".emu_tmp"
    try:
        with open(tmp_dst, "w") as f:
            f.write("\n".join(lines) + "\n")
        try:
            os.replace(tmp_dst, conf_path)
        except AttributeError:
            os.rename(tmp_dst, conf_path)
    except Exception:
        try:
            if os.path.exists(tmp_dst):
                os.remove(tmp_dst)
        except Exception:
            pass
        raise
    return True


def download_webif_css_style(filename, url, target_dirs=None):
    tmp_file = _make_temp_file("webif_", ".css")
    try:
        download_to(url, tmp_file)
        file_size = os.path.getsize(tmp_file)
        if file_size <= 0:
            raise Exception(_("Downloaded CSS file is empty."))
        with open(tmp_file, "rb") as f:
            head = f.read(512).decode("latin-1", "ignore").lower()
        if "<html" in head or "<!doctype" in head or "404: not found" in head:
            raise Exception(_("Invalid CSS response from server."))

        dirs = list(target_dirs) if target_dirs is not None else get_css_target_dirs()
        saved = []
        updated_confs = []
        for d in dirs:
            dst = os.path.join(d, filename)
            safe_copy_file(tmp_file, dst, mode=0o644)
            saved.append(dst)
            conf_path = os.path.join(d, "oscam.conf")
            if apply_httpcss_to_conf(conf_path, dst):
                updated_confs.append(conf_path)

        return {
            "name": filename,
            "label": format_css_style_label(filename),
            "saved": saved,
            "updated_confs": updated_confs,
            "size": file_size,
        }
    finally:
        try:
            os.remove(tmp_file)
        except Exception:
            pass


def _next_freecccam_label(filepath, provider_tag=""):
    base = "FreeCCcam"
    if provider_tag:
        base = "FreeCCcam_%s" % provider_tag
    used = set()
    if os.path.exists(filepath):
        try:
            with open(filepath, "r") as f:
                for line in f:
                    s = line.strip()
                    if re.match(r'^label\s*=', s, re.IGNORECASE):
                        used.add(s.split("=", 1)[1].strip())
        except Exception:
            pass
    if base not in used:
        return base
    n = 1
    while "%s_%d" % (base, n) in used:
        n += 1
    return "%s_%d" % (base, n)


def _rename_reader_label(reader_block, new_label):
    out = []
    done = False
    for line in reader_block.splitlines():
        if not done and re.match(r'\s*label\s*=', line, re.IGNORECASE):
            m = re.match(r'(\s*label\s*=\s*)', line, re.IGNORECASE)
            out.append(m.group(1) + new_label)
            done = True
        else:
            out.append(line)
    return "\n".join(out)


_CLINE_RE = re.compile(
    r'C:\s*([\w.\-]+)\s+(\d+)\s+([\w.\-]+)\s+([^\s<>"\']+)'
)


def cline_to_oscam_block(cline, label):
    m = _CLINE_RE.search(cline)
    if not m:
        raise Exception("Invalid C-line: %r" % cline)
    host = m.group(1)
    port = m.group(2)
    user = m.group(3).strip()
    pwd = m.group(4).strip()
    return """[reader]
label                         = {label}
protocol                      = cccam
device                        = {host},{port}
user                          = {user}
password                      = {pwd}
inactivitytimeout             = -1
group                         = 1
emmcache                      = 1,2,2,1
disablecrccws                 = 1
cccversion                    = 2.3.2""".format(
        label=label, host=host, port=port, user=user, pwd=pwd)


def _make_opener():
    try:
        from http.cookiejar import CookieJar
        from urllib.request import build_opener, HTTPCookieProcessor
    except ImportError:
        from cookielib import CookieJar  # type: ignore
        from urllib2 import build_opener, HTTPCookieProcessor  # type: ignore
    return build_opener(HTTPCookieProcessor(CookieJar()))


# --- Provider 1: CCCamIPTV.tv ---------------------------------------
def fetch_free_cccam_from_cccam_iptv_tv():
    opener = _make_opener()
    page_headers = dict(FREE_CCCAM_HEADERS)
    page_headers["Accept-Language"] = "en-US,en;q=0.9"

    req = Request(FREE_CCCAM_IPTV_URL, headers=page_headers)
    resp = opener.open(req, timeout=15)
    try:
        html = resp.read()
    finally:
        resp.close()
    try:
        html = html.decode("utf-8", "replace")
    except AttributeError:
        pass

    ajax_url = None
    nonce = None
    for m in re.finditer(r'<button\b([^>]*)>', html, re.IGNORECASE):
        attrs = m.group(1)
        cls = re.search(r'class=["\']([^"\']*)["\']', attrs)
        if not cls or 'gen-start' not in cls.group(1):
            continue
        a = re.search(r'data-ajax=["\']([^"\']+)["\']', attrs)
        n = re.search(r'data-nonce=["\']([^"\']+)["\']', attrs)
        if a and n:
            ajax_url = a.group(1)
            nonce = n.group(1)
            break

    if not ajax_url or not nonce:
        raise Exception("Could not extract data-ajax / data-nonce from page")

    payload = urlencode({
        "action": FREE_CCCAM_IPTV_ACTION,
        "nonce": nonce,
    })
    if not isinstance(payload, bytes):
        payload = payload.encode("utf-8")

    post_headers = {
        "User-Agent": FREE_CCCAM_UA,
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "Referer": FREE_CCCAM_IPTV_URL,
        "Origin": "https://cccamiptv.tv",
        "X-Requested-With": "XMLHttpRequest",
    }
    req = Request(ajax_url, data=payload, headers=post_headers)
    resp = opener.open(req, timeout=20)
    try:
        body = resp.read()
    finally:
        resp.close()
    try:
        body = body.decode("utf-8", "replace")
    except AttributeError:
        pass

    data = json.loads(body)
    if not data.get("success"):
        raise Exception("Server returned failure: %r" % (data,))
    return data["data"]


def _utc_timestamp_str():
    try:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).strftime("%d %B %Y %H:%M:%S UTC")
    except Exception:
        try:
            import time
            return time.strftime("%d %B %Y %H:%M:%S UTC", time.gmtime())
        except Exception:
            return "unknown"


# --- Provider 2: cccam.net ------------------------------------------
def fetch_free_cccam_from_cccam_net():
    opener = _make_opener()
    get_headers = dict(FREE_CCCAM_HEADERS)
    get_headers["Accept-Language"] = "en-US,en;q=0.9"

    req = Request(FREE_CCCAM_NET_URL, headers=get_headers)
    resp = opener.open(req, timeout=20)
    try:
        resp.read()
    finally:
        resp.close()

    post_headers = dict(get_headers)
    post_headers.update({
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": FREE_CCCAM_NET_URL,
        "Origin": "https://cccam.net",
        "Upgrade-Insecure-Requests": "1",
    })
    req = Request(FREE_CCCAM_NET_URL, data=b"get_free_cccam=1",
                  headers=post_headers)
    resp = opener.open(req, timeout=30)
    try:
        body = resp.read()
    finally:
        resp.close()
    try:
        body = body.decode("utf-8", "replace")
    except AttributeError:
        pass

    m = _CLINE_RE.search(body)
    if not m:
        raise Exception("No C-line found in response (rate-limited?)")
    cline = "C: %s %s %s %s" % (
        m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip())

    updated = _utc_timestamp_str()

    return {"cccam": cline, "updated": updated}


# --- Provider 3: cccampri.me ----------------------------------------
def fetch_free_cccam_from_cccampri():
    opener = _make_opener()
    headers = dict(FREE_CCCAM_HEADERS)
    headers["Accept-Language"] = "en-US,en;q=0.9"

    req = Request(FREE_CCCAM_PRI_URL, headers=headers)
    resp = opener.open(req, timeout=20)
    try:
        resp.read()
    finally:
        resp.close()

    post_headers = dict(headers)
    post_headers.update({
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://cccampri.me",
        "Referer": FREE_CCCAM_PRI_URL,
        "Upgrade-Insecure-Requests": "1",
    })
    payload = urlencode({"captchaToken": "valid"})
    if not isinstance(payload, bytes):
        payload = payload.encode("utf-8")
    req = Request(FREE_CCCAM_PRI_URL, data=payload, headers=post_headers)
    resp = opener.open(req, timeout=30)
    try:
        body = resp.read()
    finally:
        resp.close()
    try:
        body = body.decode("utf-8", "replace")
    except AttributeError:
        pass

    m = _CLINE_RE.search(body)
    if not m:
        raise Exception("No C-line found in cccampri.me response")
    cline = "C: %s %s %s %s" % (
        m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip())

    updated = _utc_timestamp_str()

    return {"cccam": cline, "updated": updated}


# --- Provider 4: cccamsate.com --------------------------------------
def fetch_free_cccam_from_cccamsate():
    opener = _make_opener()
    req = Request(FREE_CCCAMSATE_URL, headers=FREE_CCCAM_HEADERS)
    resp = opener.open(req, timeout=20)
    try:
        body = resp.read()
    finally:
        resp.close()
    try:
        body = body.decode("utf-8", "replace")
    except AttributeError:
        pass

    m = _CLINE_RE.search(body)
    if not m:
        raise Exception("No C-line found in cccamsate.com response")
    cline = "C: %s %s %s %s" % (
        m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip())

    updated = _utc_timestamp_str()

    return {"cccam": cline, "updated": updated}


# --- Provider 5: cccam-premium.pro ----------------------------------
def fetch_free_cccam_from_cccam_premium():
    opener = _make_opener()
    req = Request(FREE_CCCAM_PREMIUM_URL, headers=FREE_CCCAM_HEADERS)
    resp = opener.open(req, timeout=20)
    try:
        body = resp.read()
    finally:
        resp.close()
    try:
        body = body.decode("utf-8", "replace")
    except AttributeError:
        pass

    m = _CLINE_RE.search(body)
    if not m:
        raise Exception("No C-line found in cccam-premium.pro response")
    cline = "C: %s %s %s %s" % (
        m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip())

    updated = _utc_timestamp_str()

    return {"cccam": cline, "updated": updated}


# -------------------------------------------------------------------
# Themed choice screen (replaces system ChoiceBox with selectionPixmap)
# -------------------------------------------------------------------
class EmuChoiceScreen(Screen):
    skin_HD = """
    <screen name="EmuChoiceScreen" position="center,center" size="800,530" title="Select Option" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="15,10" size="770,35" font="Regular;24" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="15,50" size="770,2" backgroundColor="{divider}" />
        <widget source="list" render="Listbox" position="25,65" size="750,360" selectionPixmap="{sel_list}" transparent="1" enableWrapAround="1" scrollbarMode="showOnDemand">
            <convert type="TemplatedMultiContent">
                {"template": [
                    MultiContentEntryText(pos=(14, 0), size=(36, 40), font=1, flags=RT_HALIGN_CENTER|RT_VALIGN_CENTER, text=0, color={accent_int}, color_sel={title_int}),
                    MultiContentEntryText(pos=(54, 0), size=(676, 40), font=0, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=1, color=0x00dce6f0, color_sel=0x00ffffff)
                ],
                "fonts": [gFont("Regular", 20), gFont("Regular", 18)],
                "itemHeight": 40}
            </convert>
        </widget>
        <eLabel position="15,445" size="770,2" backgroundColor="{divider}" />
        <eLabel position="200,456" size="180,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="200,500" size="180,4" backgroundColor="#e53935" cornerRadius="2" zPosition="2" />
        <widget source="key_red" render="Label" position="200,456" size="180,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="420,456" size="180,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="420,500" size="180,4" backgroundColor="#43a047" cornerRadius="2" zPosition="2" />
        <widget source="key_green" render="Label" position="420,456" size="180,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_FHD = """
    <screen name="EmuChoiceScreen" position="center,center" size="1200,740" title="Select Option" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="20,15" size="1160,45" font="Regular;34" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="20,68" size="1160,2" backgroundColor="{divider}" />
        <widget source="list" render="Listbox" position="40,95" size="1120,500" selectionPixmap="{sel_list}" transparent="1" enableWrapAround="1" scrollbarMode="showOnDemand">
            <convert type="TemplatedMultiContent">
                {"template": [
                    MultiContentEntryText(pos=(18, 0), size=(48, 50), font=1, flags=RT_HALIGN_CENTER|RT_VALIGN_CENTER, text=0, color={accent_int}, color_sel={title_int}),
                    MultiContentEntryText(pos=(72, 0), size=(1020, 50), font=0, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=1, color=0x00dce6f0, color_sel=0x00ffffff)
                ],
                "fonts": [gFont("Regular", 28), gFont("Regular", 24)],
                "itemHeight": 50}
            </convert>
        </widget>
        <eLabel position="20,625" size="1160,2" backgroundColor="{divider}" />
        <eLabel position="300,642" size="220,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="300,698" size="220,6" backgroundColor="#e53935" cornerRadius="3" zPosition="2" />
        <widget source="key_red" render="Label" position="300,642" size="220,56" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="680,642" size="220,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="680,698" size="220,6" backgroundColor="#43a047" cornerRadius="3" zPosition="2" />
        <widget source="key_green" render="Label" position="680,642" size="220,56" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_WQHD = """
    <screen name="EmuChoiceScreen" position="center,center" size="1600,1060" title="Select Option" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="30,20" size="1540,65" font="Regular;46" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="30,100" size="1540,3" backgroundColor="{divider}" />
        <widget source="list" render="Listbox" position="50,140" size="1500,700" selectionPixmap="{sel_list}" transparent="1" enableWrapAround="1" scrollbarMode="showOnDemand">
            <convert type="TemplatedMultiContent">
                {"template": [
                    MultiContentEntryText(pos=(24, 0), size=(64, 70), font=1, flags=RT_HALIGN_CENTER|RT_VALIGN_CENTER, text=0, color={accent_int}, color_sel={title_int}),
                    MultiContentEntryText(pos=(96, 0), size=(1368, 70), font=0, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=1, color=0x00dce6f0, color_sel=0x00ffffff)
                ],
                "fonts": [gFont("Regular", 38), gFont("Regular", 32)],
                "itemHeight": 70}
            </convert>
        </widget>
        <eLabel position="30,880" size="1540,3" backgroundColor="{divider}" />
        <eLabel position="400,905" size="300,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="400,985" size="300,8" backgroundColor="#e53935" cornerRadius="4" zPosition="2" />
        <widget source="key_red" render="Label" position="400,905" size="300,80" font="Regular;34" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="900,905" size="300,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="900,985" size="300,8" backgroundColor="#43a047" cornerRadius="4" zPosition="2" />
        <widget source="key_green" render="Label" position="900,905" size="300,80" font="Regular;34" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """

    def __init__(self, session, title="", list=None):
        width = get_screen_width()
        if width >= 2560:
            res_mode = "wqhd"
            sel_list_size = (1500, 70)
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_mode = "fhd"
            sel_list_size = (1120, 50)
            raw_skin = self.skin_FHD
        else:
            res_mode = "hd"
            sel_list_size = (750, 40)
            raw_skin = self.skin_HD

        self.skin = apply_theme_to_skin(
            raw_skin, theme_key=get_skin_theme(), sel_list_size=sel_list_size, res_mode=res_mode
        )
        Screen.__init__(self, session)
        title_str = title or _("Select Option")
        self.setTitle(title_str)
        self["TitleText"] = StaticText(title_str)
        self["key_red"] = StaticText(_("Cancel"))
        self["key_green"] = StaticText(_("Select"))

        self._raw_items = list or []
        entries = [(str(idx + 1), item[0], item[1]) for idx, item in enumerate(self._raw_items)]
        self["list"] = List(entries)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "NumberActions"],
            {
                "ok": self.select_item,
                "green": self.select_item,
                "cancel": self.cancel,
                "red": self.cancel,
                "1": lambda: self.select_index(0),
                "2": lambda: self.select_index(1),
                "3": lambda: self.select_index(2),
                "4": lambda: self.select_index(3),
                "5": lambda: self.select_index(4),
                "6": lambda: self.select_index(5),
                "7": lambda: self.select_index(6),
                "8": lambda: self.select_index(7),
                "9": lambda: self.select_index(8),
            },
            -1,
        )

    def select_item(self):
        try:
            cur = self["list"].getCurrent()
        except Exception:
            cur = None
        if cur and len(cur) >= 3:
            self.close((cur[1], cur[2]))
        else:
            self.close(None)

    def select_index(self, idx):
        if 0 <= idx < len(self._raw_items):
            self.close(self._raw_items[idx])

    def cancel(self):
        self.close(None)


# -------------------------------------------------------------------
# Async fetch screen (used by the 5 automatic providers)
#
# Fix: pass result through close(dict) and receive it via
# openWithCallback.  By the time the callback fires the fetch screen
# is off the stack and EmuInstaller is the modal top → MessageBox
# can be opened safely.
# -------------------------------------------------------------------
class FreeCCamFetchScreen(Screen):
    skin_HD = """
    <screen name="FreeCCamFetchScreen" position="center,center" size="800,260" title="Free CCcam" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="title" render="Label" position="20,20" size="760,40" font="Regular;24" foregroundColor="{title_color}" halign="center" valign="center" transparent="1" />
        <widget source="status" render="Label" position="20,90" size="760,120" font="Regular;20" halign="center" valign="center" transparent="1" />
    </screen>
    """
    skin_FHD = """
    <screen name="FreeCCamFetchScreen" position="center,center" size="1200,360" title="Free CCcam" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="title" render="Label" position="30,30" size="1140,60" font="Regular;34" foregroundColor="{title_color}" halign="center" valign="center" transparent="1" />
        <widget source="status" render="Label" position="30,130" size="1140,180" font="Regular;28" halign="center" valign="center" transparent="1" />
    </screen>
    """
    skin_WQHD = """
    <screen name="FreeCCamFetchScreen" position="center,center" size="1600,480" title="Free CCcam" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="title" render="Label" position="40,40" size="1520,80" font="Regular;46" foregroundColor="{title_color}" halign="center" valign="center" transparent="1" />
        <widget source="status" render="Label" position="40,170" size="1520,240" font="Regular;36" halign="center" valign="center" transparent="1" />
    </screen>
    """

    def __init__(self, session, fetch_func, provider_name):
        width = get_screen_width()
        if width >= 2560:
            res_mode = "wqhd"
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_mode = "fhd"
            raw_skin = self.skin_FHD
        else:
            res_mode = "hd"
            raw_skin = self.skin_HD

        self.skin = apply_theme_to_skin(raw_skin, theme_key=get_skin_theme(), res_mode=res_mode)

        Screen.__init__(self, session)
        self.setTitle(_("Free CCcam — %s") % provider_name)
        self["title"] = StaticText(_("Fetching free CCcam line…"))
        self["status"] = StaticText(_("Provider: %s") % provider_name)

        self.fetch_func = fetch_func
        self.result = None
        self.error = None
        self.done = False

        self.timer = eTimer()
        try:
            self.timer.callback.append(self._poll)
        except AttributeError:
            self.timer.timeout.connect(self._poll)
        self.timer.start(300, False)

        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            self.result = self.fetch_func()
        except Exception as e:
            self.error = str(e)
        self.done = True

    def _poll(self):
        if not self.done:
            return
        self.timer.stop()
        # The screen is still the modal top here.  Use close(dict) so the
        # result is handed to EmuInstaller via openWithCallback AFTER we
        # are removed from the stack.  MessageBox then opens from the
        # (now) modal EmuInstaller instance — no RuntimeError.
        self.close({"result": self.result, "error": self.error})


# -------------------------------------------------------------------
# Async update screen (used by binary / config / SoftCam.Key updates)
# -------------------------------------------------------------------
class ComponentUpdateScreen(Screen):
    skin_HD = """
    <screen name="ComponentUpdateScreen" position="center,center" size="800,260" title="Updating" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="title" render="Label" position="20,20" size="760,40" font="Regular;24" foregroundColor="{title_color}" halign="center" valign="center" transparent="1" />
        <widget source="status" render="Label" position="20,90" size="760,120" font="Regular;20" halign="center" valign="center" transparent="1" />
    </screen>
    """
    skin_FHD = """
    <screen name="ComponentUpdateScreen" position="center,center" size="1200,360" title="Updating" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="title" render="Label" position="30,30" size="1140,60" font="Regular;34" foregroundColor="{title_color}" halign="center" valign="center" transparent="1" />
        <widget source="status" render="Label" position="30,130" size="1140,180" font="Regular;28" halign="center" valign="center" transparent="1" />
    </screen>
    """
    skin_WQHD = """
    <screen name="ComponentUpdateScreen" position="center,center" size="1600,480" title="Updating" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="title" render="Label" position="40,40" size="1520,80" font="Regular;46" foregroundColor="{title_color}" halign="center" valign="center" transparent="1" />
        <widget source="status" render="Label" position="40,170" size="1520,240" font="Regular;36" halign="center" valign="center" transparent="1" />
    </screen>
    """

    def __init__(self, session, title_text, status_text, work_func):
        width = get_screen_width()
        if width >= 2560:
            res_mode = "wqhd"
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_mode = "fhd"
            raw_skin = self.skin_FHD
        else:
            res_mode = "hd"
            raw_skin = self.skin_HD

        self.skin = apply_theme_to_skin(raw_skin, theme_key=get_skin_theme(), res_mode=res_mode)

        Screen.__init__(self, session)
        self.setTitle(title_text)
        self["title"] = StaticText(title_text)
        self["status"] = StaticText(status_text)

        self.work_func = work_func
        self.result = None
        self.error = None
        self.done = False

        self.timer = eTimer()
        try:
            self.timer.callback.append(self._poll)
        except AttributeError:
            self.timer.timeout.connect(self._poll)
        self.timer.start(300, False)

        t = threading.Thread(target=self._worker)
        t.daemon = True
        t.start()

    def _worker(self):
        try:
            self.result = self.work_func()
        except Exception as e:
            self.error = str(e)
        self.done = True

    def _poll(self):
        if not self.done:
            return
        self.timer.stop()
        self.close({"result": self.result, "error": self.error})


# -------------------------------------------------------------------
# testcline.com — captcha screen
# -------------------------------------------------------------------
class TestClineCaptchaScreen(ConfigListScreen, Screen):
    skin_HD = """
    <screen name="TestClineCaptchaScreen" position="center,center" size="800,530" title="Free CCcam (TestCline)" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="15,10" size="770,30" font="Regular;24" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="15,45" size="770,2" backgroundColor="{divider}" />
        <widget source="info" render="Label" position="25,55" size="750,50" font="Regular;18" halign="center" valign="center" transparent="1" />
        <widget name="captcha" position="300,110" size="200,70" alphatest="blend" zPosition="2" />
        <widget source="label" render="Label" position="25,190" size="750,30" font="Regular;18" halign="center" valign="center" transparent="1" />
        <widget name="config" position="25,225" size="750,80" selectionPixmap="{sel_list}" foregroundColor="#dce6f0" foregroundColorSelected="#ffffff" transparent="1" scrollbarMode="showOnDemand" itemHeight="40" font="Regular;22" valueFont="Regular;22" />
        <eLabel position="15,440" size="770,2" backgroundColor="{divider}" />
        <eLabel position="200,455" size="180,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="200,499" size="180,4" backgroundColor="#e53935" cornerRadius="2" zPosition="2" />
        <widget source="key_red" render="Label" position="200,455" size="180,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="420,455" size="180,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="420,499" size="180,4" backgroundColor="#43a047" cornerRadius="2" zPosition="2" />
        <widget source="key_green" render="Label" position="420,455" size="180,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <widget name="HelpWindow" position="0,0" size="1,1" transparent="1" alphatest="blend" />
    </screen>
    """
    skin_FHD = """
    <screen name="TestClineCaptchaScreen" position="center,center" size="1200,740" title="Free CCcam (TestCline)" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="20,15" size="1160,45" font="Regular;34" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="20,68" size="1160,2" backgroundColor="{divider}" />
        <widget source="info" render="Label" position="40,85" size="1120,70" font="Regular;26" halign="center" valign="center" transparent="1" />
        <widget name="captcha" position="450,165" size="300,100" alphatest="blend" zPosition="2" />
        <widget source="label" render="Label" position="40,280" size="1120,40" font="Regular;26" halign="center" valign="center" transparent="1" />
        <widget name="config" position="40,330" size="1120,100" selectionPixmap="{sel_list}" foregroundColor="#dce6f0" foregroundColorSelected="#ffffff" transparent="1" scrollbarMode="showOnDemand" itemHeight="50" font="Regular;30" valueFont="Regular;30" />
        <eLabel position="20,625" size="1160,2" backgroundColor="{divider}" />
        <eLabel position="300,642" size="220,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="300,698" size="220,6" backgroundColor="#e53935" cornerRadius="3" zPosition="2" />
        <widget source="key_red" render="Label" position="300,642" size="220,56" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="680,642" size="220,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="680,698" size="220,6" backgroundColor="#43a047" cornerRadius="3" zPosition="2" />
        <widget source="key_green" render="Label" position="680,642" size="220,56" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <widget name="HelpWindow" position="0,0" size="1,1" transparent="1" alphatest="blend" />
    </screen>
    """
    skin_WQHD = """
    <screen name="TestClineCaptchaScreen" position="center,center" size="1600,1060" title="Free CCcam (TestCline)" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="30,20" size="1540,65" font="Regular;46" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="30,100" size="1540,3" backgroundColor="{divider}" />
        <widget source="info" render="Label" position="50,120" size="1500,100" font="Regular;32" halign="center" valign="center" transparent="1" />
        <widget name="captcha" position="600,235" size="400,130" alphatest="blend" zPosition="2" />
        <widget source="label" render="Label" position="50,395" size="1500,60" font="Regular;32" halign="center" valign="center" transparent="1" />
        <widget name="config" position="50,465" size="1500,140" selectionPixmap="{sel_list}" foregroundColor="#dce6f0" foregroundColorSelected="#ffffff" transparent="1" scrollbarMode="showOnDemand" itemHeight="70" font="Regular;42" valueFont="Regular;42" />
        <eLabel position="30,880" size="1540,3" backgroundColor="{divider}" />
        <eLabel position="400,905" size="300,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="400,985" size="300,8" backgroundColor="#e53935" cornerRadius="4" zPosition="2" />
        <widget source="key_red" render="Label" position="400,905" size="300,80" font="Regular;34" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="900,905" size="300,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="900,985" size="300,8" backgroundColor="#43a047" cornerRadius="4" zPosition="2" />
        <widget source="key_green" render="Label" position="900,905" size="300,80" font="Regular;34" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <widget name="HelpWindow" position="0,0" size="1,1" transparent="1" alphatest="blend" />
    </screen>
    """

    def __init__(self, session, server_file, callback):
        width = get_screen_width()
        if width >= 2560:
            res_mode = "wqhd"
            sel_list_size = (1500, 70)
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_mode = "fhd"
            sel_list_size = (1120, 50)
            raw_skin = self.skin_FHD
        else:
            res_mode = "hd"
            sel_list_size = (750, 40)
            raw_skin = self.skin_HD

        self.skin = apply_theme_to_skin(
            raw_skin, theme_key=get_skin_theme(), sel_list_size=sel_list_size, res_mode=res_mode
        )

        Screen.__init__(self, session)
        captcha_title = _("Free CCcam (TestCline)")
        self.setTitle(captcha_title)
        self.session = session
        self.server_file = server_file
        self.callback = callback
        self.http_opener = _make_opener()
        self.captcha_ready = False

        self["TitleText"] = StaticText(captcha_title)
        self["info"] = StaticText(_("Loading captcha, please wait..."))
        self["captcha"] = Pixmap()
        self["label"] = StaticText("")
        self["key_red"] = StaticText(_("Cancel"))
        self["key_green"] = StaticText(_("Submit"))

        self.answer = ConfigText(default="", fixed_size=False)
        self.list = [getConfigListEntry(_("Captcha Answer"), self.answer)]
        ConfigListScreen.__init__(self, self.list, session)

        self["actions"] = ActionMap(
            ["ColorActions", "OkCancelActions"],
            {
                "red": self.cancel,
                "green": self.submit,
                "cancel": self.cancel,
            },
            -2
        )

        self.onLayoutFinish.append(self._start_captcha_load)

    def _start_captcha_load(self):
        threading.Thread(target=self._load_captcha_thread).start()

    def _load_captcha_thread(self):
        try:
            req = Request(TESTCLINE_URL, headers=FREE_CCCAM_HEADERS)
            resp = self.http_opener.open(req, timeout=20)
            try:
                resp.read()
            finally:
                resp.close()

            req = Request(TESTCLINE_CAPTCHA_URL, headers=FREE_CCCAM_HEADERS)
            resp = self.http_opener.open(req, timeout=15)
            try:
                img = resp.read()
            finally:
                resp.close()

            with open(TESTCLINE_CAPTCHA_PATH, "wb") as f:
                f.write(img)

            from twisted.internet import reactor
            reactor.callFromThread(self._on_captcha_loaded)
        except Exception as e:
            from twisted.internet import reactor
            reactor.callFromThread(self._on_captcha_failed, str(e))

    def _on_captcha_loaded(self):
        self.captcha_ready = True
        try:
            pic = loadPNG(TESTCLINE_CAPTCHA_PATH) if loadPNG else None
            if pic:
                self["captcha"].instance.setPixmap(pic)
            else:
                self["info"].text = _("Captcha loaded (image preview unavailable)")
                self["label"].text = _("Open %s on a PC to see the image") % TESTCLINE_CAPTCHA_PATH
                return
        except Exception as e:
            self["info"].text = _("Captcha loaded (preview error: %s)") % str(e)
            self["label"].text = _("Open %s on a PC to see the image") % TESTCLINE_CAPTCHA_PATH
            return

        self["info"].text = _("Captcha loaded – enter the number")
        self["label"].text = _("Enter the number you see in the image above")

    def _on_captcha_failed(self, err):
        self["info"].text = _("Failed to load captcha")
        self.session.openWithCallback(
            lambda _: self.close(),
            MessageBox,
            _("Failed to load captcha:\n%s") % err,
            MessageBox.TYPE_ERROR,
            timeout=10
        )

    def cancel(self):
        self.close()

    def submit(self):
        if not self.captcha_ready:
            self.session.open(
                MessageBox, _("Captcha is still loading – please wait."),
                MessageBox.TYPE_INFO, timeout=3
            )
            return

        answer = (self.answer.value or "").strip()
        if not answer:
            self.session.open(
                MessageBox, _("Please enter the captcha answer."),
                MessageBox.TYPE_ERROR, timeout=3
            )
            return

        self["info"].text = _("Submitting captcha, please wait...")
        threading.Thread(target=self._submit_thread, args=(answer,)).start()

    def _submit_thread(self, answer):
        try:
            payload = urlencode({
                "protocol": "cccam",
                "server": "f3.kcccam.cc",
                "vehicle1": "agree",
                "access_token": answer,
            })
            if not isinstance(payload, bytes):
                payload = payload.encode("utf-8")

            post_headers = dict(FREE_CCCAM_HEADERS)
            post_headers.update({
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://testcline.com",
                "Referer": TESTCLINE_URL,
                "Upgrade-Insecure-Requests": "1",
            })

            req = Request(TESTCLINE_URL, data=payload, headers=post_headers)
            resp = self.http_opener.open(req, timeout=30)
            try:
                html = resp.read()
            finally:
                resp.close()
            try:
                html = html.decode("utf-8", "replace")
            except AttributeError:
                pass

            cline = None
            m = _CLINE_RE.search(html)
            if m:
                cline = "C: %s %s %s %s" % (
                    m.group(1), m.group(2),
                    m.group(3).strip(), m.group(4).strip()
                )

            from twisted.internet import reactor
            reactor.callFromThread(self._on_submit_result, cline, html)
        except Exception as e:
            from twisted.internet import reactor
            reactor.callFromThread(self._on_submit_error, str(e))

    def _on_submit_result(self, cline, html):
        if cline:
            try:
                new_label = _next_freecccam_label(
                    self.server_file, "testcline")
                oscam_block = cline_to_oscam_block(cline, new_label)
                append_reader_to_file(self.server_file, oscam_block)

                msg = _("Free CCcam added!\n\n")
                msg += _("Provider: %s\n") % "testcline.com"
                msg += _("File:     %s\n") % self.server_file
                msg += _("Label:    %s\n") % new_label
                msg += _("\nC-Line:\n%s\n") % cline
                msg += _("\nRestart oscam/ncam to apply.")

                def _done(_=None):
                    self.close()
                    if self.callback:
                        try:
                            self.callback()
                        except Exception:
                            pass

                self.session.openWithCallback(
                    _done,
                    MessageBox, msg, MessageBox.TYPE_INFO, timeout=5
                )
            except Exception as e:
                self.session.openWithCallback(
                    lambda _: self.close(),
                    MessageBox,
                    _("Failed to write reader:\n%s") % str(e),
                    MessageBox.TYPE_ERROR
                )
        else:
            low = (html or "").lower()
            hints = [kw for kw in (
                "already", "limit", "expired", "invalid",
                "wrong", "incorrect", "not allowed", "denied"
            ) if kw in low]
            hint_text = ", ".join(hints) if hints else _("(no hints)")

            self.session.openWithCallback(
                lambda _: self.close(),
                MessageBox,
                _(
                    "Failed to get C-line.\n\nHints: %s\n\n"
                    "Possible reasons:\n"
                    "- Wrong captcha answer\n"
                    "- Already got a line in last 24h\n"
                    "- Captcha expired\n\n"
                    "Try again later or use another provider."
                ) % hint_text,
                MessageBox.TYPE_ERROR,
                timeout=10
            )

    def _on_submit_error(self, err):
        self.session.openWithCallback(
            lambda _: self.close(),
            MessageBox,
            _("Submit failed:\n%s") % err,
            MessageBox.TYPE_ERROR
        )


# -------------------------------------------------------------------
# Input screen for new reader parameters
# -------------------------------------------------------------------
class AddReaderInput(ConfigListScreen, Screen):
    skin_HD = """
    <screen name="AddReaderInput" position="center,center" size="800,450" title="Add Reader" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="15,10" size="770,35" font="Regular;24" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="15,50" size="770,2" backgroundColor="{divider}" />
        <widget name="config" position="25,65" size="750,280" selectionPixmap="{sel_list}" foregroundColor="#dce6f0" foregroundColorSelected="#ffffff" transparent="1" scrollbarMode="showOnDemand" itemHeight="40" font="Regular;22" valueFont="Regular;22" />
        <widget name="HelpWindow" position="0,0" size="1,1" transparent="1" alphatest="blend" />
        <eLabel position="15,365" size="770,2" backgroundColor="{divider}" />
        <eLabel position="200,378" size="180,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="200,422" size="180,4" backgroundColor="#e53935" cornerRadius="2" zPosition="2" />
        <widget source="key_red" render="Label" position="200,378" size="180,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="420,378" size="180,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="420,422" size="180,4" backgroundColor="#43a047" cornerRadius="2" zPosition="2" />
        <widget source="key_green" render="Label" position="420,378" size="180,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_FHD = """
    <screen name="AddReaderInput" position="center,center" size="1200,630" title="Add Reader" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="20,15" size="1160,45" font="Regular;34" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="20,68" size="1160,2" backgroundColor="{divider}" />
        <widget name="config" position="40,90" size="1120,400" selectionPixmap="{sel_list}" foregroundColor="#dce6f0" foregroundColorSelected="#ffffff" transparent="1" scrollbarMode="showOnDemand" itemHeight="50" font="Regular;30" valueFont="Regular;30" />
        <widget name="HelpWindow" position="0,0" size="1,1" transparent="1" alphatest="blend" />
        <eLabel position="20,515" size="1160,2" backgroundColor="{divider}" />
        <eLabel position="300,532" size="220,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="300,588" size="220,6" backgroundColor="#e53935" cornerRadius="3" zPosition="2" />
        <widget source="key_red" render="Label" position="300,532" size="220,56" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="680,532" size="220,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="680,588" size="220,6" backgroundColor="#43a047" cornerRadius="3" zPosition="2" />
        <widget source="key_green" render="Label" position="680,532" size="220,56" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_WQHD = """
    <screen name="AddReaderInput" position="center,center" size="1600,900" title="Add Reader" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="30,20" size="1540,65" font="Regular;46" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <eLabel position="30,100" size="1540,3" backgroundColor="{divider}" />
        <widget name="config" position="50,120" size="1500,600" selectionPixmap="{sel_list}" foregroundColor="#dce6f0" foregroundColorSelected="#ffffff" transparent="1" scrollbarMode="showOnDemand" itemHeight="70" font="Regular;42" valueFont="Regular;42" />
        <widget name="HelpWindow" position="0,0" size="1,1" transparent="1" alphatest="blend" />
        <eLabel position="30,750" size="1540,3" backgroundColor="{divider}" />
        <eLabel position="400,775" size="300,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="400,855" size="300,8" backgroundColor="#e53935" cornerRadius="4" zPosition="2" />
        <widget source="key_red" render="Label" position="400,775" size="300,80" font="Regular;34" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="900,775" size="300,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="900,855" size="300,8" backgroundColor="#43a047" cornerRadius="4" zPosition="2" />
        <widget source="key_green" render="Label" position="900,775" size="300,80" font="Regular;34" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """

    def __init__(self, session, softcam, protocol, callback):
        width = get_screen_width()
        if width >= 2560:
            res_mode = "wqhd"
            sel_list_size = (1500, 70)
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_mode = "fhd"
            sel_list_size = (1120, 50)
            raw_skin = self.skin_FHD
        else:
            res_mode = "hd"
            sel_list_size = (750, 40)
            raw_skin = self.skin_HD

        self.skin = apply_theme_to_skin(
            raw_skin, theme_key=get_skin_theme(), sel_list_size=sel_list_size, res_mode=res_mode
        )

        Screen.__init__(self, session)
        reader_title = _("Add Reader (%s)") % self.protocol.upper()
        self.setTitle(reader_title)
        self.softcam = softcam
        self.protocol = protocol
        self.callback = callback

        self["TitleText"] = StaticText(reader_title)

        filepath = self._get_server_file()
        default_label = generate_reader_label(self.protocol, filepath)

        self.label = ConfigText(default=default_label, fixed_size=False)
        self.host = ConfigText(default="", fixed_size=False)
        self.port = ConfigText(default="", fixed_size=False)
        self.username = ConfigText(default="", fixed_size=False)
        self.password = ConfigText(default="", fixed_size=False)

        self.list = [
            getConfigListEntry(_("Label"), self.label),
            getConfigListEntry(_("Host"), self.host),
            getConfigListEntry(_("Port"), self.port),
            getConfigListEntry(_("Username"), self.username),
            getConfigListEntry(_("Password"), self.password),
        ]
        ConfigListScreen.__init__(self, self.list, session)

        self["key_red"] = StaticText(_("Cancel"))
        self["key_green"] = StaticText(_("Save"))

        self["actions"] = ActionMap(
            ["ColorActions", "OkCancelActions"],
            {
                "red": self.cancel,
                "green": self.save,
                "cancel": self.cancel,
            },
            -2
        )

    def cancel(self):
        self.close()

    def save(self):
        if not self.label.value or not self.host.value or not self.port.value or not self.username.value or not self.password.value:
            self.session.open(
                MessageBox, _("All fields are required!"), MessageBox.TYPE_ERROR)
            return

        block = self._build_cccam_block(
        ) if self.protocol == "cccam" else self._build_newcamd_block()
        filepath = self._get_server_file()

        try:
            append_reader_to_file(filepath, block)
            self.session.openWithCallback(
                lambda _: self.close(),
                MessageBox, _("Reader added successfully!"), MessageBox.TYPE_INFO, timeout=3)
        except Exception as e:
            self.session.openWithCallback(
                lambda _: self.close(),
                MessageBox, _("Failed to write file:\n%s") % str(e), MessageBox.TYPE_ERROR)

    def _get_server_file(self):
        base_dir = get_cam_config_dir() if is_emu_manager_enabled() else CONFIG_PATH
        if self.softcam == "oscam-icam":
            return os.path.join(base_dir, "oscam-icam", "oscam.server")
        return os.path.join(base_dir, "ncam-icam", "ncam.server")

    def _build_cccam_block(self):
        return """[reader]
label                         = {label}
protocol                      = cccam
device                        = {host},{port}
user                          = {user}
password                      = {pwd}
inactivitytimeout             = -1
group                         = 1
emmcache                      = 1,2,2,1
disablecrccws                 = 1
cccversion                    = 2.3.2
""".format(label=self.label.value, host=self.host.value, port=self.port.value, user=self.username.value, pwd=self.password.value)

    def _build_newcamd_block(self):
        return """[reader]
label                         = {label}
protocol                      = newcamd
device                        = {host},{port}
key                           = 0102030405060708091011121314
user                          = {user}
password                      = {pwd}
inactivitytimeout             = -1
disableserverfilter           = 1
group                         = 1
emmcache                      = 1,2,2,1
disablecrccws                 = 1
""".format(label=self.label.value, host=self.host.value, port=self.port.value, user=self.username.value, pwd=self.password.value)


# -------------------------------------------------------------------
# Main plugin screen
# -------------------------------------------------------------------
class EmuInstaller(Screen, OnlineUpdateMixin):
    skin_HD = """
    <screen name="EmuInstaller" position="center,center" size="800,530" title="Emu Installer" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="15,10" size="770,30" font="Regular;24" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="conn_checking" render="Label" position="550,10" size="235,30" font="Regular;18" foregroundColor="#ffd65c" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="conn_connected" render="Label" position="550,10" size="235,30" font="Regular;18" foregroundColor="#92ef80" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="conn_disconnected" render="Label" position="550,10" size="235,30" font="Regular;18" foregroundColor="#f5516d" halign="right" valign="center" transparent="1" zPosition="10" />
        <eLabel position="15,45" size="770,2" backgroundColor="{divider}" />
        <widget source="status" render="Label" position="25,55" size="370,380" font="Regular;20" halign="left" valign="top" transparent="1" />
        <eLabel position="405,55" size="2,380" backgroundColor="{divider}" />
        <widget source="providers" render="Label" position="420,55" size="355,380" font="Regular;18" halign="left" valign="top" transparent="1" />
        <eLabel position="15,445" size="770,2" backgroundColor="{divider}" />
        <eLabel position="15,456" size="124,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="15,500" size="124,4" backgroundColor="#e53935" cornerRadius="2" zPosition="2" />
        <widget source="key_red" render="Label" position="15,456" size="124,44" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="144,456" size="124,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="144,500" size="124,4" backgroundColor="#43a047" cornerRadius="2" zPosition="2" />
        <widget source="key_green" render="Label" position="144,456" size="124,44" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="273,456" size="124,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="273,500" size="124,4" backgroundColor="#fdd835" cornerRadius="2" zPosition="2" />
        <widget source="key_yellow" render="Label" position="273,456" size="124,44" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="402,456" size="124,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="402,500" size="124,4" backgroundColor="#1e88e5" cornerRadius="2" zPosition="2" />
        <widget source="key_blue" render="Label" position="402,456" size="124,44" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="531,456" size="124,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="531,500" size="124,4" backgroundColor="#ab47bc" cornerRadius="2" zPosition="2" />
        <widget source="key_menu" render="Label" position="531,456" size="124,44" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="660,456" size="124,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="660,500" size="124,4" backgroundColor="#00acc1" cornerRadius="2" zPosition="2" />
        <widget source="key_info" render="Label" position="660,456" size="124,44" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_FHD = """
    <screen name="EmuInstaller" position="center,center" size="1200,740" title="Emu Installer" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="20,15" size="1160,45" font="Regular;34" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="conn_checking" render="Label" position="920,20" size="240,40" font="Regular;22" foregroundColor="#ffd65c" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="conn_connected" render="Label" position="920,20" size="240,40" font="Regular;22" foregroundColor="#92ef80" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="conn_disconnected" render="Label" position="920,20" size="240,40" font="Regular;22" foregroundColor="#f5516d" halign="right" valign="center" transparent="1" zPosition="10" />
        <eLabel position="20,68" size="1160,2" backgroundColor="{divider}" />
        <widget source="status" render="Label" position="40,85" size="555,520" font="Regular;24" halign="left" valign="top" transparent="1" />
        <eLabel position="605,85" size="2,520" backgroundColor="{divider}" />
        <widget source="providers" render="Label" position="620,85" size="540,520" font="Regular;22" halign="left" valign="top" transparent="1" />
        <eLabel position="20,625" size="1160,2" backgroundColor="{divider}" />
        <eLabel position="20,642" size="188,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="20,698" size="188,6" backgroundColor="#e53935" cornerRadius="3" zPosition="2" />
        <widget source="key_red" render="Label" position="20,642" size="188,56" font="Regular;20" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="214,642" size="188,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="214,698" size="188,6" backgroundColor="#43a047" cornerRadius="3" zPosition="2" />
        <widget source="key_green" render="Label" position="214,642" size="188,56" font="Regular;20" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="408,642" size="188,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="408,698" size="188,6" backgroundColor="#fdd835" cornerRadius="3" zPosition="2" />
        <widget source="key_yellow" render="Label" position="408,642" size="188,56" font="Regular;20" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="602,642" size="188,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="602,698" size="188,6" backgroundColor="#1e88e5" cornerRadius="3" zPosition="2" />
        <widget source="key_blue" render="Label" position="602,642" size="188,56" font="Regular;20" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="796,642" size="188,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="796,698" size="188,6" backgroundColor="#ab47bc" cornerRadius="3" zPosition="2" />
        <widget source="key_menu" render="Label" position="796,642" size="188,56" font="Regular;20" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="990,642" size="188,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="990,698" size="188,6" backgroundColor="#00acc1" cornerRadius="3" zPosition="2" />
        <widget source="key_info" render="Label" position="990,642" size="188,56" font="Regular;20" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_WQHD = """
    <screen name="EmuInstaller" position="center,center" size="1600,1060" title="Emu Installer" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="30,20" size="1540,65" font="Regular;46" halign="center" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="conn_checking" render="Label" position="1200,25" size="360,55" font="Regular;32" foregroundColor="#ffd65c" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="conn_connected" render="Label" position="1200,25" size="360,55" font="Regular;32" foregroundColor="#92ef80" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="conn_disconnected" render="Label" position="1200,25" size="360,55" font="Regular;32" foregroundColor="#f5516d" halign="right" valign="center" transparent="1" zPosition="10" />
        <eLabel position="30,100" size="1540,3" backgroundColor="{divider}" />
        <widget source="status" render="Label" position="50,120" size="740,740" font="Regular;32" halign="left" valign="top" transparent="1" />
        <eLabel position="800,120" size="3,740" backgroundColor="{divider}" />
        <widget source="providers" render="Label" position="820,120" size="740,740" font="Regular;30" halign="left" valign="top" transparent="1" />
        <eLabel position="30,880" size="1540,3" backgroundColor="{divider}" />
        <eLabel position="30,905" size="250,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="30,985" size="250,8" backgroundColor="#e53935" cornerRadius="4" zPosition="2" />
        <widget source="key_red" render="Label" position="30,905" size="250,80" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="288,905" size="250,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="288,985" size="250,8" backgroundColor="#43a047" cornerRadius="4" zPosition="2" />
        <widget source="key_green" render="Label" position="288,905" size="250,80" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="546,905" size="250,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="546,985" size="250,8" backgroundColor="#fdd835" cornerRadius="4" zPosition="2" />
        <widget source="key_yellow" render="Label" position="546,905" size="250,80" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="804,905" size="250,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="804,985" size="250,8" backgroundColor="#1e88e5" cornerRadius="4" zPosition="2" />
        <widget source="key_blue" render="Label" position="804,905" size="250,80" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="1062,905" size="250,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="1062,985" size="250,8" backgroundColor="#ab47bc" cornerRadius="4" zPosition="2" />
        <widget source="key_menu" render="Label" position="1062,905" size="250,80" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="1320,905" size="250,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="1320,985" size="250,8" backgroundColor="#00acc1" cornerRadius="4" zPosition="2" />
        <widget source="key_info" render="Label" position="1320,905" size="250,80" font="Regular;26" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """

    def __init__(self, session, open_manager_on_start=False):
        width = get_screen_width()
        if width >= 2560:
            res_mode = "wqhd"
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_mode = "fhd"
            raw_skin = self.skin_FHD
        else:
            res_mode = "hd"
            raw_skin = self.skin_HD

        self._applied_theme = get_skin_theme()
        self.skin = apply_theme_to_skin(raw_skin, theme_key=self._applied_theme, res_mode=res_mode)

        Screen.__init__(self, session)
        self.setTitle("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))

        self.conn_result = None
        self.conn_timer = None
        self._reopen_mgr_timer = None
        self._open_manager_on_start = open_manager_on_start
        self.free_cccam_provider = None

        self["TitleText"] = StaticText(
            "%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["conn_checking"] = StaticText(_("Checking..."))
        self["conn_connected"] = StaticText("")
        self["conn_disconnected"] = StaticText("")

        self["key_red"] = StaticText(_("Exit"))
        self["key_green"] = StaticText(_("INSTALL EMU"))
        self["key_yellow"] = StaticText(_("UPDATE"))
        self["key_blue"] = StaticText(_("SETTINGS"))
        self["key_menu"] = StaticText(_("READERS"))
        self["key_info"] = StaticText(_("INFO"))
        self["status"] = StaticText("")
        self["providers"] = StaticText("")

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "InfoActions", "MenuActions", "NumberActions"],
            {
                "ok": self.open_emu_manager,
                "cancel": self.close,
                "red": self.close,
                "green": self.install_all,
                "yellow": self.update_choice,
                "blue": self.open_settings,
                "menu": self.free_cccam,
                "info": self.show_info,
                "0": self.open_biss_key,
            },
            -1
        )

        self.onLayoutFinish.append(self.refresh_ui)
        self.onLayoutFinish.append(self.start_online_update_check)
        if hasattr(self, "onClose"):
            self.onClose.append(self._cleanup_timers)
        if self._open_manager_on_start and hasattr(self, "onFirstExecBegin"):
            self.onFirstExecBegin.append(self._schedule_open_emu_manager)
        self.start_connection_check()

    def start_connection_check(self):
        self["conn_checking"].text = _("Checking...")
        self["conn_connected"].text = ""
        self["conn_disconnected"].text = ""
        self.conn_result = None
        threading.Thread(target=self._test_connection_worker).start()
        if eTimer is not None:
            self.conn_timer = eTimer()
            try:
                self.conn_timer.timeout.connect(self._poll_conn_result)
            except AttributeError:
                self.conn_timer.callback.append(self._poll_conn_result)
            self.conn_timer.start(500, False)

    def _test_connection_worker(self):
        for target in [("8.8.8.8", 53), ("www.google.com", 80)]:
            try:
                s = socket.create_connection(target, timeout=2)
                s.close()
                self.conn_result = True
                return
            except Exception:
                continue
        self.conn_result = False

    def _poll_conn_result(self):
        if self.conn_result is not None:
            if self.conn_timer:
                self.conn_timer.stop()
            self["conn_checking"].text = ""
            if self.conn_result:
                self["conn_connected"].text = u"● " + _("Connected")
            else:
                self["conn_disconnected"].text = u"● " + _("Disconnected")

    def _cleanup_timers(self):
        for t in (getattr(self, "conn_timer", None), getattr(self, "_reopen_mgr_timer", None)):
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass

    def _schedule_open_emu_manager(self):
        if eTimer is not None:
            self._reopen_mgr_timer = eTimer()
            try:
                self._reopen_mgr_timer.timeout.connect(self.open_emu_manager)
            except AttributeError:
                self._reopen_mgr_timer.callback.append(self.open_emu_manager)
            self._reopen_mgr_timer.start(1, True)
        else:
            self.show()
            self.open_emu_manager()

    def open_emu_manager(self):
        self.session.openWithCallback(self._on_emu_manager_closed, EmuManagerScreen)

    def open_settings(self):
        self.session.openWithCallback(self._on_settings_closed, EmuManagerSetupScreen)

    def open_biss_key(self):
        open_biss_key_flow(self.session, on_done=self.refresh_ui)

    def _reload_if_theme_changed(self, reopen_manager=False):
        if get_skin_theme() != getattr(self, "_applied_theme", None):
            self._cleanup_timers()
            self.close("reload_theme_manager" if reopen_manager else "reload_theme")
            return True
        return False

    def _on_emu_manager_closed(self, result=None):
        if not self._reload_if_theme_changed(reopen_manager=(result == "reload_theme")):
            self.refresh_ui()

    def _on_settings_closed(self, _=None):
        if not self._reload_if_theme_changed():
            self.refresh_ui()

    def refresh_ui(self):
        image = detect_image_key()
        image_label = image.upper() if image else _("Unknown")
        if is_emu_manager_enabled():
            mgr_line = _("ON (%s)") % get_cam_dir()
        else:
            mgr_line = _("OFF (Image mode)")
        skin_name = get_theme_display_name(get_skin_theme())
        biss_info = get_current_channel_biss_info(self.session)
        status_text = _(
            "Image: %s | Skin: %s\n"
            "Emu Mgr: %s\n\n"
            "OK     - Emu Manager (Start/Stop/Setup)\n\n"
            "GREEN  - Install emulator components\n\n"
            "YELLOW - Update binary, config, key,\n"
            "         CSS, or plugin\n\n"
            "BLUE   - Plugin Settings (Skin,\n"
            "         Auto-restart, Emu Manager)\n\n"
            "MENU   - Add reader (manual) or\n"
            "         fetch a free CCcam line"
        ) % (image_label, skin_name, mgr_line)
        if biss_info and biss_info.get("is_biss"):
            status_text += "\n" + _("0      - Add BISS Key (%s)") % biss_info["name"]
        else:
            status_text += "\n" + _("0      - Add BISS Key (BISS channel)")
        self["status"].text = status_text

        self["providers"].text = _(
            "Free CCcam providers:\n\n"
            "• CCCamIPTV.tv\n"
            "    returns OSCam reader\n\n"
            "• cccam.net\n"
            "    returns C-line\n\n"
            "• cccampri.me\n"
            "    returns C-line\n\n"
            "• cccamsate.com\n"
            "    returns C-line\n\n"
            "• cccam-premium.pro\n"
            "    returns C-line\n\n"
            "• testcline.com\n"
            "    captcha (manual entry)"
        )

    def install_all(self):
        if is_emu_manager_enabled():
            ensure_manager_dirs()
            bin_dir = get_cam_dir()
            cfg_dir = get_cam_config_dir()
            self.session.openWithCallback(
                lambda data: self._on_update_component_done("install_managed", data),
                ComponentUpdateScreen,
                _("Installing Emulators (Emu Manager)"),
                _("Downloading emubin.tar.gz -> %s\nDownloading emuconfig.tar.gz -> %s...") % (bin_dir, cfg_dir),
                lambda: install_managed_emus(bin_dir, cfg_dir),
            )
            return

        image = detect_image_key()
        if not image:
            self.session.open(MessageBox, _("Image not recognized. Cannot proceed."),
                              MessageBox.TYPE_ERROR)
            return

        install_feed_packages(self.session)

        tmp_script = "/tmp/emuscript.tar.gz"
        tmp_bin = "/tmp/emubin.tar.gz"
        tmp_config = "/tmp/emuconfig.tar.gz"
        script_url = SCRIPT_URL_TEMPLATE.format(image=image)

        try:
            self.session.open(MessageBox, _("Downloading script package..."),
                              MessageBox.TYPE_INFO, timeout=2)
            download_to(script_url, tmp_script)
            self.session.open(MessageBox, _("Downloading binary package..."),
                              MessageBox.TYPE_INFO, timeout=2)
            download_to(BIN_URL, tmp_bin)
            self.session.open(MessageBox, _("Downloading config package..."),
                              MessageBox.TYPE_INFO, timeout=2)
            download_to(CONFIG_URL, tmp_config)
        except Exception as e:
            self.session.open(MessageBox, _("Download failed:\n%s") % str(e),
                              MessageBox.TYPE_ERROR)
            return

        try:
            extract_to_target(tmp_script, SCRIPT_PATHS[image], executable=True)
            extract_to_target(tmp_bin, BIN_PATHS[image], executable=True)
            extract_to_target(tmp_config, CONFIG_PATH)
        except Exception as e:
            self.session.open(MessageBox, _("Extraction failed:\n%s") % str(e),
                              MessageBox.TYPE_ERROR)
            return
        finally:
            for f in (tmp_script, tmp_bin, tmp_config):
                try:
                    os.remove(f)
                except Exception:
                    pass

        self.session.open(MessageBox, _("Installation completed successfully!"),
                          MessageBox.TYPE_INFO, timeout=5)
        self.refresh_ui()

    def update_choice(self):
        choices = [
            (_("Update Binary Files (oscam/ncam)"), "bin"),
            (_("Update Config Files"), "config"),
            (_("Update SoftCam.Key"), "softcam"),
            (_("Download OSCam WebIF CSS Style"), "css"),
            (_("Update Plugin (online)"), "plugin"),
        ]
        self.session.openWithCallback(
            self.update_component, EmuChoiceScreen,
            title=_("Select what to update"), list=choices)

    def check_online_update(self):
        self.start_online_update_check(force=True, manual=True)

    def update_component(self, choice):
        if choice is None:
            return
        component = choice[1]
        if component == "plugin":
            self.start_online_update_check(force=True, manual=True)
            return
        if component == "settings":
            self.open_settings()
            return

        if component == "bin":
            if is_emu_manager_enabled():
                ensure_manager_dirs()
                target = get_cam_dir()
            else:
                image = detect_image_key()
                if not image:
                    self.session.open(
                        MessageBox,
                        _("Image not recognized. Cannot proceed."),
                        MessageBox.TYPE_ERROR,
                    )
                    return
                target = BIN_PATHS[image]
            self._bin_update_target = target
            choices = [
                ("oscam-icam", ["oscam-icam"]),
                ("ncam-icam", ["ncam-icam"]),
                (_("Both (oscam-icam & ncam-icam)"), ["oscam-icam", "ncam-icam"]),
            ]
            self.session.openWithCallback(
                self._on_binary_choice, EmuChoiceScreen,
                title=_("Select binary to update (%s)") % target, list=choices)
        elif component == "config":
            if is_emu_manager_enabled():
                ensure_manager_dirs()
                cfg_target = get_cam_config_dir()
            else:
                cfg_target = CONFIG_PATH

            def _do_config_update():
                res = update_config_files(cfg_target)
                res["restart_info"] = auto_restart_emu("config")
                return res

            self.session.openWithCallback(
                lambda data: self._on_update_component_done("config", data),
                ComponentUpdateScreen,
                _("Updating Config Files"),
                _("Downloading emuconfig.tar.gz to %s...") % cfg_target,
                _do_config_update,
            )
        elif component == "softcam":
            def _do_softcam_update():
                res = update_softcam_key()
                res["restart_info"] = auto_restart_emu("softcam")
                return res

            self.session.openWithCallback(
                lambda data: self._on_update_component_done("softcam", data),
                ComponentUpdateScreen,
                _("Updating SoftCam.Key"),
                _("Downloading SoftCam.Key..."),
                _do_softcam_update,
            )
        elif component == "css":
            self.session.openWithCallback(
                self._on_css_styles_fetched,
                ComponentUpdateScreen,
                _("OSCam WebIF CSS Styles"),
                _("Fetching available OSCam WebIF CSS styles..."),
                fetch_webif_css_styles,
            )

    def _on_binary_choice(self, choice):
        if choice is None:
            return
        names = choice[1]
        target = getattr(self, "_bin_update_target", None)
        if not target:
            return

        def _do_bin_update():
            res = update_binary_from_repo(names, target)
            res["restart_info"] = auto_restart_emu("bin", updated_files=names)
            return res

        self.session.openWithCallback(
            lambda data: self._on_update_component_done("bin", data),
            ComponentUpdateScreen,
            _("Updating Binary Files"),
            _("Downloading %s to %s...") % (", ".join(names), target),
            _do_bin_update,
        )

    def _on_css_styles_fetched(self, data):
        if data is None:
            return
        error = data.get("error")
        if error:
            self.session.open(
                MessageBox,
                _("Failed to load CSS styles:\n%s") % error,
                MessageBox.TYPE_ERROR,
            )
            return
        styles = data.get("result") or []
        if not styles:
            self.session.open(
                MessageBox,
                _("No CSS styles found."),
                MessageBox.TYPE_ERROR,
            )
            return
        choices = [(item["label"], item) for item in styles]
        self.session.openWithCallback(
            self._on_css_style_chosen, EmuChoiceScreen,
            title=_("Select OSCam WebIF CSS Style"), list=choices)

    def _on_css_style_chosen(self, choice):
        if choice is None:
            return
        self._selected_css_style = choice[1]
        dirs = get_css_target_dirs()
        if len(dirs) == 1:
            self._download_css_style_to_dirs(self._selected_css_style, dirs)
            return
        choices = [(_("All OSCam config folders (%d)") % len(dirs), dirs)]
        for d in dirs:
            choices.append(("%s  (%s)" % (os.path.basename(d) or d, d), [d]))
        self.session.openWithCallback(
            self._on_css_target_chosen, EmuChoiceScreen,
            title=_("Download CSS to which OSCam folder?"), list=choices)

    def _on_css_target_chosen(self, choice):
        if choice is None:
            return
        self._download_css_style_to_dirs(self._selected_css_style, choice[1])

    def _download_css_style_to_dirs(self, style, target_dirs):
        def _do_css_update():
            res = download_webif_css_style(style["name"], style["url"], target_dirs)
            res["restart_info"] = auto_restart_emu("css")
            return res

        self.session.openWithCallback(
            lambda data: self._on_update_component_done("css", data),
            ComponentUpdateScreen,
            _("Downloading OSCam WebIF CSS"),
            _("Downloading %s...") % style["name"],
            _do_css_update,
        )

    def _on_update_component_done(self, component, data):
        if data is None:
            return
        error = data.get("error")
        if error:
            self.session.open(
                MessageBox,
                _("Update failed:\n%s") % error,
                MessageBox.TYPE_ERROR,
            )
            return

        result = data.get("result") or {}
        restart_info = result.get("restart_info") or {}
        if restart_info.get("restarted"):
            retune_current_service(self.session)
            restart_note = _("Auto-restarted: %s") % (restart_info.get("cam") or "SoftCam")
        else:
            restart_note = (
                _("Restart OSCam to apply.") if component == "css"
                else _("Restart your softcam to apply.")
            )

        if component == "bin":
            target = result.get("target", "")
            files = result.get("files") or []
            sizes = result.get("sizes") or {}
            if sizes:
                files_str = ", ".join(
                    _("%s (%d bytes)") % (fn, sizes[fn]) if fn in sizes else fn
                    for fn in files
                )
            else:
                files_str = ", ".join(files) if files else _("(none)")
            msg = _(
                "Binary files updated successfully!\n\n"
                "Target: %s\n"
                "Files:  %s\n\n"
                "%s"
            ) % (target, files_str, restart_note)
        elif component == "config":
            target = result.get("target", CONFIG_PATH)
            files = result.get("files") or []
            msg = _(
                "Config files updated successfully!\n\n"
                "Target: %s\n"
                "Files updated: %d\n\n"
                "%s"
            ) % (target, len(files), restart_note)
        elif component == "softcam":
            targets = result.get("targets") or []
            size = result.get("size", 0)
            target_lines = "\n".join("- %s" % p for p in targets)
            msg = _(
                "SoftCam.Key updated successfully! (%d bytes)\n\n"
                "Updated paths:\n%s\n\n"
                "%s"
            ) % (size, target_lines, restart_note)
        elif component == "css":
            label = result.get("label") or result.get("name", "")
            size = result.get("size", 0)
            saved = result.get("saved") or []
            updated_confs = result.get("updated_confs") or []
            saved_lines = "\n".join("- %s" % p for p in saved)
            msg = _(
                "OSCam WebIF CSS downloaded successfully!\n\n"
                "Style: %s (%d bytes)\n"
                "Saved to:\n%s"
            ) % (label, size, saved_lines)
            if updated_confs:
                conf_lines = "\n".join("- %s" % p for p in updated_confs)
                msg += _("\n\nUpdated httpcss in:\n%s") % conf_lines
            msg += "\n\n%s" % restart_note
        elif component == "install_managed":
            bin_dir = result.get("bin_dir", "")
            cfg_dir = result.get("cfg_dir", "")
            bin_files = result.get("bin_files") or []
            cfg_files = result.get("cfg_files") or []
            msg = _(
                "Emulator components installed (Emu Manager mode)!\n\n"
                "Binaries (%s):\n  %s\n\n"
                "Config (%s):\n  %d files\n\n"
                "Press OK in EmuInstaller to start your SoftCam."
            ) % (bin_dir, ", ".join(bin_files) if bin_files else _("(none)"), cfg_dir, len(cfg_files))
        else:
            msg = _("Update completed successfully!")

        self.session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=6)
        self.refresh_ui()

    def add_reader(self):
        choices = [("oscam-icam", "oscam-icam"), ("ncam-icam", "ncam-icam")]
        self.session.openWithCallback(
            self.add_reader_softcam_chosen, EmuChoiceScreen,
            title=_("Select softcam"), list=choices)

    def add_reader_softcam_chosen(self, choice):
        if choice is None:
            return
        self.selected_softcam = choice[1]
        choices = [("CCcam", "cccam"), (_("NewCamd (mgcamd)"), "mgcamd")]
        self.session.openWithCallback(
            self.add_reader_protocol_chosen, EmuChoiceScreen,
            title=_("Select reader type"), list=choices)

    def add_reader_protocol_chosen(self, choice):
        if choice is None:
            return
        protocol = choice[1]
        self.session.open(AddReaderInput, self.selected_softcam,
                          protocol, self.add_reader_done)

    def add_reader_done(self):
        self.refresh_ui()

    # ------- Readers & Free CCcam (MENU button) -------
    def free_cccam(self):
        biss_info = get_current_channel_biss_info(self.session)
        biss_item = (_("Add BISS Key        (current BISS channel)"), "add_biss_key")
        choices = [
            (_("Add Reader          (manual CCcam / NewCamd)"), "add_reader_manual"),
            (_("CCCamIPTV.tv        (returns OSCam reader)"), "cccam_iptv_tv"),
            (_("cccam.net           (returns C-line, converted)"), "ccam_net"),
            (_("cccampri.me         (returns C-line, converted)"), "cccampri"),
            (_("cccamsate.com       (returns C-line, converted)"), "cccamsate"),
            (_("cccam-premium.pro   (returns C-line, converted)"), "cccamsate_premium"),
            (_("testcline.com       (captcha – manual entry)"), "testcline"),
        ]
        if biss_info and biss_info.get("is_biss"):
            choices.insert(0, biss_item)
        else:
            choices.insert(1, biss_item)
        self.session.openWithCallback(
            self._free_cccam_provider_chosen, EmuChoiceScreen,
            title=_("Readers & Free CCcam"), list=choices)

    def _free_cccam_provider_chosen(self, choice):
        if choice is None:
            return
        if choice[1] == "add_biss_key":
            self.open_biss_key()
            return
        if choice[1] == "add_reader_manual":
            self.add_reader()
            return
        self.free_cccam_provider = choice[1]

        oscam_dir = detect_oscam_config_dir()
        ncam_dir = detect_ncam_config_dir()

        choices = []
        if oscam_dir:
            choices.append(("oscam   (%s)" % oscam_dir, ("oscam", oscam_dir)))
        if ncam_dir:
            choices.append(("ncam    (%s)" % ncam_dir, ("ncam", ncam_dir)))

        if not choices:
            self.session.open(
                MessageBox,
                _(
                    "Could not detect oscam or ncam config directory.\n\n"
                    "Make sure oscam/ncam is running (version file "
                    "in /var/volatile/tmp/.oscam/ or .ncam/)."
                ),
                MessageBox.TYPE_ERROR)
            return

        if len(choices) == 1:
            self._free_cccam_do(choices[0][1])
        else:
            self.session.openWithCallback(
                self._free_cccam_do, EmuChoiceScreen,
                title=_("Add free CCcam to which softcam?"), list=choices)

    def _free_cccam_do(self, choice):
        if choice is None:
            return
        softcam, config_dir = choice
        server_file = os.path.join(
            config_dir,
            "oscam.server" if softcam == "oscam" else "ncam.server")

        # TestCline → open its own captcha screen (modal, own close flow)
        if self.free_cccam_provider == "testcline":
            self.session.open(TestClineCaptchaScreen, server_file,
                              self.refresh_ui)
            return

        if self.free_cccam_provider == "ccam_net":
            fetch_func = fetch_free_cccam_from_cccam_net
            provider_tag = "net"
            provider_name = "cccam.net"
        elif self.free_cccam_provider == "cccampri":
            fetch_func = fetch_free_cccam_from_cccampri
            provider_tag = "cccampri"
            provider_name = "cccampri.me"
        elif self.free_cccam_provider == "cccamsate":
            fetch_func = fetch_free_cccam_from_cccamsate
            provider_tag = "cccamsate"
            provider_name = "cccamsate.com"
        elif self.free_cccam_provider == "cccamsate_premium":
            fetch_func = fetch_free_cccam_from_cccam_premium
            provider_tag = "cccamsate_premium"
            provider_name = "cccam-premium.pro"
        else:
            fetch_func = fetch_free_cccam_from_cccam_iptv_tv
            provider_tag = "iptv"
            provider_name = "CCCamIPTV.tv"

        # Open the fetch screen.  When it finishes it calls close(dict)
        # → EmuInstaller becomes modal top → callback fires →
        # _free_cccam_finish can open MessageBox safely.
        self.session.openWithCallback(
            lambda data: self._free_cccam_finish(
                data, server_file, provider_tag, provider_name),
            FreeCCamFetchScreen, fetch_func, provider_name
        )

    def _free_cccam_finish(self, data, server_file, provider_tag, provider_name):
        if data is None:
            return

        error = data.get("error")
        result = data.get("result")

        if error:
            self.session.open(MessageBox,
                              _("Failed to fetch free CCcam:\n%s") % error,
                              MessageBox.TYPE_ERROR)
            return

        if not result:
            self.session.open(MessageBox, _("No data returned from provider."),
                              MessageBox.TYPE_ERROR)
            return

        try:
            cline = (result.get("cccam") or "").strip()
            updated = result.get("updated") or _("unknown")
            oscam_block = (result.get("oscam") or "").strip()
            if not oscam_block:
                if not cline:
                    raise Exception(
                        _("Server did not return a C-line or an OSCam block"))
                oscam_block = cline_to_oscam_block(
                    cline, "FreeCCcam_%s" % provider_tag)
        except Exception as e:
            self.session.open(MessageBox, _("Failed to process line:\n%s") % str(e),
                              MessageBox.TYPE_ERROR)
            return

        new_label = _next_freecccam_label(server_file, provider_tag)
        oscam_block = _rename_reader_label(oscam_block, new_label)

        try:
            append_reader_to_file(server_file, oscam_block)
        except Exception as e:
            self.session.open(MessageBox,
                              _("Failed to write %s:\n%s") % (
                                  server_file, str(e)),
                              MessageBox.TYPE_ERROR)
            return

        msg = _("Free CCcam added!\n\n")
        msg += _("Provider: %s\n") % provider_name
        msg += _("File:     %s\n") % server_file
        msg += _("Label:    %s\n") % new_label
        msg += _("Updated:  %s\n") % updated
        if cline:
            msg += _("\nC-Line:\n%s\n") % cline
        msg += _("\nRestart oscam/ncam to apply.")

        self.session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=5)
        self.refresh_ui()

    def show_info(self):
        self.session.open(MessageBox, get_plugin_info(),
                          MessageBox.TYPE_INFO, timeout=10)


def open_biss_key_flow(session, on_done=None):
    biss_info = get_current_channel_biss_info(session)
    if not biss_info:
        session.open(
            MessageBox,
            _("No active TV channel detected."),
            MessageBox.TYPE_ERROR,
            timeout=5,
        )
        return

    if not biss_info.get("is_biss"):
        caids = biss_info.get("caids") or []
        caid_str = " ".join("%04X" % c for c in caids) if caids else _("None")
        session.open(
            MessageBox,
            _(
                "Current channel is not BISS encrypted.\n\n"
                "Channel: %s\n"
                "Detected CAIDs: %s\n"
                "(BISS requires CAID 2600)"
            ) % (biss_info.get("name") or "-", caid_str),
            MessageBox.TYPE_INFO,
            timeout=6,
        )
        return

    softcam_targets = get_softcam_key_targets()
    existing_key = find_existing_biss_key(biss_info, softcam_targets)

    def _on_biss_applied(data):
        if data is None:
            return
        error = data.get("error")
        if error:
            session.open(
                MessageBox,
                _("Failed to save BISS key:\n%s") % error,
                MessageBox.TYPE_ERROR,
                timeout=6,
            )
            return
        result = data.get("result") or {}
        restart_info = result.get("restart_info") or {}
        retune_current_service(session)
        if restart_info.get("restarted"):
            restart_note = _("Auto-restarted: %s") % (restart_info.get("cam") or "SoftCam")
        else:
            restart_note = _("Restart your softcam to apply.")
        msg = _(
            "BISS key saved!\n\n"
            "Channel: %s (%s)\n"
            "Key:     %s\n"
            "Entry:   %s\n\n"
            "%s"
        ) % (
            biss_info.get("name") or "-",
            biss_info.get("orb") or "-",
            format_biss_key_grouped(result.get("key") or ""),
            result.get("key_line") or "",
            restart_note,
        )
        session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=5)
        if on_done is not None:
            try:
                on_done()
            except Exception:
                pass

    def _on_biss_key_entered(key16):
        if not key16:
            return

        def _do_apply():
            res = write_biss_key_to_softcam(biss_info, key16, softcam_targets)
            save_biss_history_entry(
                key16,
                channel=biss_info.get("name") or "",
                orb=biss_info.get("orb") or "",
                key_id=biss_info.get("key_id") or "",
            )
            res["restart_info"] = auto_restart_emu("biss", force=True)
            return res

        session.openWithCallback(
            _on_biss_applied,
            ComponentUpdateScreen,
            _("Applying BISS Key"),
            _("Saving BISS key to SoftCam.Key and restarting Emu..."),
            _do_apply,
        )

    session.openWithCallback(
        _on_biss_key_entered,
        BissKeyBoardScreen,
        biss_info,
        initial_key=existing_key,
        choice_screen_cls=EmuChoiceScreen,
    )


def open_biss_key_main(session, **kwargs):
    open_biss_key_flow(session)


def _open_emu_installer(session, open_manager=False):
    def _on_main_close(result=None):
        if result == "reload_theme":
            _open_emu_installer(session, open_manager=False)
        elif result == "reload_theme_manager":
            _open_emu_installer(session, open_manager=True)
    session.openWithCallback(_on_main_close, EmuInstaller, open_manager_on_start=open_manager)


def main(session, **kwargs):
    _open_emu_installer(session)


def _open_emu_manager(session):
    def _on_mgr_close(result=None):
        if result == "reload_theme":
            _open_emu_manager(session)
    session.openWithCallback(_on_mgr_close, EmuManagerScreen)


def open_emu_manager_main(session, **kwargs):
    _open_emu_manager(session)


def Plugins(**kwargs):
    ext_hotkey_where = [PluginDescriptor.WHERE_EXTENSIONSMENU]
    where_buttonsetup = getattr(PluginDescriptor, "WHERE_BUTTONSETUP", None)
    if where_buttonsetup is not None:
        ext_hotkey_where.append(where_buttonsetup)

    descriptors = [
        PluginDescriptor(
            where=[PluginDescriptor.WHERE_SESSIONSTART], fnc=main),
        PluginDescriptor(
            name="EmuInstaller",
            description=_("Install/Update emulator components + add readers"),
            icon="logo.png",
            where=PluginDescriptor.WHERE_PLUGINMENU,
            fnc=main
        ),
        PluginDescriptor(
            where=PluginDescriptor.WHERE_AUTOSTART,
            needsRestart=True,
            fnc=autostart_emu
        ),
        PluginDescriptor(
            name=_("Add BISS Key"),
            description=_("Add BISS key for current channel and restart Emu"),
            icon="logo.png",
            where=list(ext_hotkey_where),
            needsRestart=False,
            fnc=open_biss_key_main,
        ),
    ]
    if is_emu_manager_enabled():
        descriptors.append(
            PluginDescriptor(
                name=_("Emu Manager"),
                description=_("Start, stop, restart SoftCams (EmuInstaller)"),
                icon="logo.png",
                where=list(ext_hotkey_where),
                needsRestart=False,
                fnc=open_emu_manager_main,
            )
        )
        if is_restart_ext_enabled():
            descriptors.append(
                PluginDescriptor(
                    name=_("Restart softcam"),
                    description=_("Restart active softcam (EmuInstaller)"),
                    where=list(ext_hotkey_where),
                    needsRestart=False,
                    fnc=restart_active_emu,
                )
            )
    return descriptors
