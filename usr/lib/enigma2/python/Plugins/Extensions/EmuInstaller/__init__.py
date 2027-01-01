# -*- coding: utf-8 -*-
from __future__ import print_function

import gettext
import os

try:
    from Components.Language import language
except Exception:
    language = None

try:
    from Tools.Directories import resolveFilename, SCOPE_PLUGINS
except Exception:
    resolveFilename = None
    SCOPE_PLUGINS = None

PluginLanguageDomain = "EmuInstaller"
PluginLanguagePath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale")
_TRANSLATION = gettext.NullTranslations()


def _resolve_locale_dir():
    if os.path.isdir(PluginLanguagePath):
        return PluginLanguagePath
    if resolveFilename is not None and SCOPE_PLUGINS is not None:
        try:
            resolved = resolveFilename(SCOPE_PLUGINS, "Extensions/EmuInstaller/locale")
            if resolved:
                return resolved
        except Exception:
            pass
    return PluginLanguagePath


def _get_active_languages():
    raw = ""
    if language is not None:
        try:
            raw = language.getLanguage() or ""
        except Exception:
            raw = ""
    if not raw:
        raw = os.environ.get("LANGUAGE") or os.environ.get("LANG") or ""

    langs = []
    for part in str(raw).split(":"):
        clean = part.split(".", 1)[0].split("@", 1)[0].strip()
        if not clean or clean.lower() in ("c", "posix"):
            continue
        if clean not in langs:
            langs.append(clean)
        short = clean.split("_", 1)[0].split("-", 1)[0]
        if short and short not in langs:
            langs.append(short)
    return langs


def localeInit():
    global _TRANSLATION
    locale_dir = _resolve_locale_dir()
    langs = _get_active_languages()

    is_dreambox = os.path.exists("/usr/bin/apt-get")
    if langs and (is_dreambox or not os.environ.get("LANGUAGE")):
        os.environ["LANGUAGE"] = ":".join(langs)

    try:
        gettext.bindtextdomain(PluginLanguageDomain, locale_dir)
    except Exception:
        pass

    try:
        if langs:
            _TRANSLATION = gettext.translation(
                PluginLanguageDomain,
                localedir=locale_dir,
                languages=langs,
                fallback=True,
            )
        else:
            _TRANSLATION = gettext.NullTranslations()
    except Exception:
        _TRANSLATION = gettext.NullTranslations()


def _(txt):
    if not txt:
        return ""
    try:
        t = _TRANSLATION.gettext(txt)
        if t == txt:
            d = gettext.dgettext(PluginLanguageDomain, txt)
            if d and d != txt:
                t = d
            else:
                g = gettext.gettext(txt)
                if g and g != txt:
                    t = g
        return t
    except Exception:
        return txt


localeInit()
if language is not None:
    try:
        language.addCallback(localeInit)
    except Exception:
        pass
