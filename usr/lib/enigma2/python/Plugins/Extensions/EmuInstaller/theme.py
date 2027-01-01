# -*- coding: utf-8 -*-
from __future__ import print_function

import os
import re
import struct
import zlib

try:
    from . import _
except Exception:
    try:
        from __init__ import _  # type: ignore
    except Exception:
        def _(s):
            return s

_DETECTED_DISTRO = None

THEME_ORDER = ("cyan", "gold", "emerald", "purple", "crimson")

# Keep theme names referenced for xgettext/AST extraction while keeping THEMES dict canonical
_THEME_LABEL_MARKERS = (
    _("Cyber Cyan"),
    _("Royal Gold"),
    _("Emerald Green"),
    _("Neon Purple"),
    _("Crimson Red"),
)

THEMES = {
    "cyan": {
        "name": "Cyber Cyan",
        "accent": "#00BCD4",
        "accent_rgb": (0, 188, 212),
        "title": "#00E5FF",
        "bg_main": "#0d131a",
        "bg_panel": "#141d27",
        "pill_bg": "#1a2430",
        "divider": "#233447",
    },
    "gold": {
        "name": "Royal Gold",
        "accent": "#FFC107",
        "accent_rgb": (255, 193, 7),
        "title": "#FFD54F",
        "bg_main": "#121116",
        "bg_panel": "#1c1a22",
        "pill_bg": "#24212b",
        "divider": "#3e3626",
    },
    "emerald": {
        "name": "Emerald Green",
        "accent": "#2ECC71",
        "accent_rgb": (46, 204, 113),
        "title": "#69F0AE",
        "bg_main": "#0c1511",
        "bg_panel": "#13221b",
        "pill_bg": "#192c23",
        "divider": "#224232",
    },
    "purple": {
        "name": "Neon Purple",
        "accent": "#AB47BC",
        "accent_rgb": (171, 71, 188),
        "title": "#CE93D8",
        "bg_main": "#130f1b",
        "bg_panel": "#1d1629",
        "pill_bg": "#251d34",
        "divider": "#3b2c52",
    },
    "crimson": {
        "name": "Crimson Red",
        "accent": "#E53935",
        "accent_rgb": (229, 57, 53),
        "title": "#FF6E6B",
        "bg_main": "#160f11",
        "bg_panel": "#221619",
        "pill_bg": "#2b1c20",
        "divider": "#47272d",
    },
}

SELECTION_SIZES = (
    (355, 48),
    (535, 66),
    (710, 88),
    (750, 40),
    (1120, 50),
    (1500, 70),
)


def get_theme_display_name(theme_key=None):
    return _(get_theme_palette(theme_key)["name"])


def get_theme_choices():
    return [(key, _(THEMES[key]["name"])) for key in THEME_ORDER]


def get_theme_palette(theme_key=None):
    key = str(theme_key or "cyan").strip().lower()
    if key not in THEMES:
        key = "cyan"
    return THEMES[key]


def get_themes_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "images", "themes")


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


def _parse_hex_rgb(hex_str):
    s = str(hex_str or "").lstrip("#")
    if len(s) != 6:
        return (20, 29, 39)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def render_selection_pixmap_png(width, height, theme_key="cyan"):
    palette = get_theme_palette(theme_key)
    ar, ag, ab = palette["accent_rgb"]
    pr, pg, pb = _parse_hex_rgb(palette["bg_panel"])

    strip_w = max(4, int(round(height * 0.10)))
    inner_w = max(0, width - strip_w - 1)

    accent_px = bytes((ar, ag, ab, 255))
    # Softly blended border stroke so top/bottom/right frame cleanly
    border_r = int(round(pr * 0.30 + ar * 0.70))
    border_g = int(round(pg * 0.30 + ag * 0.70))
    border_b = int(round(pb * 0.30 + ab * 0.70))
    border_px = bytes((border_r, border_g, border_b, 255))

    rows = []
    denom = float(max(1, height - 1))
    for y in range(height):
        if y == 0 or y == height - 1:
            row = (accent_px * strip_w) + (border_px * max(0, width - strip_w))
            rows.append(row)
            continue

        # Subtle vertical highlight gradient inside selected bar
        t = 1.0 - (y / denom)
        lift = int(round(t * 14.0))
        fill_r = max(0, min(255, int(round(18 + 0.16 * ar)) + lift))
        fill_g = max(0, min(255, int(round(18 + 0.16 * ag)) + lift))
        fill_b = max(0, min(255, int(round(18 + 0.16 * ab)) + lift))
        fill_px = bytes((fill_r, fill_g, fill_b, 255))

        row = (accent_px * strip_w) + (fill_px * inner_w)
        if width > strip_w:
            row += border_px
        rows.append(row)

    return _encode_rgba_png(width, height, rows)


def ensure_selection_pixmap(width, height, theme_key="cyan", force=False):
    key = str(theme_key or "cyan").strip().lower()
    if key not in THEMES:
        key = "cyan"
    out_dir = os.path.join(get_themes_dir(), key)
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    out_path = os.path.join(out_dir, "sel_%dx%d.png" % (int(width), int(height)))
    if force or not os.path.isfile(out_path):
        png_bytes = render_selection_pixmap_png(int(width), int(height), theme_key=key)
        with open(out_path, "wb") as f:
            f.write(png_bytes)
    return out_path


def ensure_all_selection_pixmaps(theme_key=None, force=False):
    keys = [theme_key] if theme_key else list(THEME_ORDER)
    generated = {}
    for key in keys:
        norm_key = str(key or "cyan").strip().lower()
        if norm_key not in THEMES:
            norm_key = "cyan"
        generated[norm_key] = {}
        for w, h in SELECTION_SIZES:
            generated[norm_key][(w, h)] = ensure_selection_pixmap(
                w, h, theme_key=norm_key, force=force
            )
    return generated


def _detect_image_distro():
    global _DETECTED_DISTRO
    if _DETECTED_DISTRO is not None:
        return _DETECTED_DISTRO

    distro = ""
    try:
        from Components.SystemInfo import BoxInfo
        for key in ("displaydistro", "distro", "image", "imagedistro"):
            val = BoxInfo.getItem(key)
            if val:
                distro = str(val).strip().lower()
                break
    except Exception:
        pass

    if not distro and os.path.exists("/etc/issue"):
        try:
            with open("/etc/issue", "r") as f:
                content = f.read().lower()
            for d in ("openbh", "openvix", "blackhole", "openatv", "egami", "openpli", "pure2", "openhdf", "teamblue", "openspa"):
                if d in content:
                    distro = d
                    break
        except Exception:
            pass

    if not distro and os.path.exists("/etc/image-version"):
        try:
            with open("/etc/image-version", "r") as f:
                for line in f:
                    low = line.lower()
                    if low.startswith("distro=") or low.startswith("image="):
                        distro = line.split("=", 1)[1].strip().lower()
                        break
        except Exception:
            pass

    if not distro and os.path.exists("/etc/os-release"):
        try:
            with open("/etc/os-release", "r") as f:
                for line in f:
                    low = line.lower()
                    if low.startswith("id=") or low.startswith("name="):
                        distro = line.split("=", 1)[1].strip().strip('"').lower()
                        break
        except Exception:
            pass

    if not distro:
        distro = "openatv"

    _DETECTED_DISTRO = distro
    return _DETECTED_DISTRO


def get_scrollbar_attributes(res_mode="fhd", theme_key="cyan"):
    palette = get_theme_palette(theme_key)
    color = palette["accent"]
    bg_color = palette["bg_panel"]

    if res_mode == "wqhd":
        width, radius = 14, 7
    elif res_mode == "hd":
        width, radius = 7, 3
    else:
        width, radius = 10, 5

    distro = _detect_image_distro()
    is_vix_or_bh = any(x in distro for x in ("openvix", "vix", "openbh", "blackhole"))

    ap = None
    has_radius = False
    has_fg_color = False
    has_slider_fg = False
    has_bg_color = False
    has_border_color = False
    has_slider_border = False
    has_border_w = False
    has_slider_border_w = False
    try:
        import skin
        ap = getattr(skin, "AttributeParser", None)
        if ap:
            has_radius = hasattr(ap, "scrollbarRadius")
            has_fg_color = hasattr(ap, "scrollbarForegroundColor")
            has_slider_fg = hasattr(ap, "scrollbarSliderForegroundColor")
            has_bg_color = hasattr(ap, "scrollbarBackgroundColor")
            has_border_color = hasattr(ap, "scrollbarBorderColor")
            has_slider_border = hasattr(ap, "scrollbarSliderBorderColor")
            has_border_w = hasattr(ap, "scrollbarBorderWidth")
            has_slider_border_w = hasattr(ap, "scrollbarSliderBorderWidth")
    except Exception:
        pass

    if is_vix_or_bh or (ap and not has_radius and has_slider_fg):
        return (
            'scrollbarMode="showOnDemand" '
            'scrollbarWidth="%d" '
            'scrollbarSliderForegroundColor="%s" '
            'scrollbarSliderBorderColor="%s" '
            'scrollbarSliderBorderWidth="1"'
        ) % (width, color, color)

    attrs = [
        'scrollbarMode="showOnDemand"',
        'scrollbarWidth="%d"' % width,
    ]
    if has_radius or ap is None:
        attrs.append('scrollbarRadius="%d"' % radius)
    if has_fg_color or ap is None:
        attrs.append('scrollbarForegroundColor="%s"' % color)
    elif has_slider_fg:
        attrs.append('scrollbarSliderForegroundColor="%s"' % color)
    if has_bg_color or ap is None:
        attrs.append('scrollbarBackgroundColor="%s"' % bg_color)
    if has_border_color or ap is None:
        attrs.append('scrollbarBorderColor="%s"' % color)
    elif has_slider_border:
        attrs.append('scrollbarSliderBorderColor="%s"' % color)
    if has_border_w or ap is None:
        attrs.append('scrollbarBorderWidth="1"')
    elif has_slider_border_w:
        attrs.append('scrollbarSliderBorderWidth="1"')

    return " ".join(attrs)


def _adapt_config_widget_fonts(xml_content):
    if not xml_content:
        return xml_content

    ap = None
    has_value_font = False
    has_second_font = False
    has_entry_font = False
    try:
        import skin
        ap = getattr(skin, "AttributeParser", None)
        if ap:
            has_value_font = hasattr(ap, "valueFont")
            has_second_font = hasattr(ap, "secondfont")
            has_entry_font = hasattr(ap, "entryFont")
    except Exception:
        pass

    def _rewrite(m):
        tag_str = m.group(0)
        font_m = re.search(r'\bfont=(["\'])([^"\']+)\1', tag_str)
        if not font_m:
            return tag_str
        f_val = font_m.group(2)

        if ap is not None and not has_value_font:
            if has_second_font and "secondfont=" not in tag_str:
                tag_str = re.sub(
                    r'\bvalueFont=(["\'])([^"\']+)\1',
                    r'secondfont=\1\2\1',
                    tag_str,
                )
            else:
                tag_str = re.sub(r'\s*\bvalueFont=(["\'])([^"\']+)\1', "", tag_str)

        if (has_entry_font or ap is None) and "entryFont=" not in tag_str:
            tag_str = tag_str.replace(
                font_m.group(0),
                font_m.group(0) + ' entryFont="%s"' % f_val,
                1,
            )
        return tag_str

    return re.sub(r'<widget\b[^>]*\bname=["\']config["\'][^>]*>', _rewrite, xml_content)


def apply_theme_to_skin(skin_xml, theme_key="cyan", sel_cam_size=None, sel_list_size=None, res_mode="fhd"):
    palette = get_theme_palette(theme_key)
    accent_int = "0x00" + palette["accent"].lstrip("#")
    title_int = "0x00" + palette["title"].lstrip("#")
    rendered = (
        skin_xml
        .replace("{bg_main}", palette["bg_main"])
        .replace("{bg_panel}", palette["bg_panel"])
        .replace("{pill_bg}", palette["pill_bg"])
        .replace("{divider}", palette["divider"])
        .replace("{accent}", palette["accent"])
        .replace("{title_color}", palette["title"])
        .replace("{theme_name}", get_theme_display_name(theme_key))
        .replace("{accent_int}", accent_int)
        .replace("{title_int}", title_int)
    )
    if sel_cam_size is not None:
        sel_cam_path = ensure_selection_pixmap(
            sel_cam_size[0], sel_cam_size[1], theme_key=theme_key
        )
        rendered = rendered.replace("{sel_cam}", sel_cam_path)
    if sel_list_size is not None:
        sel_list_path = ensure_selection_pixmap(
            sel_list_size[0], sel_list_size[1], theme_key=theme_key
        )
        rendered = rendered.replace("{sel_list}", sel_list_path)

    sb_attr = get_scrollbar_attributes(res_mode=res_mode, theme_key=theme_key)
    rendered = rendered.replace("{scrollbar}", sb_attr)
    rendered = re.sub(
        r'scrollbarMode="showOnDemand"(?:\s+scrollbar[A-Za-z]+="[^"]*")*',
        sb_attr,
        rendered,
    )
    rendered = _adapt_config_widget_fonts(rendered)
    return rendered
