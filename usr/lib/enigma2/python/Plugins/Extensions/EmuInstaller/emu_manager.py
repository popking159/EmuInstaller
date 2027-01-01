# -*- coding: utf-8 -*-
from __future__ import print_function

import math
import os
import struct
import subprocess
import threading
import zlib

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Components.config import (
    ConfigSelection,
    ConfigSubsection,
    ConfigText,
    ConfigYesNo,
    config,
    getConfigListEntry,
)
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import getDesktop  # type: ignore

try:
    from . import _
except Exception:
    try:
        from __init__ import _  # type: ignore
    except Exception:
        def _(s):
            return s

try:
    from .theme import (
        THEMES,
        apply_theme_to_skin,
        ensure_all_selection_pixmaps,
        get_theme_choices,
    )
except Exception:
    from theme import (  # type: ignore
        THEMES,
        apply_theme_to_skin,
        ensure_all_selection_pixmaps,
        get_theme_choices,
    )

try:
    from Components.config import configfile
except Exception:
    configfile = None

try:
    from enigma import eTimer  # type: ignore
except Exception:
    eTimer = None

try:
    from Tools.LoadPixmap import LoadPixmap
except Exception:
    LoadPixmap = None

try:
    from subprocess import DEVNULL  # type: ignore
except ImportError:
    DEVNULL = None


DEFAULT_CAM_DIR = "/etc/enigma2/EmuInstaller/bin"
DEFAULT_CAM_CONFIG = "/etc/enigma2/EmuInstaller/config"
KNOWN_CAM_PROCS = (
    "oscam",
    "ncam",
    "mgcamd",
    "wicard",
    "camd3",
    "mcas",
    "cccam",
    "gbox",
    "mpcs",
    "mbox",
    "newcs",
    "vizcam",
    "rucam",
)
_IGNORED_EXTENSIONS = (
    ".txt",
    ".log",
    ".key",
    ".conf",
    ".cfg",
    ".css",
    ".json",
    ".tar",
    ".gz",
    ".ipk",
    ".png",
    ".svg",
    ".py",
    ".pyc",
    ".pyo",
)

_ENIGMA_STARTED = False
_AUTO_STARTER = None


def _init_config():
    if not hasattr(config, "plugins"):
        return None
    if not hasattr(config.plugins, "EmuInstaller"):
        config.plugins.EmuInstaller = ConfigSubsection()
    sub = config.plugins.EmuInstaller
    if not hasattr(sub, "emu_manager_enabled"):
        sub.emu_manager_enabled = ConfigYesNo(default=False)
    if not hasattr(sub, "actcam"):
        sub.actcam = ConfigText(default="none")
    if not hasattr(sub, "camdir"):
        sub.camdir = ConfigText(default=DEFAULT_CAM_DIR, fixed_size=False)
    if not hasattr(sub, "camconfig"):
        sub.camconfig = ConfigText(default=DEFAULT_CAM_CONFIG, fixed_size=False)
    if not hasattr(sub, "restartext"):
        sub.restartext = ConfigYesNo(default=True)
    if not hasattr(sub, "auto_restart_after_update"):
        sub.auto_restart_after_update = ConfigYesNo(default=True)
    if not hasattr(sub, "skin_theme"):
        sub.skin_theme = ConfigSelection(default="cyan", choices=get_theme_choices())
    return sub


_CFG = _init_config()


def _normalize_dir_path(path, default):
    val = str(path or "").strip()
    if not val:
        return default
    if len(val) > 1:
        val = val.rstrip("/")
    return val or default


def is_emu_manager_enabled():
    sub = _init_config()
    try:
        return bool(sub.emu_manager_enabled.value) if sub else False
    except Exception:
        return False


def is_restart_ext_enabled():
    sub = _init_config()
    try:
        return bool(sub.restartext.value) if sub else True
    except Exception:
        return True


def is_auto_restart_enabled():
    sub = _init_config()
    try:
        return bool(sub.auto_restart_after_update.value) if sub else True
    except Exception:
        return True


def get_skin_theme():
    sub = _init_config()
    try:
        val = str(sub.skin_theme.value or "cyan").strip().lower()
        return val if val in THEMES else "cyan"
    except Exception:
        return "cyan"


def get_cam_dir():
    sub = _init_config()
    try:
        return _normalize_dir_path(sub.camdir.value, DEFAULT_CAM_DIR)
    except Exception:
        return DEFAULT_CAM_DIR


def get_cam_config_dir():
    sub = _init_config()
    try:
        return _normalize_dir_path(sub.camconfig.value, DEFAULT_CAM_CONFIG)
    except Exception:
        return DEFAULT_CAM_CONFIG


def get_active_cam():
    sub = _init_config()
    try:
        val = str(sub.actcam.value or "").strip()
        return val or "none"
    except Exception:
        return "none"


def save_manager_config():
    sub = _init_config()
    if sub is not None:
        try:
            sub.save()
        except Exception:
            pass
    if configfile is not None:
        try:
            configfile.save()
        except Exception:
            pass


def set_active_cam(cam_name):
    sub = _init_config()
    if sub is not None:
        sub.actcam.value = str(cam_name or "none").strip() or "none"
        save_manager_config()


def set_emu_manager_enabled(enabled):
    sub = _init_config()
    if sub is not None:
        sub.emu_manager_enabled.value = bool(enabled)
        save_manager_config()


def ensure_manager_dirs():
    for path in (get_cam_dir(), get_cam_config_dir()):
        if path and not os.path.exists(path):
            os.makedirs(path)


def is_cam_script(cam):
    low = str(cam or "").lower()
    return (
        low.endswith(".sh")
        or low.startswith("softcam")
        or low.startswith("cardserver")
    )


def resolve_cam_config_dir(cam, camconfig=None):
    base = _normalize_dir_path(camconfig if camconfig is not None else get_cam_config_dir(), DEFAULT_CAM_CONFIG)
    sub = os.path.join(base, str(cam or ""))
    if cam and os.path.isdir(sub):
        return sub
    return base


def get_cam_start_cmd(cam, camdir=None, camconfig=None):
    cdir = _normalize_dir_path(camdir if camdir is not None else get_cam_dir(), DEFAULT_CAM_DIR)
    cfg_dir = resolve_cam_config_dir(cam, camconfig)
    cam_bin = os.path.join(cdir, cam)
    low = str(cam or "").lower()

    if is_cam_script(low):
        return '"%s" start' % cam_bin
    if "oscam" in low or "ncam" in low:
        return 'ulimit -s 1024; "%s" -b -c "%s"' % (cam_bin, cfg_dir)
    if "wicard" in low:
        return 'ulimit -s 512; "%s" -d -c "%s/wicardd.conf"' % (cam_bin, cfg_dir)
    if "cccam" in low:
        cccam_cfg = os.path.join(cfg_dir, "CCcam.cfg")
        if os.path.isfile(cccam_cfg):
            return '"%s" -C "%s"' % (cam_bin, cccam_cfg)
        return '"%s"' % cam_bin
    if "camd3" in low:
        return '"%s" "%s/camd3.config"' % (cam_bin, cfg_dir)
    if "mbox" in low:
        return '"%s" "%s/mbox.cfg"' % (cam_bin, cfg_dir)
    if "mpcs" in low:
        return '"%s" -c "%s/"' % (cam_bin, cfg_dir)
    if "newcs" in low:
        return '"%s" -C "%s/newcs.conf"' % (cam_bin, cfg_dir)
    if "vizcam" in low:
        return '"%s" -b -c "%s/"' % (cam_bin, cfg_dir)
    return '"%s"' % cam_bin


def get_cam_stop_cmd(cam, camdir=None):
    if not cam or cam == "none":
        return ""
    cdir = _normalize_dir_path(camdir if camdir is not None else get_cam_dir(), DEFAULT_CAM_DIR)
    if is_cam_script(cam):
        return '"%s" stop' % os.path.join(cdir, cam)
    return 'killall -15 "%s" 2>/dev/null; sleep 1; killall -9 "%s" 2>/dev/null' % (cam, cam)


def list_available_cams(camdir=None):
    cdir = _normalize_dir_path(camdir if camdir is not None else get_cam_dir(), DEFAULT_CAM_DIR)
    if not os.path.isdir(cdir):
        return []
    cams = []
    try:
        entries = sorted(os.listdir(cdir))
    except Exception:
        return []
    for name in entries:
        if not name or name.startswith(".") or name.endswith(".emu_tmp"):
            continue
        if name.lower().endswith(_IGNORED_EXTENSIONS):
            continue
        full_path = os.path.join(cdir, name)
        if not os.path.isfile(full_path):
            continue
        try:
            os.chmod(full_path, 0o755)
        except Exception:
            pass
        cams.append(name)
    return cams


def _iter_proc_entries():
    if not os.path.isdir("/proc"):
        return []
    entries = []
    try:
        pids = os.listdir("/proc")
    except Exception:
        return []
    for pid in pids:
        if not pid.isdigit():
            continue
        comm = ""
        argv0 = ""
        try:
            with open(os.path.join("/proc", pid, "comm"), "r") as f:
                comm = f.read().strip()
        except Exception:
            pass
        try:
            with open(os.path.join("/proc", pid, "cmdline"), "rb") as f:
                raw = f.read().split(b"\x00", 1)[0]
                if raw:
                    argv0 = os.path.basename(raw.decode("utf-8", "ignore"))
        except Exception:
            pass
        if comm or argv0:
            entries.append((comm, argv0))
    return entries


def get_running_cams(cam_list=None, proc_entries=None):
    cams = list(cam_list) if cam_list is not None else list_available_cams()
    if not cams:
        return []
    entries = _iter_proc_entries() if proc_entries is None else proc_entries
    running = []
    for cam in cams:
        low_cam = cam.lower()
        short_cam = low_cam[:15]  # Linux /proc/<pid>/comm truncates at 15 chars
        for comm, argv0 in entries:
            c_low = (comm or "").lower()
            a_low = (argv0 or "").lower()
            if a_low == low_cam or c_low == low_cam or (c_low and c_low == short_cam):
                running.append(cam)
                break
    return running


def is_any_known_cam_running(extra_cam=None, proc_entries=None):
    entries = _iter_proc_entries() if proc_entries is None else proc_entries
    if not entries:
        return False
    tokens = list(KNOWN_CAM_PROCS)
    if extra_cam and extra_cam != "none":
        tokens.insert(0, str(extra_cam).lower())
    for comm, argv0 in entries:
        combined = "%s %s" % ((comm or "").lower(), (argv0 or "").lower())
        for tok in tokens:
            if tok and tok in combined:
                return True
    return False


def stop_cam(cam, camdir=None):
    cmd = get_cam_stop_cmd(cam, camdir=camdir)
    if cmd:
        try:
            subprocess.call(cmd, shell=True)
        except Exception as e:
            print("[EmuInstaller][EmuManager] Stop error: %s" % e)
    for path in ("/tmp/ecm.info", "/var/tmp/%s.pid" % cam):
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass


def start_cam(cam, camdir=None, camconfig=None):
    if not cam or cam == "none":
        raise Exception(_("No SoftCam selected."))
    cdir = _normalize_dir_path(camdir if camdir is not None else get_cam_dir(), DEFAULT_CAM_DIR)
    cam_bin = os.path.join(cdir, cam)
    if not os.path.isfile(cam_bin):
        raise Exception(_("SoftCam binary not found:\n%s") % cam_bin)
    try:
        os.chmod(cam_bin, 0o755)
    except Exception:
        pass

    prev = get_active_cam()
    to_stop = set(get_running_cams(list_available_cams(cdir)))
    if prev and prev != "none":
        to_stop.add(prev)
    to_stop.add(cam)
    for old_cam in to_stop:
        stop_cam(old_cam, camdir=cdir)

    cmd = get_cam_start_cmd(cam, camdir=cdir, camconfig=camconfig)
    print("[EmuInstaller][EmuManager] Starting: %s" % cmd)
    if DEVNULL is not None:
        subprocess.Popen(
            cmd,
            shell=True,
            stdin=DEVNULL,
            stdout=DEVNULL,
            stderr=DEVNULL,
            close_fds=True,
        )
    else:
        with open(os.devnull, "wb") as devnull:
            subprocess.Popen(
                cmd,
                shell=True,
                stdin=devnull,
                stdout=devnull,
                stderr=devnull,
                close_fds=True,
            )
    set_active_cam(cam)
    return cmd


def read_ecm_info(path="/tmp/ecm.info"):
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return ""


def _get_screen_width():
    try:
        return getDesktop(0).size().width()
    except Exception:
        return 1280


def _connect_timer(timer, callback):
    if timer is None:
        return
    if hasattr(timer, "callback"):
        try:
            timer.callback.append(callback)
            return
        except Exception:
            pass
    if hasattr(timer, "timeout"):
        if hasattr(timer.timeout, "callback"):
            try:
                timer.timeout.callback.append(callback)
                return
            except Exception:
                pass
        if hasattr(timer.timeout, "connect"):
            timer.timeout.connect(callback)


def _retune_current_service(session):
    nav = getattr(session, "nav", None)
    if nav is None:
        return
    try:
        service = nav.getCurrentlyPlayingServiceReference()
        if service:
            nav.stopService()
            nav.playService(service)
    except Exception:
        pass


retune_current_service = _retune_current_service


_IMAGE_SCRIPT_DIRS = (
    "/etc/init.d",
    "/usr/camscript",
    "/usr/emu_scripts",
    "/usr/script/cam",
    "/usr/script",
)


def _find_image_cam_script(cam_name):
    low_target = str(cam_name or "").lower()
    if not low_target:
        return None
    for sdir in _IMAGE_SCRIPT_DIRS:
        if not os.path.isdir(sdir):
            continue
        try:
            entries = sorted(os.listdir(sdir))
        except Exception:
            continue
        for entry in entries:
            low_entry = entry.lower()
            if "none" in low_entry:
                continue
            full_path = os.path.join(sdir, entry)
            if not os.path.isfile(full_path):
                continue
            if low_target in low_entry:
                return full_path
    return None


def auto_restart_emu(component="all", updated_files=None, force=False):
    if not force and not is_auto_restart_enabled():
        return {"restarted": False, "cam": None, "reason": "disabled"}

    if is_emu_manager_enabled():
        cdir = get_cam_dir()
        avail = list_available_cams(cdir)
        running = get_running_cams(avail)
        actcam = get_active_cam()
        target_cam = None

        if component == "css":
            for cam in running:
                if "oscam" in cam.lower():
                    target_cam = cam
                    break
            if not target_cam and actcam and actcam != "none" and "oscam" in actcam.lower():
                if os.path.isfile(os.path.join(cdir, actcam)):
                    target_cam = actcam
            if not target_cam:
                return {"restarted": False, "cam": None, "reason": "OSCam not active"}
        elif component == "bin":
            updated_set = set(updated_files or [])
            for cam in running:
                if cam in updated_set:
                    target_cam = cam
                    break
            if not target_cam and running:
                target_cam = running[0]
            if not target_cam and actcam and actcam != "none" and os.path.isfile(os.path.join(cdir, actcam)):
                target_cam = actcam
        else:
            if running:
                target_cam = running[0]
            elif actcam and actcam != "none" and os.path.isfile(os.path.join(cdir, actcam)):
                target_cam = actcam

        if not target_cam:
            return {"restarted": False, "cam": None, "reason": "No active SoftCam"}
        start_cam(target_cam, camdir=cdir)
        return {"restarted": True, "cam": target_cam, "mode": "emu_manager"}

    # Image-managed mode
    softcam_link = "/etc/init.d/softcam"
    if os.path.exists(softcam_link):
        try:
            resolved = os.path.realpath(softcam_link)
        except Exception:
            resolved = softcam_link
        base = os.path.basename(resolved)
        if base.lower() != "softcam.none":
            cam_label = base[8:] if base.lower().startswith("softcam.") else base
            if component == "css" and "oscam" not in cam_label.lower():
                return {"restarted": False, "cam": None, "reason": "Active cam is not OSCam"}
            ret = subprocess.call('"%s" restart >/dev/null 2>&1' % softcam_link, shell=True)
            if ret == 0:
                return {"restarted": True, "cam": cam_label, "mode": "init_script"}

    entries = _iter_proc_entries()
    proc_tokens = ("oscam",) if component == "css" else KNOWN_CAM_PROCS
    for comm, argv0 in entries:
        candidate = (argv0 or comm or "").strip()
        low = candidate.lower()
        for tok in proc_tokens:
            if tok in low:
                script_path = _find_image_cam_script(candidate) or _find_image_cam_script(tok)
                if script_path:
                    ret = subprocess.call('"%s" restart >/dev/null 2>&1' % script_path, shell=True)
                    if ret == 0:
                        return {"restarted": True, "cam": candidate, "mode": "image_script"}

    return {"restarted": False, "cam": None, "reason": "No active SoftCam detected"}


# -------------------------------------------------------------------
# Stylish Active / Inactive Cam Icon Generator (pure Python RGBA PNG)
# -------------------------------------------------------------------
_ICON_SPECS = (
    ("hd", 36, "actcam_hd.png", "defcam_hd.png"),
    ("fhd", 48, "actcam.png", "defcam.png"),
    ("wqhd", 64, "actcam_wqhd.png", "defcam_wqhd.png"),
)


def get_images_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "images")


def _encode_rgba_png(width, height, rows_rgba):
    raw = bytearray()
    for row in rows_rgba:
        raw.append(0)
        raw.extend(row)
    compressed = zlib.compress(bytes(raw), 6)

    def _chunk(ctype, data):
        body = ctype + data
        crc = struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        return struct.pack(">I", len(data)) + body + crc

    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png.extend(_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
    png.extend(_chunk(b"IDAT", compressed))
    png.extend(_chunk(b"IEND", b""))
    return bytes(png)


def _blend_rgb(bg, fg, alpha):
    inv = 1.0 - alpha
    return (
        bg[0] * inv + fg[0] * alpha,
        bg[1] * inv + fg[1] * alpha,
        bg[2] * inv + fg[2] * alpha,
    )


def _sample_cam_icon(u, v, active):
    pad = 0.08
    rad = 0.22
    hx = 0.5 - pad - rad
    hy = 0.5 - pad - rad
    dx = max(abs(u - 0.5) - hx, 0.0)
    dy = max(abs(v - 0.5) - hy, 0.0)
    sdf_box = math.hypot(dx, dy) - rad

    # Corner status dot (bottom-right)
    dot_x, dot_y = 0.77, 0.77
    dist_dot = math.hypot(u - dot_x, v - dot_y)

    if sdf_box > 0.06:
        if dist_dot > 0.135:
            return (0.0, 0.0, 0.0, 0.0)

    # Base badge pixel
    if sdf_box <= 0.0:
        if active:
            top_c = (15.0, 46.0, 32.0)
            bot_c = (22.0, 72.0, 46.0)
            rgb = _blend_rgb(top_c, bot_c, v)
            spot = max(0.0, 1.0 - math.hypot(u - 0.48, v - 0.46) / 0.48)
            rgb = _blend_rgb(rgb, (46.0, 139.0, 87.0), spot * 0.42)
            sheen = max(0.0, 1.0 - v / 0.40)
            rgb = _blend_rgb(rgb, (255.0, 255.0, 255.0), sheen * 0.10)
            if sdf_box >= -0.052:
                border_c = _blend_rgb((105.0, 240.0, 174.0), (67.0, 160.0, 71.0), v)
                rgb = _blend_rgb(rgb, border_c, 0.92)
        else:
            top_c = (28.0, 36.0, 48.0)
            bot_c = (20.0, 25.0, 34.0)
            rgb = _blend_rgb(top_c, bot_c, v)
            sheen = max(0.0, 1.0 - v / 0.36)
            rgb = _blend_rgb(rgb, (255.0, 255.0, 255.0), sheen * 0.06)
            if sdf_box >= -0.052:
                border_c = _blend_rgb((110.0, 126.0, 150.0), (68.0, 80.0, 98.0), v)
                rgb = _blend_rgb(rgb, border_c, 0.85)
        alpha = 1.0
    elif sdf_box <= 0.06 and active:
        glow = max(0.0, 1.0 - sdf_box / 0.06)
        rgb = (67.0, 210.0, 110.0)
        alpha = glow * glow * 0.30
    else:
        rgb = (0.0, 0.0, 0.0)
        alpha = 0.0

    # Power icon inside badge
    cx, cy = 0.47, 0.50
    ring_r = 0.21
    sw = 0.037
    gap_rad = 0.60

    du = u - cx
    dv = v - cy
    dist_c = math.hypot(du, dv)
    theta = abs(math.atan2(du, -dv))

    if theta >= gap_rad:
        dist_arc = abs(dist_c - ring_r)
    else:
        end_x = ring_r * math.sin(gap_rad)
        end_y = -ring_r * math.cos(gap_rad)
        dist_arc = math.hypot(abs(du) - end_x, dv - end_y)

    # Vertical stem from (cx, cy - 0.27) to (cx, cy - 0.02)
    stem_y_clamped = min(max(v, cy - 0.27), cy - 0.02)
    dist_stem = math.hypot(du, v - stem_y_clamped)
    dist_pwr = min(dist_arc, dist_stem)

    if active and dist_pwr < sw + 0.05 and sdf_box <= 0.0:
        halo = max(0.0, 1.0 - max(0.0, dist_pwr - sw) / 0.05)
        rgb = _blend_rgb(rgb, (105.0, 240.0, 174.0), halo * 0.32)

    if dist_pwr <= sw and sdf_box <= 0.0:
        pwr_col = (242.0, 255.0, 248.0) if active else (142.0, 156.0, 178.0)
        rgb = pwr_col
        alpha = max(alpha, 1.0)

    # Corner status dot overlay
    if dist_dot <= 0.135:
        cutout_c = (11.0, 22.0, 16.0) if active else (16.0, 21.0, 29.0)
        rgb = cutout_c
        alpha = 1.0
        if dist_dot <= 0.095:
            if active:
                dot_c = (0.0, 230.0, 118.0)
                if math.hypot(u - 0.745, v - 0.745) <= 0.032:
                    dot_c = (185.0, 246.0, 202.0)
            else:
                dot_c = (218.0, 58.0, 54.0)
                if math.hypot(u - 0.745, v - 0.745) <= 0.028:
                    dot_c = (244.0, 130.0, 126.0)
            rgb = dot_c

    return (rgb[0], rgb[1], rgb[2], alpha)


def render_cam_icon_png(size, active=True):
    rows = []
    sub = 4
    inv_samples = 1.0 / (sub * sub)
    for y in range(size):
        row = bytearray()
        for x in range(size):
            ar = ag = ab = aa = 0.0
            for sy in range(sub):
                v = (y + (sy + 0.5) / sub) / size
                for sx in range(sub):
                    u = (x + (sx + 0.5) / sub) / size
                    sr, sg, sb, sa = _sample_cam_icon(u, v, active)
                    ar += sr * sa
                    ag += sg * sa
                    ab += sb * sa
                    aa += sa
            aa *= inv_samples
            if aa > 1e-4:
                inv_a = 1.0 / (aa * sub * sub)
                r = max(0, min(255, int(round(ar * inv_a))))
                g = max(0, min(255, int(round(ag * inv_a))))
                b = max(0, min(255, int(round(ab * inv_a))))
                a = max(0, min(255, int(round(aa * 255.0))))
            else:
                r = g = b = a = 0
            row.extend([r, g, b, a])
        rows.append(row)
    return _encode_rgba_png(size, size, rows)


def ensure_cam_icons(force=False):
    img_dir = get_images_dir()
    if not os.path.isdir(img_dir):
        os.makedirs(img_dir)
    result = {}
    for res_key, size, act_name, def_name in _ICON_SPECS:
        act_path = os.path.join(img_dir, act_name)
        def_path = os.path.join(img_dir, def_name)
        if force or not os.path.isfile(act_path):
            with open(act_path, "wb") as f:
                f.write(render_cam_icon_png(size, active=True))
        if force or not os.path.isfile(def_path):
            with open(def_path, "wb") as f:
                f.write(render_cam_icon_png(size, active=False))
        result[res_key] = {"active": act_path, "inactive": def_path}
    return result


class EmuAutoStarter(object):
    def __init__(self):
        self.timer = None
        if eTimer is not None:
            self.timer = eTimer()
            _connect_timer(self.timer, self._on_timeout)

    def start(self):
        if self.timer is not None:
            self.timer.start(2000, True)
        else:
            self._on_timeout()

    def _on_timeout(self):
        if not is_emu_manager_enabled():
            return
        actcam = get_active_cam()
        if not actcam or actcam == "none":
            return
        cam_bin = os.path.join(get_cam_dir(), actcam)
        if not os.path.isfile(cam_bin):
            return

        def _worker():
            if is_any_known_cam_running(extra_cam=actcam):
                print("[EmuInstaller][EmuManager] SoftCam already running, skipping autostart.")
                return
            try:
                start_cam(actcam)
            except Exception as e:
                print("[EmuInstaller][EmuManager] Autostart failed: %s" % e)

        t = threading.Thread(target=_worker)
        t.daemon = True
        t.start()


def autostart_emu(reason, **kwargs):
    global _ENIGMA_STARTED, _AUTO_STARTER
    if not is_emu_manager_enabled():
        return
    actcam = get_active_cam()
    if not actcam or actcam == "none":
        return
    if reason == 0 and not _ENIGMA_STARTED:
        _ENIGMA_STARTED = True
        if _AUTO_STARTER is None:
            _AUTO_STARTER = EmuAutoStarter()
        _AUTO_STARTER.start()
    elif reason == 1:
        stop_cam(actcam)


def restart_active_emu(session, **kwargs):
    if not is_emu_manager_enabled():
        session.open(
            MessageBox,
            _("Emu Manager is currently disabled.\nEnable it in EmuInstaller -> OK -> Setup."),
            MessageBox.TYPE_INFO,
            timeout=5,
        )
        return
    actcam = get_active_cam()
    if not actcam or actcam == "none":
        session.open(
            MessageBox,
            _("No active SoftCam selected in Emu Manager."),
            MessageBox.TYPE_INFO,
            timeout=4,
        )
        return
    try:
        start_cam(actcam)
        _retune_current_service(session)
        session.open(
            MessageBox,
            _("Restarted %s") % actcam,
            MessageBox.TYPE_INFO,
            timeout=4,
        )
    except Exception as e:
        session.open(
            MessageBox,
            _("Failed to restart %s:\n%s") % (actcam, str(e)),
            MessageBox.TYPE_ERROR,
            timeout=5,
        )


# -------------------------------------------------------------------
# Emu Manager UI Screens
# -------------------------------------------------------------------
class EmuManagerScreen(Screen):
    skin_HD = """
    <screen name="EmuManagerScreen" position="center,center" size="800,530" title="Emu Manager" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="800,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="15,10" size="530,30" font="Regular;24" halign="left" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="mode_enabled" render="Label" position="545,10" size="240,30" font="Regular;18" foregroundColor="#92ef80" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="mode_disabled" render="Label" position="545,10" size="240,30" font="Regular;18" foregroundColor="#f5516d" halign="right" valign="center" transparent="1" zPosition="10" />
        <eLabel position="15,45" size="770,2" backgroundColor="{divider}" />
        <widget source="cam_list" render="Listbox" position="20,55" size="355,384" selectionPixmap="{sel_cam}" transparent="1" enableWrapAround="1" scrollbarMode="showOnDemand">
            <convert type="TemplatedMultiContent">
                {"template": [
                    MultiContentEntryPixmapAlphaBlend(pos=(6, 6), size=(36, 36), png=1),
                    MultiContentEntryText(pos=(52, 2), size=(285, 24), font=0, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=0, color=0x00dce6f0, color_sel=0x00ffffff),
                    MultiContentEntryText(pos=(52, 26), size=(285, 18), font=1, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=2, color=0x009eaec4, color_sel={title_int})
                ],
                "fonts": [gFont("Regular", 20), gFont("Regular", 14)],
                "itemHeight": 48}
            </convert>
        </widget>
        <eLabel position="390,55" size="2,380" backgroundColor="{divider}" />
        <widget source="status" render="Label" position="405,58" size="375,375" font="Regular;17" halign="left" valign="top" transparent="1" />
        <eLabel position="15,445" size="770,2" backgroundColor="{divider}" />
        <eLabel position="20,456" size="182,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="20,500" size="182,4" backgroundColor="#e53935" cornerRadius="2" zPosition="2" />
        <widget source="key_red" render="Label" position="20,456" size="182,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="212,456" size="182,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="212,500" size="182,4" backgroundColor="#43a047" cornerRadius="2" zPosition="2" />
        <widget source="key_green" render="Label" position="212,456" size="182,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="404,456" size="182,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="404,500" size="182,4" backgroundColor="#fdd835" cornerRadius="2" zPosition="2" />
        <widget source="key_yellow" render="Label" position="404,456" size="182,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="596,456" size="182,48" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="596,500" size="182,4" backgroundColor="#1e88e5" cornerRadius="2" zPosition="2" />
        <widget source="key_blue" render="Label" position="596,456" size="182,44" font="Regular;18" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_FHD = """
    <screen name="EmuManagerScreen" position="center,center" size="1200,740" title="Emu Manager" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1200,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="30,15" size="820,45" font="Regular;34" halign="left" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="mode_enabled" render="Label" position="850,20" size="320,40" font="Regular;22" foregroundColor="#92ef80" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="mode_disabled" render="Label" position="850,20" size="320,40" font="Regular;22" foregroundColor="#f5516d" halign="right" valign="center" transparent="1" zPosition="10" />
        <eLabel position="20,68" size="1160,2" backgroundColor="{divider}" />
        <widget source="cam_list" render="Listbox" position="30,85" size="535,528" selectionPixmap="{sel_cam}" transparent="1" enableWrapAround="1" scrollbarMode="showOnDemand">
            <convert type="TemplatedMultiContent">
                {"template": [
                    MultiContentEntryPixmapAlphaBlend(pos=(10, 9), size=(48, 48), png=1),
                    MultiContentEntryText(pos=(72, 6), size=(438, 32), font=0, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=0, color=0x00dce6f0, color_sel=0x00ffffff),
                    MultiContentEntryText(pos=(72, 38), size=(438, 22), font=1, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=2, color=0x009eaec4, color_sel={title_int})
                ],
                "fonts": [gFont("Regular", 26), gFont("Regular", 18)],
                "itemHeight": 66}
            </convert>
        </widget>
        <eLabel position="585,85" size="2,525" backgroundColor="{divider}" />
        <widget source="status" render="Label" position="605,85" size="565,525" font="Regular;22" halign="left" valign="top" transparent="1" />
        <eLabel position="20,625" size="1160,2" backgroundColor="{divider}" />
        <eLabel position="35,642" size="265,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="35,698" size="265,6" backgroundColor="#e53935" cornerRadius="3" zPosition="2" />
        <widget source="key_red" render="Label" position="35,642" size="265,56" font="Regular;24" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="322,642" size="265,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="322,698" size="265,6" backgroundColor="#43a047" cornerRadius="3" zPosition="2" />
        <widget source="key_green" render="Label" position="322,642" size="265,56" font="Regular;24" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="609,642" size="265,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="609,698" size="265,6" backgroundColor="#fdd835" cornerRadius="3" zPosition="2" />
        <widget source="key_yellow" render="Label" position="609,642" size="265,56" font="Regular;24" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="896,642" size="265,62" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="896,698" size="265,6" backgroundColor="#1e88e5" cornerRadius="3" zPosition="2" />
        <widget source="key_blue" render="Label" position="896,642" size="265,56" font="Regular;24" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """
    skin_WQHD = """
    <screen name="EmuManagerScreen" position="center,center" size="1600,1060" title="Emu Manager" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1600,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="40,20" size="1080,65" font="Regular;46" halign="left" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="mode_enabled" render="Label" position="1120,25" size="440,55" font="Regular;32" foregroundColor="#92ef80" halign="right" valign="center" transparent="1" zPosition="10" />
        <widget source="mode_disabled" render="Label" position="1120,25" size="440,55" font="Regular;32" foregroundColor="#f5516d" halign="right" valign="center" transparent="1" zPosition="10" />
        <eLabel position="30,100" size="1540,3" backgroundColor="{divider}" />
        <widget source="cam_list" render="Listbox" position="40,120" size="710,704" selectionPixmap="{sel_cam}" transparent="1" enableWrapAround="1" scrollbarMode="showOnDemand">
            <convert type="TemplatedMultiContent">
                {"template": [
                    MultiContentEntryPixmapAlphaBlend(pos=(12, 12), size=(64, 64), png=1),
                    MultiContentEntryText(pos=(92, 8), size=(586, 44), font=0, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=0, color=0x00dce6f0, color_sel=0x00ffffff),
                    MultiContentEntryText(pos=(92, 52), size=(586, 28), font=1, flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER, text=2, color=0x009eaec4, color_sel={title_int})
                ],
                "fonts": [gFont("Regular", 34), gFont("Regular", 24)],
                "itemHeight": 88}
            </convert>
        </widget>
        <eLabel position="780,120" size="3,740" backgroundColor="{divider}" />
        <widget source="status" render="Label" position="805,120" size="755,740" font="Regular;30" halign="left" valign="top" transparent="1" />
        <eLabel position="30,880" size="1540,3" backgroundColor="{divider}" />
        <eLabel position="45,905" size="355,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="45,985" size="355,8" backgroundColor="#e53935" cornerRadius="4" zPosition="2" />
        <widget source="key_red" render="Label" position="45,905" size="355,80" font="Regular;32" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="430,905" size="355,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="430,985" size="355,8" backgroundColor="#43a047" cornerRadius="4" zPosition="2" />
        <widget source="key_green" render="Label" position="430,905" size="355,80" font="Regular;32" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="815,905" size="355,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="815,985" size="355,8" backgroundColor="#fdd835" cornerRadius="4" zPosition="2" />
        <widget source="key_yellow" render="Label" position="815,905" size="355,80" font="Regular;32" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="1200,905" size="355,88" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="1200,985" size="355,8" backgroundColor="#1e88e5" cornerRadius="4" zPosition="2" />
        <widget source="key_blue" render="Label" position="1200,905" size="355,80" font="Regular;32" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
    </screen>
    """

    def __init__(self, session):
        width = _get_screen_width()
        if width >= 2560:
            res_key = "wqhd"
            sel_cam_size = (710, 88)
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_key = "fhd"
            sel_cam_size = (535, 66)
            raw_skin = self.skin_FHD
        else:
            res_key = "hd"
            sel_cam_size = (355, 48)
            raw_skin = self.skin_HD

        self._applied_theme = get_skin_theme()
        self.skin = apply_theme_to_skin(
            raw_skin, theme_key=self._applied_theme, sel_cam_size=sel_cam_size, res_mode=res_key
        )

        Screen.__init__(self, session)
        mgr_title = _("Emu Manager")
        self.setTitle(mgr_title)
        self.session = session

        self["TitleText"] = StaticText(mgr_title)
        self["mode_enabled"] = StaticText("")
        self["mode_disabled"] = StaticText("")
        self["status"] = StaticText("")
        self["key_red"] = StaticText(_("Stop"))
        self["key_green"] = StaticText(_("Start"))
        self["key_yellow"] = StaticText(_("Restart"))
        self["key_blue"] = StaticText(_("Setup"))

        self.actcam_png = None
        self.defcam_png = None
        try:
            icons = ensure_cam_icons()
            res_icons = icons.get(res_key, {})
            if LoadPixmap is not None:
                if res_icons.get("active"):
                    self.actcam_png = LoadPixmap(res_icons["active"])
                if res_icons.get("inactive"):
                    self.defcam_png = LoadPixmap(res_icons["inactive"])
        except Exception as e:
            print("[EmuInstaller][EmuManager] Icon load error: %s" % e)

        self["cam_list"] = List([])

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MenuActions"],
            {
                "cancel": self.close_screen,
                "ok": self.ok_action,
                "red": self.stop_action,
                "green": self.start_action,
                "yellow": self.restart_action,
                "blue": self.open_setup,
                "menu": self.open_setup,
            },
            -1,
        )

        self._busy = False
        self._action_done = False
        self._action_error = None
        self._action_msg = ""
        self._action_retune = False
        self._pending_enable_cam = None

        self._action_timer = None
        self._ecm_timer = None
        if eTimer is not None:
            self._action_timer = eTimer()
            _connect_timer(self._action_timer, self._poll_action)
            self._ecm_timer = eTimer()
            _connect_timer(self._ecm_timer, self._refresh_status_only)

        self.onLayoutFinish.append(self.refresh_all)
        if hasattr(self, "onClose"):
            self.onClose.append(self._cleanup_timers)

    def _cleanup_timers(self):
        for t in (self._action_timer, self._ecm_timer):
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass

    def close_screen(self):
        self._cleanup_timers()
        self.close()

    def refresh_all(self):
        ensure_manager_dirs()
        self._refresh_list()
        self._refresh_status_only()
        if self._ecm_timer is not None:
            self._ecm_timer.start(2000, False)

    def _refresh_list(self):
        cams = list_available_cams()
        running = set(get_running_cams(cams))
        actcam = get_active_cam()
        ordered = [c for c in cams if c in running] + [c for c in cams if c not in running]
        items = []
        for cam in ordered:
            if cam in running:
                items.append((cam, self.actcam_png, _("Active (Running)"), cam))
            elif cam == actcam:
                items.append((cam, self.defcam_png, _("Selected (Stopped)"), cam))
            else:
                items.append((cam, self.defcam_png, _("Inactive"), cam))
        if not items:
            items.append((
                _("(No binaries in %s)") % get_cam_dir(),
                None,
                _("Press GREEN in main menu to install"),
                None,
            ))
        self["cam_list"].setList(items)

    def _refresh_status_only(self):
        enabled = is_emu_manager_enabled()
        if enabled:
            self["mode_enabled"].text = u"● " + _("Manager: ENABLED")
            self["mode_disabled"].text = ""
        else:
            self["mode_enabled"].text = ""
            self["mode_disabled"].text = u"● " + _("Manager: DISABLED")

        if self._busy:
            return

        cams = list_available_cams()
        running = get_running_cams(cams)
        actcam = get_active_cam()
        ecm = read_ecm_info()

        mode_str = _("Self-managed (All images)") if enabled else _("Disabled (Image mode)")
        none_str = _("None")
        lines = [
            _("Mode:     %s") % mode_str,
            _("Bin Dir:  %s") % get_cam_dir(),
            _("Cfg Dir:  %s") % get_cam_config_dir(),
            _("Selected: %s") % (none_str if actcam == "none" else actcam),
            _("Running:  %s") % (", ".join(running) if running else none_str),
            "",
            _("ECM Info:"),
            ecm if ecm else _("(No active ECM info)"),
        ]
        self["status"].text = "\n".join(lines)

    def _selected_cam(self):
        try:
            cur = self["cam_list"].getCurrent()
        except Exception:
            cur = None
        if cur and len(cur) >= 4:
            return cur[3]
        return None

    def _run_async(self, busy_text, work_fn, retune=False):
        if self._busy:
            return
        self._busy = True
        self._action_done = False
        self._action_error = None
        self._action_msg = ""
        self._action_retune = retune
        self["status"].text = busy_text

        def _worker():
            try:
                self._action_msg = work_fn() or ""
            except Exception as e:
                self._action_error = str(e)
            self._action_done = True

        t = threading.Thread(target=_worker)
        t.daemon = True
        t.start()

        if self._action_timer is not None:
            self._action_timer.start(250, False)
        else:
            t.join()
            self._poll_action()

    def _poll_action(self):
        if not self._action_done:
            return
        if self._action_timer is not None:
            try:
                self._action_timer.stop()
            except Exception:
                pass
        self._busy = False
        if self._action_retune and not self._action_error:
            _retune_current_service(self.session)
        self._refresh_list()
        self._refresh_status_only()
        if self._action_error:
            self.session.open(
                MessageBox,
                _("Emu Manager error:\n%s") % self._action_error,
                MessageBox.TYPE_ERROR,
                timeout=5,
            )
        elif self._action_msg:
            self.session.open(
                MessageBox,
                self._action_msg,
                MessageBox.TYPE_INFO,
                timeout=3,
            )

    def _ensure_enabled_for_cam(self, cam):
        if is_emu_manager_enabled():
            return True
        self._pending_enable_cam = cam
        self.session.openWithCallback(
            self._on_enable_prompt,
            MessageBox,
            _(
                "Emu Manager is disabled.\n\n"
                "Enable self-managed Emu Manager and start %s?"
            ) % cam,
            MessageBox.TYPE_YESNO,
        )
        return False

    def _on_enable_prompt(self, confirmed):
        cam = self._pending_enable_cam
        self._pending_enable_cam = None
        if not confirmed or not cam:
            return
        set_emu_manager_enabled(True)
        self._start_cam_async(cam, restart=False)

    def _start_cam_async(self, cam, restart=False):
        busy_msg = (_("Restarting %s...") if restart else _("Starting %s...")) % cam
        done_msg = (_("Restarted %s successfully.") if restart else _("Started %s successfully.")) % cam
        self._run_async(
            busy_msg,
            lambda: (start_cam(cam), done_msg)[1],
            retune=True,
        )

    def start_action(self):
        cam = self._selected_cam()
        if not cam:
            self.session.open(
                MessageBox,
                _("No SoftCam binary available in %s.\nInstall binaries first (GREEN in main menu).") % get_cam_dir(),
                MessageBox.TYPE_INFO,
                timeout=4,
            )
            return
        if not self._ensure_enabled_for_cam(cam):
            return
        self._start_cam_async(cam, restart=False)

    def restart_action(self):
        cam = self._selected_cam()
        if not cam or cam not in get_running_cams([cam]):
            act = get_active_cam()
            if act and act != "none":
                cam = act
        if not cam:
            self.session.open(
                MessageBox,
                _("No SoftCam selected or running."),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return
        if not self._ensure_enabled_for_cam(cam):
            return
        self._start_cam_async(cam, restart=True)

    def stop_action(self):
        running = get_running_cams()
        cam = self._selected_cam()
        targets = set(running)
        if cam and cam in targets:
            targets = {cam}
        elif not targets:
            act = get_active_cam()
            if act and act != "none":
                targets = {act}

        if not targets:
            self.session.open(
                MessageBox,
                _("No running SoftCam to stop."),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return

        names_str = ", ".join(sorted(targets))

        def _do_stop():
            cdir = get_cam_dir()
            for t in targets:
                stop_cam(t, camdir=cdir)
            set_active_cam("none")
            return _("Stopped %s.") % names_str

        self._run_async(_("Stopping %s...") % names_str, _do_stop, retune=False)

    def ok_action(self):
        cam = self._selected_cam()
        if not cam:
            self.open_setup()
            return
        if cam in get_running_cams([cam]):
            self.restart_action()
        else:
            self.start_action()

    def open_setup(self):
        self.session.openWithCallback(self._on_setup_closed, EmuManagerSetupScreen)

    def _on_setup_closed(self, _=None):
        if get_skin_theme() != getattr(self, "_applied_theme", None):
            self._cleanup_timers()
            self.close("reload_theme")
            return
        self.refresh_all()


class EmuManagerSetupScreen(ConfigListScreen, Screen):
    skin_HD = """
    <screen name="EmuManagerSetupScreen" position="center,center" size="800,450" title="Plugin Settings" backgroundColor="{bg_main}">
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
    <screen name="EmuManagerSetupScreen" position="center,center" size="1200,630" title="Plugin Settings" backgroundColor="{bg_main}">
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
    <screen name="EmuManagerSetupScreen" position="center,center" size="1600,900" title="Plugin Settings" backgroundColor="{bg_main}">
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

    def __init__(self, session):
        width = _get_screen_width()
        if width >= 2560:
            res_key = "wqhd"
            sel_list_size = (1500, 70)
            raw_skin = self.skin_WQHD
        elif width >= 1920:
            res_key = "fhd"
            sel_list_size = (1120, 50)
            raw_skin = self.skin_FHD
        else:
            res_key = "hd"
            sel_list_size = (750, 40)
            raw_skin = self.skin_HD

        self.skin = apply_theme_to_skin(
            raw_skin, theme_key=get_skin_theme(), sel_list_size=sel_list_size, res_mode=res_key
        )

        Screen.__init__(self, session)
        settings_title = _("Plugin Settings")
        self.setTitle(settings_title)
        self.session = session

        self["TitleText"] = StaticText(settings_title)
        self["key_red"] = StaticText(_("Cancel"))
        self["key_green"] = StaticText(_("Save"))

        sub = _init_config()
        if sub is not None:
            if hasattr(sub.skin_theme, "setChoices"):
                try:
                    sub.skin_theme.setChoices(get_theme_choices(), default="cyan")
                except Exception:
                    pass
            elif hasattr(sub.skin_theme, "setSelectionList"):
                try:
                    sub.skin_theme.setSelectionList(get_theme_choices(), default="cyan")
                except Exception:
                    pass
        self.list = [
            getConfigListEntry(_("Skin color style"), sub.skin_theme),
            getConfigListEntry(_("Auto restart Emu after update"), sub.auto_restart_after_update),
            getConfigListEntry(_("Enable Emu Manager (self-managed)"), sub.emu_manager_enabled),
            getConfigListEntry(_("SoftCam binaries directory"), sub.camdir),
            getConfigListEntry(_("SoftCam config directory"), sub.camconfig),
            getConfigListEntry(_("Show 'Restart softcam' in extensions"), sub.restartext),
        ]
        ConfigListScreen.__init__(self, self.list, session)

        self["actions"] = ActionMap(
            ["ColorActions", "OkCancelActions"],
            {
                "red": self.cancel,
                "green": self.save,
                "cancel": self.cancel,
            },
            -2,
        )

    def cancel(self):
        sub = _init_config()
        if sub is not None:
            for item in (
                sub.skin_theme,
                sub.auto_restart_after_update,
                sub.emu_manager_enabled,
                sub.camdir,
                sub.camconfig,
                sub.restartext,
            ):
                try:
                    item.cancel()
                except Exception:
                    pass
        self.close()

    def save(self):
        sub = _init_config()
        if sub is not None:
            sub.camdir.value = _normalize_dir_path(sub.camdir.value, DEFAULT_CAM_DIR)
            sub.camconfig.value = _normalize_dir_path(sub.camconfig.value, DEFAULT_CAM_CONFIG)
            try:
                ensure_manager_dirs()
                ensure_all_selection_pixmaps(get_skin_theme())
            except Exception as e:
                self.session.open(
                    MessageBox,
                    _("Failed to create directory:\n%s") % str(e),
                    MessageBox.TYPE_ERROR,
                    timeout=5,
                )
                return
            save_manager_config()
        self.close()
