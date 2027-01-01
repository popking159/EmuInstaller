# -*- coding: utf-8 -*-
from __future__ import print_function

import binascii
from datetime import datetime
import json
import os
from string import hexdigits
import tempfile

from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.Sources.StaticText import StaticText
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import (  # type: ignore
    RT_HALIGN_CENTER,
    RT_HALIGN_LEFT,
    RT_VALIGN_CENTER,
    eListboxPythonMultiContent,
    gFont,
    getDesktop,
)

try:
    from enigma import eTimer  # type: ignore
except Exception:
    eTimer = None

try:
    from enigma import eDVBDB, iServiceInformation  # type: ignore
except Exception:
    eDVBDB = None
    iServiceInformation = None

try:
    from ServiceReference import ServiceReference
except Exception:
    ServiceReference = None

try:
    from . import _
except Exception:
    try:
        from __init__ import _  # type: ignore
    except Exception:
        def _(s):
            return s

try:
    from .theme import apply_theme_to_skin, get_theme_palette
except Exception:
    from theme import apply_theme_to_skin, get_theme_palette  # type: ignore

try:
    from .emu_manager import get_skin_theme
except Exception:
    from emu_manager import get_skin_theme  # type: ignore


BISS_CAID = 0x2600
MAX_BISS_HISTORY = 10
DEFAULT_BISS_HISTORY_FILE = "/etc/enigma2/EmuInstaller/biss_history.json"


# -------------------------------------------------------------------
# CRC32 / Hash / Key Normalization
# -------------------------------------------------------------------
def _build_crc32_table():
    table = []
    for i in range(256):
        c = i
        for _ in range(8):
            if c & 1:
                c = (c >> 1) ^ 0xEDB88320
            else:
                c >>= 1
        table.append(c)
    return tuple(table)


_CRC32_TABLE = _build_crc32_table()


def _crc32_biss(raw_bytes):
    value = BISS_CAID ^ 0xFFFFFFFF
    for ch in bytearray(raw_bytes):
        value = _CRC32_TABLE[(ch ^ value) & 0xFF] ^ (value >> 8)
    return (value ^ 0xFFFFFFFF) & 0xFFFFFFFF


def compute_biss_hash(sid, tsid, onid, namespace):
    ns = (int(namespace) & 0xFFFFFFFF) | 0xA0000000
    if (ns & 0xFFFF) == 0:
        data_hex = "%04X%04X%04X%08X" % (
            int(sid) & 0xFFFF,
            int(tsid) & 0xFFFF,
            int(onid) & 0xFFFF,
            ns,
        )
    else:
        data_hex = "%04X%08X" % (int(sid) & 0xFFFF, ns)
    return _crc32_biss(binascii.unhexlify(data_hex))


def format_orbital_pos(namespace):
    orbpos = (int(namespace) >> 16) & 0xFFFF
    if orbpos == 0xFFFF:
        return "C"
    if orbpos == 0xEEEE:
        return "T"
    if orbpos > 1800:
        orbpos = 3600 - orbpos
        hemi = "W"
    else:
        hemi = "E"
    return "%d.%d%s" % (orbpos // 10, orbpos % 10, hemi)


def clean_hex_key(raw_key):
    hex_set = set(hexdigits)
    return "".join(ch for ch in str(raw_key or "") if ch in hex_set).upper()


def expand_12_to_16_biss(key12):
    cleaned = clean_hex_key(key12)
    if len(cleaned) != 12:
        raise ValueError("Expected 12 hex digits")
    b0 = int(cleaned[0:2], 16)
    b1 = int(cleaned[2:4], 16)
    b2 = int(cleaned[4:6], 16)
    b3 = (b0 + b1 + b2) & 0xFF
    b4 = int(cleaned[6:8], 16)
    b5 = int(cleaned[8:10], 16)
    b6 = int(cleaned[10:12], 16)
    b7 = (b4 + b5 + b6) & 0xFF
    return "%s%02X%s%02X" % (cleaned[0:6], b3, cleaned[6:12], b7)


def normalize_biss_key(raw_key):
    cleaned = clean_hex_key(raw_key)
    if len(cleaned) == 16:
        return cleaned
    if len(cleaned) == 12:
        return expand_12_to_16_biss(cleaned)
    raise ValueError(
        _("Invalid BISS key length (%d). Enter 16 hex digits (or 12 without checksums).")
        % len(cleaned)
    )


def format_biss_key_grouped(key_hex):
    s = str(key_hex or "")
    if not s:
        return ""
    groups = [s[i : i + 2] for i in range(0, len(s), 2)]
    if len(groups) > 4:
        return " ".join(groups[:4]) + "   " + " ".join(groups[4:])
    return " ".join(groups)


# -------------------------------------------------------------------
# Channel Detection
# -------------------------------------------------------------------
def get_current_channel_biss_info(session):
    nav = getattr(session, "nav", None)
    if nav is None:
        return None
    try:
        ref = nav.getCurrentlyPlayingServiceReference()
    except Exception:
        ref = None
    if ref is None:
        return None

    try:
        service = nav.getCurrentService()
    except Exception:
        service = None
    info = service.info() if service else None

    caids = []
    if info is not None and iServiceInformation is not None:
        try:
            raw_caids = info.getInfoObject(iServiceInformation.sCAIDs)
            if raw_caids:
                caids = sorted(set(int(c) for c in raw_caids))
        except Exception:
            caids = []

    is_biss = BISS_CAID in caids
    if not is_biss and eDVBDB is not None:
        try:
            db = eDVBDB.getInstance()
            if db is not None and db.hasCAID(ref, BISS_CAID):
                is_biss = True
                if BISS_CAID not in caids:
                    caids.append(BISS_CAID)
                    caids.sort()
        except Exception:
            pass

    name = ""
    if info is not None:
        try:
            name = str(info.getName() or "").strip()
        except Exception:
            name = ""
    if not name and ServiceReference is not None:
        try:
            name = str(ServiceReference(ref).getServiceName() or "").strip()
        except Exception:
            name = ""
    if not name:
        name = _("Unknown Channel")

    try:
        sid = int(ref.getUnsignedData(1))
        tsid = int(ref.getUnsignedData(2))
        onid = int(ref.getUnsignedData(3))
        namespace = int(ref.getUnsignedData(4))
    except Exception:
        sid = tsid = onid = namespace = 0

    vpid = 0
    if info is not None and iServiceInformation is not None:
        try:
            raw_vpid = int(info.getInfo(iServiceInformation.sVideoPID))
            if raw_vpid >= 0:
                vpid = raw_vpid
        except Exception:
            vpid = 0

    orb = format_orbital_pos(namespace)
    biss_hash = compute_biss_hash(sid, tsid, onid, namespace)
    if orb in ("21.5E", "21.6E") and sid > 0 and vpid > 0:
        key_id = "%04X%04X" % (sid & 0xFFFF, vpid & 0xFFFF)
    else:
        key_id = "%08X" % biss_hash

    return {
        "name": name,
        "sid": sid,
        "tsid": tsid,
        "onid": onid,
        "namespace": namespace,
        "vpid": vpid,
        "orb": orb,
        "hash": biss_hash,
        "key_id": key_id,
        "alt_key_ids": ["%08X" % biss_hash]
        + (["%04X%04X" % (sid & 0xFFFF, vpid & 0xFFFF)] if (sid > 0 and vpid > 0) else []),
        "caids": caids,
        "is_biss": is_biss,
    }


# -------------------------------------------------------------------
# Persistent 10-Key History
# -------------------------------------------------------------------
def _atomic_write_text(filepath, text, mode=0o644):
    parent = os.path.dirname(filepath)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    fd, tmp_path = tempfile.mkstemp(prefix=".biss_tmp_", dir=parent or None)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        try:
            os.chmod(tmp_path, mode)
        except Exception:
            pass
        try:
            os.replace(tmp_path, filepath)
        except AttributeError:
            os.rename(tmp_path, filepath)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        raise


def load_biss_history(history_file=None):
    history_file = history_file or DEFAULT_BISS_HISTORY_FILE
    if not history_file or not os.path.isfile(history_file):
        return []
    try:
        with open(history_file, "r", encoding="utf-8", errors="ignore") as f:
            data = json.load(f)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        k = clean_hex_key(item.get("key", ""))
        if len(k) != 16 or k in seen:
            continue
        seen.add(k)
        out.append({
            "key": k,
            "channel": str(item.get("channel") or ""),
            "orb": str(item.get("orb") or ""),
            "key_id": str(item.get("key_id") or ""),
            "saved_at": str(item.get("saved_at") or ""),
        })
        if len(out) >= MAX_BISS_HISTORY:
            break
    return out


def save_biss_history_entry(
    key16,
    channel="",
    orb="",
    key_id="",
    history_file=None,
):
    history_file = history_file or DEFAULT_BISS_HISTORY_FILE
    norm = normalize_biss_key(key16)
    existing = load_biss_history(history_file)
    entry = {
        "key": norm,
        "channel": str(channel or ""),
        "orb": str(orb or ""),
        "key_id": str(key_id or ""),
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    filtered = [e for e in existing if e.get("key") != norm]
    updated = [entry] + filtered
    updated = updated[:MAX_BISS_HISTORY]
    _atomic_write_text(history_file, json.dumps(updated, indent=2, ensure_ascii=False) + "\n")
    return updated


def remove_biss_history_entry(index, history_file=None):
    history_file = history_file or DEFAULT_BISS_HISTORY_FILE
    existing = load_biss_history(history_file)
    if 0 <= index < len(existing):
        existing.pop(index)
        _atomic_write_text(history_file, json.dumps(existing, indent=2, ensure_ascii=False) + "\n")
    return existing


# -------------------------------------------------------------------
# SoftCam.Key Lookup & Atomic Update
# -------------------------------------------------------------------
def find_existing_biss_key(biss_info, softcam_paths):
    if not biss_info or not softcam_paths:
        return ""
    targets = []
    key_id = str(biss_info.get("key_id") or "").upper()
    if key_id:
        targets.append(key_id)
    for alt in biss_info.get("alt_key_ids") or []:
        up = str(alt).upper()
        if up and up not in targets:
            targets.append(up)

    for path in softcam_paths:
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.read().splitlines()
        except Exception:
            continue
        for target_id in targets:
            for line in lines:
                parts = line.strip().split()
                if len(parts) >= 4 and parts[0].upper() == "F" and parts[1].upper() == target_id:
                    cand = clean_hex_key(parts[3])
                    if len(cand) in (12, 16):
                        try:
                            return normalize_biss_key(cand)
                        except Exception:
                            return cand
    return ""


def write_biss_key_to_softcam(biss_info, key16, softcam_paths):
    norm_key = normalize_biss_key(key16)
    key_id = str(biss_info.get("key_id") or "").upper()
    if not key_id:
        raise ValueError("Missing BISS key identifier")

    channel_name = str(biss_info.get("name") or "Channel").replace("\n", " ").strip()
    orb = str(biss_info.get("orb") or "").strip()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    key_line = "F %s 00 %s ; %s (%s) %s" % (key_id, norm_key, channel_name, orb, stamp)

    updated_paths = []
    for path in (softcam_paths or []):
        if not path:
            continue
        existing_lines = []
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                existing_lines = f.read().splitlines()

        new_lines = []
        replaced = False
        for line in existing_lines:
            parts = line.strip().split()
            if len(parts) >= 4 and parts[0].upper() == "F" and parts[1].upper() == key_id:
                if not replaced:
                    new_lines.append(key_line)
                    replaced = True
                continue
            new_lines.append(line)

        if not replaced:
            new_lines.append(key_line)

        _atomic_write_text(path, "\n".join(new_lines) + "\n", mode=0o644)
        updated_paths.append(path)

    return {
        "key": norm_key,
        "key_id": key_id,
        "key_line": key_line,
        "paths": updated_paths,
    }


# -------------------------------------------------------------------
# Aglare-Style Dual-Pane 3D Lite Hex BISS Keyboard UI
# -------------------------------------------------------------------
BISS_KEY_ROWS = (
    ("1", "2", "3", "4", "5", "6"),
    ("7", "8", "9", "0", "A", "B"),
    ("C", "D", "E", "F", "LEFT", "RIGHT"),
    ("BACK", "CLEAR", "SAVED", "OK"),
)

_THEME_KEYCAP_ACCENTS = {
    "cyan": {"face": 0x0000838F, "bevel": 0x00004D55, "border": 0x0000E5FF},
    "gold": {"face": 0x00C67C00, "bevel": 0x007A4800, "border": 0x00FFD54F},
    "emerald": {"face": 0x001E8E4E, "bevel": 0x000F4F2B, "border": 0x0069F0AE},
    "purple": {"face": 0x007B2B91, "bevel": 0x00451552, "border": 0x00CE93D8},
    "crimson": {"face": 0x00C62828, "bevel": 0x00721212, "border": 0x00FF8A80},
}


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


def _has_type_rect():
    return hasattr(eListboxPythonMultiContent, "TYPE_RECT")


def _rect_entry(x, y, w, h, bg, border_col=None, border_w=0, radius=0):
    return (
        eListboxPythonMultiContent.TYPE_RECT,
        int(x),
        int(y),
        int(w),
        int(h),
        bg,
        bg,
        int(border_w),
        border_col,
        border_col,
        int(radius),
        15,
    )


def _tile_display_label(code):
    labels = {
        "LEFT": u"◀",
        "RIGHT": u"▶",
        "BACK": _("< Back"),
        "CLEAR": _("CLR"),
        "SAVED": _("HIST"),
        "OK": _("OK"),
    }
    return labels.get(code, code)


def _build_keycap_row(
    row_keys,
    row_idx,
    sel_row,
    sel_col,
    is_focused,
    theme_key,
    geom,
):
    res = [row_keys]
    norm_w = geom["norm_w"]
    wide_w = geom["wide_w"]
    h = geom["cell_h"]
    pad = geom["pad"]
    rad = geom["radius"]
    bw = geom["border_w"]
    accent_pal = _THEME_KEYCAP_ACCENTS.get(theme_key, _THEME_KEYCAP_ACCENTS["cyan"])
    use_rect = _has_type_rect()

    is_wide_row = len(row_keys) == 4
    w = wide_w if is_wide_row else norm_w
    x = 0

    for c_idx, code in enumerate(row_keys):
        selected = is_focused and (row_idx == sel_row) and (c_idx == sel_col)
        disp = _tile_display_label(code)
        font_idx = 1 if (len(disp) > 2 or is_wide_row) else 0

        if code == "OK":
            face = 0x0043A047 if selected else 0x001E5E24
            bevel = 0x001B5E20 if selected else 0x00103814
            border = 0x00A5D6A7 if selected else 0x002E7D32
            fg = 0x00FFFFFF
        elif code == "CLEAR":
            face = 0x00E53935 if selected else 0x006B1D1C
            bevel = 0x007F0000 if selected else 0x003E100F
            border = 0x00FFCDD2 if selected else 0x00B71C1C
            fg = 0x00FFFFFF
        elif code == "SAVED":
            face = 0x001E88E5 if selected else 0x00164370
            bevel = 0x000D47A1 if selected else 0x000C2540
            border = 0x0090CAF9 if selected else 0x001976D2
            fg = 0x00FFFFFF
        elif code in ("BACK", "LEFT", "RIGHT"):
            if selected:
                face = accent_pal["face"]
                bevel = accent_pal["bevel"]
                border = accent_pal["border"]
                fg = 0x00FFFFFF
            else:
                face = 0x002E3B4E
                bevel = 0x0018202B
                border = 0x003D4D63
                fg = 0x00FFFFFF
        else:
            if selected:
                face = accent_pal["face"]
                bevel = accent_pal["bevel"]
                border = accent_pal["border"]
                fg = 0x00FFFFFF
            else:
                face = 0x00222C38
                bevel = 0x00141A22
                border = 0x00314052
                fg = 0x00E0E8F0

        if use_rect:
            drop = geom["drop"]
            lip = geom["lip"]
            # Drop shadow layer
            res.append(
                _rect_entry(
                    x + pad + drop,
                    pad + lip,
                    w - 2 * pad - drop,
                    h - 2 * pad - drop,
                    0x00000000,
                    radius=rad,
                )
            )
            # Bottom 3D bevel lip
            res.append(
                _rect_entry(
                    x + pad,
                    pad + drop,
                    w - 2 * pad,
                    h - 2 * pad - drop,
                    bevel,
                    radius=rad,
                )
            )
            # Keycap top face + optional glow border when selected
            res.append(
                _rect_entry(
                    x + pad,
                    pad,
                    w - 2 * pad,
                    h - 2 * pad - lip,
                    face,
                    border_col=border if selected else None,
                    border_w=bw if selected else 0,
                    radius=rad,
                )
            )
            # Pure transparent text overlay — never masks the keycap behind it
            res.append(
                MultiContentEntryText(
                    pos=(x + pad, pad),
                    size=(w - 2 * pad, h - 2 * pad - lip),
                    font=font_idx,
                    flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
                    text=disp,
                    color=fg,
                    color_sel=fg,
                    backcolor=None,
                    backcolor_sel=None,
                )
            )
        else:
            res.append(
                MultiContentEntryText(
                    pos=(x + pad, pad),
                    size=(w - 2 * pad, h - 2 * pad),
                    font=font_idx,
                    flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
                    text=disp,
                    color=fg,
                    color_sel=fg,
                    backcolor=face,
                    backcolor_sel=face,
                    border_width=bw if selected else 1,
                    border_color=border,
                )
            )

        x += w

    return res


def _build_history_card(entry_dict, index, is_selected, is_focused, theme_key, geom):
    key_str = format_biss_key_grouped(entry_dict.get("key") or "")
    ch = (entry_dict.get("channel") or "").strip()
    orb = (entry_dict.get("orb") or "").strip()
    if ch and orb:
        sub_str = "%s (%s)" % (ch, orb)
    elif ch:
        sub_str = ch
    else:
        sub_str = entry_dict.get("key_id") or ""

    display_text = "%s  %s" % (key_str, sub_str) if sub_str else key_str
    w = geom["hist_w"]
    h = geom["hist_h"]
    pad = geom["hpad"]
    rad = geom["hrad"]
    badge_sz = geom["badge_sz"]
    badge_x = geom["badge_x"]
    badge_y = max(pad + 1, (h - badge_sz) // 2)
    text_x = geom["hist_text_x"]

    accent_pal = _THEME_KEYCAP_ACCENTS.get(theme_key, _THEME_KEYCAP_ACCENTS["cyan"])
    if is_selected and is_focused:
        bg = accent_pal["face"]
        border = accent_pal["border"]
        fg = 0x00FFFFFF
        badge_bg = 0x000D131A
        badge_fg = accent_pal["border"]
    elif is_selected:
        bg = 0x00242F3D
        border = 0x0037474F
        fg = 0x00E0E0E0
        badge_bg = 0x0018202A
        badge_fg = 0x0090A4AE
    else:
        bg = 0x0018202A
        border = 0x00222C38
        fg = 0x00B0BEC5
        badge_bg = 0x0010151C
        badge_fg = 0x00546E7A

    res = [entry_dict]
    if _has_type_rect():
        res.append(
            _rect_entry(
                pad,
                pad,
                w - 2 * pad,
                h - 2 * pad,
                bg,
                border_col=border if is_selected else None,
                border_w=2 if is_selected else 0,
                radius=rad,
            )
        )
        res.append(
            _rect_entry(
                badge_x,
                badge_y,
                badge_sz,
                badge_sz,
                badge_bg,
                radius=max(4, rad - 2),
            )
        )
        res.append(
            MultiContentEntryText(
                pos=(badge_x, badge_y),
                size=(badge_sz, badge_sz),
                font=1,
                flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
                text=str(index + 1),
                color=badge_fg,
                color_sel=badge_fg,
                backcolor=None,
                backcolor_sel=None,
            )
        )
        res.append(
            MultiContentEntryText(
                pos=(text_x, pad),
                size=(w - text_x - pad * 2, h - 2 * pad),
                font=0,
                flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text=display_text,
                color=fg,
                color_sel=fg,
                backcolor=None,
                backcolor_sel=None,
            )
        )
    else:
        res.append(
            MultiContentEntryText(
                pos=(badge_x, badge_y),
                size=(badge_sz, badge_sz),
                font=1,
                flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
                text=str(index + 1),
                color=badge_fg,
                color_sel=badge_fg,
                backcolor=badge_bg,
                backcolor_sel=badge_bg,
            )
        )
        res.append(
            MultiContentEntryText(
                pos=(text_x, pad),
                size=(w - text_x - pad * 2, h - 2 * pad),
                font=0,
                flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text=display_text,
                color=fg,
                color_sel=fg,
                backcolor=bg,
                backcolor_sel=bg,
                border_width=2 if is_selected else 0,
                border_color=border,
            )
        )
    return res


class BissKeyBoardScreen(Screen):
    skin_HD = """
    <screen name="BissKeyBoardScreen" position="center,center" size="1120,520" title="Add BISS Key" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1120,4" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="26,12" size="540,30" font="Regular;22" halign="left" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="length_label" render="Label" position="570,12" size="190,30" font="Regular;20" halign="right" valign="center" foregroundColor="{accent}" transparent="1" />
        <widget source="channel_info" render="Label" position="26,46" size="734,26" font="Regular;17" halign="left" valign="center" foregroundColor="#dce6f0" transparent="1" />
        <eLabel position="26,80" size="734,48" backgroundColor="#1A222C" cornerRadius="10" zPosition="1" />
        <eLabel position="26,80" size="734,48" borderWidth="2" borderColor="{divider}" cornerRadius="10" zPosition="2" />
        <widget source="key_display" render="Label" position="36,82" size="714,44" font="Regular;24" halign="center" valign="center" foregroundColor="#FFD54F" transparent="1" zPosition="3" />
        <widget name="grid" position="30,140" size="726,264" selectionDisabled="1" transparent="1" scrollbarMode="showNever" zPosition="4" />
        <eLabel position="26,418" size="176,42" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="26,456" size="176,4" backgroundColor="#e53935" cornerRadius="2" zPosition="2" />
        <widget source="key_red" render="Label" position="26,418" size="176,38" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="212,418" size="176,42" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="212,456" size="176,4" backgroundColor="#43a047" cornerRadius="2" zPosition="2" />
        <widget source="key_green" render="Label" position="212,418" size="176,38" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="398,418" size="176,42" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="398,456" size="176,4" backgroundColor="#fdd835" cornerRadius="2" zPosition="2" />
        <widget source="key_yellow" render="Label" position="398,418" size="176,38" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="584,418" size="176,42" backgroundColor="{pill_bg}" cornerRadius="6" zPosition="1" />
        <eLabel position="584,456" size="176,4" backgroundColor="#1e88e5" cornerRadius="2" zPosition="2" />
        <widget source="key_blue" render="Label" position="584,418" size="176,38" font="Regular;16" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <widget source="hint_label" render="Label" position="26,470" size="734,26" font="Regular;15" halign="center" valign="center" foregroundColor="#9eaec4" transparent="1" zPosition="3" />
        <eLabel position="776,46" size="318,450" backgroundColor="{bg_panel}" cornerRadius="14" zPosition="1" />
        <eLabel position="776,46" size="318,450" borderWidth="2" borderColor="{divider}" cornerRadius="14" zPosition="2" />
        <widget source="history_title" render="Label" position="790,54" size="290,28" font="Regular;18" halign="left" valign="center" foregroundColor="#FFD54F" transparent="1" zPosition="3" />
        <widget name="history_list" position="786,88" size="298,370" selectionDisabled="1" transparent="1" scrollbarMode="showNever" zPosition="4" />
        <widget source="history_empty" render="Label" position="790,190" size="290,80" font="Regular;16" halign="center" valign="center" foregroundColor="#607D8B" transparent="1" zPosition="4" />
        <widget source="history_hint" render="Label" position="790,464" size="290,24" font="Regular;14" halign="center" valign="center" foregroundColor="#9eaec4" transparent="1" zPosition="3" />
    </screen>
    """
    skin_FHD = """
    <screen name="BissKeyBoardScreen" position="center,center" size="1660,760" title="Add BISS Key" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="1660,5" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="40,18" size="800,44" font="Regular;34" halign="left" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="length_label" render="Label" position="840,18" size="290,44" font="Regular;28" halign="right" valign="center" foregroundColor="{accent}" transparent="1" />
        <widget source="channel_info" render="Label" position="40,68" size="1090,38" font="Regular;24" halign="left" valign="center" foregroundColor="#dce6f0" transparent="1" />
        <eLabel position="40,116" size="1090,72" backgroundColor="#1A222C" cornerRadius="14" zPosition="1" />
        <eLabel position="40,116" size="1090,72" borderWidth="2" borderColor="{divider}" cornerRadius="14" zPosition="2" />
        <widget source="key_display" render="Label" position="55,118" size="1060,68" font="Regular;36" halign="center" valign="center" foregroundColor="#FFD54F" transparent="1" zPosition="3" />
        <widget name="grid" position="45,204" size="1080,392" selectionDisabled="1" transparent="1" scrollbarMode="showNever" zPosition="4" />
        <eLabel position="40,618" size="258,60" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="40,672" size="258,6" backgroundColor="#e53935" cornerRadius="3" zPosition="2" />
        <widget source="key_red" render="Label" position="40,618" size="258,54" font="Regular;22" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="316,618" size="258,60" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="316,672" size="258,6" backgroundColor="#43a047" cornerRadius="3" zPosition="2" />
        <widget source="key_green" render="Label" position="316,618" size="258,54" font="Regular;22" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="592,618" size="258,60" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="592,672" size="258,6" backgroundColor="#fdd835" cornerRadius="3" zPosition="2" />
        <widget source="key_yellow" render="Label" position="592,618" size="258,54" font="Regular;22" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="868,618" size="258,60" backgroundColor="{pill_bg}" cornerRadius="8" zPosition="1" />
        <eLabel position="868,672" size="258,6" backgroundColor="#1e88e5" cornerRadius="3" zPosition="2" />
        <widget source="key_blue" render="Label" position="868,618" size="258,54" font="Regular;22" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <widget source="hint_label" render="Label" position="40,694" size="1090,36" font="Regular;20" halign="center" valign="center" foregroundColor="#9eaec4" transparent="1" zPosition="3" />
        <eLabel position="1150,68" size="470,664" backgroundColor="{bg_panel}" cornerRadius="20" zPosition="1" />
        <eLabel position="1150,68" size="470,664" borderWidth="2" borderColor="{divider}" cornerRadius="20" zPosition="2" />
        <widget source="history_title" render="Label" position="1170,82" size="430,40" font="Regular;26" halign="left" valign="center" foregroundColor="#FFD54F" transparent="1" zPosition="3" />
        <widget name="history_list" position="1165,130" size="440,550" selectionDisabled="1" transparent="1" scrollbarMode="showNever" zPosition="4" />
        <widget source="history_empty" render="Label" position="1170,290" size="430,120" font="Regular;22" halign="center" valign="center" foregroundColor="#607D8B" transparent="1" zPosition="4" />
        <widget source="history_hint" render="Label" position="1170,690" size="430,34" font="Regular;20" halign="center" valign="center" foregroundColor="#9eaec4" transparent="1" zPosition="3" />
    </screen>
    """
    skin_WQHD = """
    <screen name="BissKeyBoardScreen" position="center,center" size="2200,1000" title="Add BISS Key" backgroundColor="{bg_main}">
        <eLabel position="0,0" size="2200,7" backgroundColor="{accent}" zPosition="2" />
        <widget source="TitleText" render="Label" position="52,24" size="1060,58" font="Regular;45" halign="left" valign="center" foregroundColor="{title_color}" transparent="1" />
        <widget source="length_label" render="Label" position="1120,24" size="380,58" font="Regular;38" halign="right" valign="center" foregroundColor="{accent}" transparent="1" />
        <widget source="channel_info" render="Label" position="52,90" size="1448,50" font="Regular;32" halign="left" valign="center" foregroundColor="#dce6f0" transparent="1" />
        <eLabel position="52,154" size="1448,96" backgroundColor="#1A222C" cornerRadius="18" zPosition="1" />
        <eLabel position="52,154" size="1448,96" borderWidth="3" borderColor="{divider}" cornerRadius="18" zPosition="2" />
        <widget source="key_display" render="Label" position="72,158" size="1408,88" font="Regular;48" halign="center" valign="center" foregroundColor="#FFD54F" transparent="1" zPosition="3" />
        <widget name="grid" position="56,270" size="1440,520" selectionDisabled="1" transparent="1" scrollbarMode="showNever" zPosition="4" />
        <eLabel position="52,814" size="347,80" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="52,886" size="347,8" backgroundColor="#e53935" cornerRadius="4" zPosition="2" />
        <widget source="key_red" render="Label" position="52,814" size="347,72" font="Regular;30" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="419,814" size="347,80" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="419,886" size="347,8" backgroundColor="#43a047" cornerRadius="4" zPosition="2" />
        <widget source="key_green" render="Label" position="419,814" size="347,72" font="Regular;30" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="786,814" size="347,80" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="786,886" size="347,8" backgroundColor="#fdd835" cornerRadius="4" zPosition="2" />
        <widget source="key_yellow" render="Label" position="786,814" size="347,72" font="Regular;30" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <eLabel position="1153,814" size="347,80" backgroundColor="{pill_bg}" cornerRadius="11" zPosition="1" />
        <eLabel position="1153,886" size="347,8" backgroundColor="#1e88e5" cornerRadius="4" zPosition="2" />
        <widget source="key_blue" render="Label" position="1153,814" size="347,72" font="Regular;30" foregroundColor="#FFFFFF" halign="center" valign="center" transparent="1" zPosition="3" />
        <widget source="hint_label" render="Label" position="52,914" size="1448,48" font="Regular;27" halign="center" valign="center" foregroundColor="#9eaec4" transparent="1" zPosition="3" />
        <eLabel position="1530,90" size="624,872" backgroundColor="{bg_panel}" cornerRadius="26" zPosition="1" />
        <eLabel position="1530,90" size="624,872" borderWidth="3" borderColor="{divider}" cornerRadius="26" zPosition="2" />
        <widget source="history_title" render="Label" position="1554,108" size="576,54" font="Regular;35" halign="left" valign="center" foregroundColor="#FFD54F" transparent="1" zPosition="3" />
        <widget name="history_list" position="1546,172" size="592,730" selectionDisabled="1" transparent="1" scrollbarMode="showNever" zPosition="4" />
        <widget source="history_empty" render="Label" position="1554,390" size="576,160" font="Regular;30" halign="center" valign="center" foregroundColor="#607D8B" transparent="1" zPosition="4" />
        <widget source="history_hint" render="Label" position="1554,912" size="576,46" font="Regular;27" halign="center" valign="center" foregroundColor="#9eaec4" transparent="1" zPosition="3" />
    </screen>
    """

    def __init__(
        self,
        session,
        biss_info,
        initial_key="",
        choice_screen_cls=None,
        history_file=None,
    ):
        width = _get_screen_width()
        if width >= 2560:
            self._res_mode = "wqhd"
            raw_skin = self.skin_WQHD
            self._geom = {
                "norm_w": 240, "wide_w": 360, "cell_h": 130, "pad": 6,
                "drop": 3, "lip": 6, "radius": 14, "border_w": 3,
                "font_big": 46, "font_small": 34,
                "hist_w": 592, "hist_h": 73, "hpad": 3, "hrad": 12,
                "badge_sz": 48, "badge_x": 10, "hist_text_x": 68,
                "hfont": 24, "bfont": 24,
            }
        elif width >= 1920:
            self._res_mode = "fhd"
            raw_skin = self.skin_FHD
            self._geom = {
                "norm_w": 180, "wide_w": 270, "cell_h": 98, "pad": 4,
                "drop": 2, "lip": 4, "radius": 10, "border_w": 2,
                "font_big": 35, "font_small": 26,
                "hist_w": 440, "hist_h": 55, "hpad": 2, "hrad": 9,
                "badge_sz": 36, "badge_x": 8, "hist_text_x": 52,
                "hfont": 18, "bfont": 18,
            }
        else:
            self._res_mode = "hd"
            raw_skin = self.skin_HD
            self._geom = {
                "norm_w": 121, "wide_w": 181, "cell_h": 66, "pad": 3,
                "drop": 2, "lip": 3, "radius": 7, "border_w": 2,
                "font_big": 24, "font_small": 17,
                "hist_w": 298, "hist_h": 37, "hpad": 2, "hrad": 6,
                "badge_sz": 24, "badge_x": 5, "hist_text_x": 35,
                "hfont": 13, "bfont": 13,
            }

        self._theme_key = get_skin_theme()
        self._palette = get_theme_palette(self._theme_key)
        self.skin = apply_theme_to_skin(raw_skin, theme_key=self._theme_key, res_mode=self._res_mode)

        Screen.__init__(self, session)
        title_str = _("Add BISS Key")
        self.setTitle(title_str)

        self.biss_info = biss_info or {}
        self.choice_screen_cls = choice_screen_cls
        self.history_file = history_file or DEFAULT_BISS_HISTORY_FILE
        self.history = load_biss_history(self.history_file)
        self.history_index = 0
        self.focus_mode = "keyboard"

        self.chars = list(clean_hex_key(initial_key)[:16])
        self.cursor = len(self.chars)
        self.row = 0
        self.col = 0
        self.show_cursor = True
        self.cursor_timer = None

        self["TitleText"] = StaticText(title_str)
        self["length_label"] = StaticText("")
        self["channel_info"] = StaticText(self._build_channel_info_text())
        self["key_display"] = StaticText("")
        self["hint_label"] = StaticText("")
        self["key_red"] = StaticText("")
        self["key_green"] = StaticText("")
        self["key_yellow"] = StaticText("")
        self["key_blue"] = StaticText("")
        self["history_title"] = StaticText("")
        self["history_empty"] = StaticText("")
        self["history_hint"] = StaticText("")

        self["grid"] = MenuList([], enableWrapAround=False, content=eListboxPythonMultiContent)
        self["history_list"] = MenuList([], enableWrapAround=False, content=eListboxPythonMultiContent)

        action_map = {
            "ok": self.press_selected_key,
            "cancel": self.cancel,
            "red": self.cancel,
            "green": self.on_green_pressed,
            "yellow": self.on_yellow_pressed,
            "blue": self.on_blue_pressed,
            "left": self.nav_left,
            "right": self.nav_right,
            "up": self.nav_up,
            "down": self.nav_down,
            "previous": self.cursor_left,
            "next": self.cursor_right,
            "channelDown": self.toggle_focus_mode,
            "channelUp": self.toggle_focus_mode,
            "prevBouquet": self.toggle_focus_mode,
            "nextBouquet": self.toggle_focus_mode,
        }
        for d in range(10):
            action_map[str(d)] = (lambda digit=str(d): self.insert_char(digit))

        self["actions"] = ActionMap(
            [
                "OkCancelActions",
                "SetupActions",
                "ColorActions",
                "DirectionActions",
                "NumberActions",
                "ChannelSelectBaseActions",
                "MediaPlayerSeekActions",
            ],
            action_map,
            -2,
        )

        if eTimer is not None:
            self.cursor_timer = eTimer()
            _connect_timer(self.cursor_timer, self._blink_cursor)
            try:
                self.cursor_timer.start(500, False)
            except Exception:
                pass

        if hasattr(self, "onClose"):
            self.onClose.append(self._cleanup_timers)
        self.onLayoutFinish.append(self._on_layout_ready)

    def _cleanup_timers(self):
        if self.cursor_timer is not None:
            try:
                self.cursor_timer.stop()
            except Exception:
                pass
            self.cursor_timer = None

    def _blink_cursor(self):
        self.show_cursor = not self.show_cursor
        self._refresh_display()

    def _build_channel_info_text(self):
        name = self.biss_info.get("name") or _("Unknown Channel")
        orb = self.biss_info.get("orb") or "-"
        sid = self.biss_info.get("sid") or 0
        vpid = self.biss_info.get("vpid") or 0
        key_id = self.biss_info.get("key_id") or "-"
        return _("Channel: %s (%s)  |  SID: %04X  |  VPID: %04X  |  BISS ID: %s") % (
            name,
            orb,
            sid & 0xFFFF,
            vpid & 0xFFFF,
            key_id,
        )

    def _on_layout_ready(self):
        grid = self["grid"]
        if hasattr(grid, "l"):
            try:
                grid.l.setItemHeight(self._geom["cell_h"])
                grid.l.setFont(0, gFont("Regular", self._geom["font_big"]))
                grid.l.setFont(1, gFont("Regular", self._geom["font_small"]))
            except Exception:
                pass
        if hasattr(grid, "selectionEnabled"):
            try:
                grid.selectionEnabled(0)
            except Exception:
                pass

        hlist = self["history_list"]
        if hasattr(hlist, "l"):
            try:
                hlist.l.setItemHeight(self._geom["hist_h"])
                hlist.l.setFont(0, gFont("Regular", self._geom["hfont"]))
                hlist.l.setFont(1, gFont("Regular", self._geom["bfont"]))
            except Exception:
                pass
        if hasattr(hlist, "selectionEnabled"):
            try:
                hlist.selectionEnabled(0)
            except Exception:
                pass

        self._update_all_ui()

    def _update_all_ui(self):
        self._refresh_display()
        self._refresh_grid()
        self._refresh_history_list()
        self._update_action_legends()

    def _update_action_legends(self):
        if self.focus_mode == "history":
            self["key_red"].text = _("Cancel")
            self["key_green"].text = _("Restore")
            self["key_yellow"].text = _("Delete")
            self["key_blue"].text = _("Keys")
            self["hint_label"].text = _(
                "UP/DOWN: Select Key  |  OK/GREEN: Restore  |  YELLOW: Delete  |  LEFT: Keys"
            )
        else:
            self["key_red"].text = _("Cancel")
            self["key_green"].text = _("OK / Save")
            self["key_yellow"].text = _("Clear")
            self["key_blue"].text = _("Saved Keys")
            if self.history:
                self["hint_label"].text = _(
                    "Arrows: Navigate  |  RIGHT: Saved Keys  |  0-9: Digit  |  OK: Press Key"
                )
            else:
                self["hint_label"].text = _(
                    "Arrows: Navigate  |  0-9: Quick Digit  |  OK: Press Key  |  GREEN: Save"
                )

    def _refresh_display(self):
        self["length_label"].text = _("%d / 16 hex") % len(self.chars)
        cursor_ch = "|" if self.show_cursor else " "
        if not self.chars:
            self["key_display"].text = cursor_ch
            return
        tokens = []
        for idx, ch in enumerate(self.chars):
            if idx == self.cursor:
                tokens.append(cursor_ch)
            if idx > 0 and idx % 2 == 0:
                tokens.append("  " if idx % 8 == 0 else " ")
            tokens.append(ch)
        if self.cursor >= len(self.chars):
            tokens.append(cursor_ch)
        self["key_display"].text = "".join(tokens)

    def _refresh_grid(self):
        is_kbd_focused = self.focus_mode == "keyboard"
        rows = []
        for r_idx, row_keys in enumerate(BISS_KEY_ROWS):
            rows.append(
                _build_keycap_row(
                    row_keys,
                    r_idx,
                    self.row,
                    self.col,
                    is_kbd_focused,
                    self._theme_key,
                    self._geom,
                )
            )
        grid = self["grid"]
        if hasattr(grid, "setList"):
            try:
                grid.setList(rows)
            except Exception:
                pass
        elif hasattr(grid, "l"):
            try:
                grid.l.setList(rows)
            except Exception:
                grid.list = rows
        if hasattr(grid, "show"):
            try:
                grid.show()
            except Exception:
                pass

    def _refresh_history_list(self):
        self.history = load_biss_history(self.history_file)
        count = len(self.history)
        if count > 0 and self.history_index >= count:
            self.history_index = count - 1
        elif count == 0:
            self.history_index = 0
            if self.focus_mode == "history":
                self.focus_mode = "keyboard"

        self["history_title"].text = (
            _("Saved Keys (%d/10)") % count if count else _("Saved Keys (0/10)")
        )

        hlist = self["history_list"]
        if not self.history:
            self["history_empty"].text = _("No saved BISS keys yet.\nSave a key to store it here.")
            self["history_hint"].text = ""
            if hasattr(hlist, "setList"):
                try:
                    hlist.setList([])
                except Exception:
                    pass
            elif hasattr(hlist, "l"):
                try:
                    hlist.l.setList([])
                except Exception:
                    hlist.list = []
            return

        self["history_empty"].text = ""
        self["history_hint"].text = _("OK: Restore  |  YELLOW: Delete")
        is_hist_focused = self.focus_mode == "history"
        entries = [
            _build_history_card(
                item,
                idx,
                idx == self.history_index,
                is_hist_focused,
                self._theme_key,
                self._geom,
            )
            for idx, item in enumerate(self.history)
        ]
        if hasattr(hlist, "setList"):
            try:
                hlist.setList(entries)
            except Exception:
                pass
        elif hasattr(hlist, "l"):
            try:
                hlist.l.setList(entries)
            except Exception:
                hlist.list = entries
        if hasattr(hlist, "show"):
            try:
                hlist.show()
            except Exception:
                pass

    # ------- Navigation & Focus Mode -------
    def toggle_focus_mode(self):
        if not self.history:
            return
        self.focus_mode = "history" if self.focus_mode == "keyboard" else "keyboard"
        self._update_all_ui()

    def nav_left(self):
        if self.focus_mode == "history":
            self.focus_mode = "keyboard"
            self.col = len(BISS_KEY_ROWS[self.row]) - 1
            self._update_all_ui()
            return
        row_len = len(BISS_KEY_ROWS[self.row])
        self.col = (self.col - 1) % row_len
        self._refresh_grid()

    def nav_right(self):
        if self.focus_mode == "history":
            return
        row_len = len(BISS_KEY_ROWS[self.row])
        if self.col == row_len - 1 and self.history:
            self.focus_mode = "history"
            self._update_all_ui()
            return
        self.col = (self.col + 1) % row_len
        self._refresh_grid()

    def nav_up(self):
        if self.focus_mode == "history":
            if self.history:
                self.history_index = (self.history_index - 1) % len(self.history)
                self._refresh_history_list()
            return
        prev_len = len(BISS_KEY_ROWS[self.row])
        self.row = (self.row - 1) % len(BISS_KEY_ROWS)
        new_len = len(BISS_KEY_ROWS[self.row])
        if prev_len != new_len:
            self.col = min(new_len - 1, (self.col * new_len) // prev_len)
        self._refresh_grid()

    def nav_down(self):
        if self.focus_mode == "history":
            if self.history:
                self.history_index = (self.history_index + 1) % len(self.history)
                self._refresh_history_list()
            return
        prev_len = len(BISS_KEY_ROWS[self.row])
        self.row = (self.row + 1) % len(BISS_KEY_ROWS)
        new_len = len(BISS_KEY_ROWS[self.row])
        if prev_len != new_len:
            self.col = min(new_len - 1, (self.col * new_len) // prev_len)
        self._refresh_grid()

    # ------- Key Editing & Actions -------
    def insert_char(self, ch):
        ch_up = str(ch or "").upper()
        if ch_up not in "0123456789ABCDEF":
            return
        if self.focus_mode != "keyboard":
            self.focus_mode = "keyboard"
            self._update_all_ui()
        if len(self.chars) < 16:
            self.chars.insert(self.cursor, ch_up)
            self.cursor += 1
        elif self.cursor < 16:
            self.chars[self.cursor] = ch_up
            self.cursor += 1
        self.show_cursor = True
        self._refresh_display()

    def backspace(self):
        if self.cursor > 0 and self.chars:
            del self.chars[self.cursor - 1]
            self.cursor -= 1
            self.show_cursor = True
            self._refresh_display()

    def cursor_left(self):
        if self.cursor > 0:
            self.cursor -= 1
            self.show_cursor = True
            self._refresh_display()

    def cursor_right(self):
        if self.cursor < len(self.chars):
            self.cursor += 1
            self.show_cursor = True
            self._refresh_display()

    def clear_key(self):
        self.chars = []
        self.cursor = 0
        self.show_cursor = True
        self._refresh_display()

    def _restore_history_index(self, idx):
        if not self.history or not (0 <= idx < len(self.history)):
            return
        entry = self.history[idx]
        cleaned = clean_hex_key(entry.get("key") or "")[:16]
        if cleaned:
            self.chars = list(cleaned)
            self.cursor = len(self.chars)
            self.show_cursor = True
        self.focus_mode = "keyboard"
        self._update_all_ui()

    def press_selected_key(self):
        if self.focus_mode == "history":
            self._restore_history_index(self.history_index)
            return
        code = BISS_KEY_ROWS[self.row][self.col]
        if code == "BACK":
            self.backspace()
        elif code == "LEFT":
            self.cursor_left()
        elif code == "RIGHT":
            self.cursor_right()
        elif code == "CLEAR":
            self.clear_key()
        elif code == "SAVED":
            self.open_saved_keys()
        elif code == "OK":
            self.submit()
        else:
            self.insert_char(code)

    def open_saved_keys(self):
        self.history = load_biss_history(self.history_file)
        if not self.history:
            self.session.open(
                MessageBox,
                _("No saved BISS keys yet."),
                MessageBox.TYPE_INFO,
                timeout=3,
            )
            return
        self.focus_mode = "history"
        self._update_all_ui()

    def on_green_pressed(self):
        if self.focus_mode == "history":
            self._restore_history_index(self.history_index)
        else:
            self.submit()

    def on_yellow_pressed(self):
        if self.focus_mode == "history":
            if self.history and (0 <= self.history_index < len(self.history)):
                remove_biss_history_entry(self.history_index, self.history_file)
                self._update_all_ui()
        else:
            self.clear_key()

    def on_blue_pressed(self):
        if self.focus_mode == "history":
            self.focus_mode = "keyboard"
            self._update_all_ui()
        else:
            self.open_saved_keys()

    # ------- Submit / Cancel -------
    def submit(self):
        raw = "".join(self.chars)
        try:
            norm = normalize_biss_key(raw)
        except ValueError as e:
            self.session.open(
                MessageBox,
                str(e),
                MessageBox.TYPE_ERROR,
                timeout=4,
            )
            return
        self._cleanup_timers()
        self.close(norm)

    def cancel(self):
        self._cleanup_timers()
        self.close(None)
