# -*- coding: utf-8 -*-
from __future__ import print_function

import json
import os
import re
import threading
import time

try:
    # Py3
    import urllib.request as urllib_request
except ImportError:
    # Py2
    import urllib2 as urllib_request  # type: ignore

try:
    import ssl
except ImportError:
    ssl = None

try:
    from twisted.internet import reactor  # type: ignore
except ImportError:
    reactor = None

try:
    from . import _
except Exception:
    try:
        from __init__ import _  # type: ignore
    except Exception:
        def _(s):
            return s

PLUGIN_NAME = "EmuInstaller"
PLUGIN_VERSION = "2.1.0"

UPDATE_JSON_URL = "https://raw.githubusercontent.com/popking159/EmuInstaller/main/update.json"
UPDATE_GITHUB_URL = "https://github.com/popking159/EmuInstaller/blob/main/update.json"
DEFAULT_INSTALLER_URL = "https://raw.githubusercontent.com/popking159/EmuInstaller/main/myinstaller.sh"
RELEASE_LATEST_URL = "https://github.com/popking159/EmuInstaller/releases/latest"
RELEASE_DOWNLOAD_URL = "https://github.com/popking159/EmuInstaller/releases/latest/download/enigma2-plugin-extensions-emuinstaller_all.ipk"

LATEST_UPDATE_INFO = None
LAST_CHECK_TIME = 0


def log_updater(msg):
    print("[EmuInstaller][Updater] %s" % str(msg))


def get_raw_update_url(url=None):
    target = url or UPDATE_GITHUB_URL
    if "github.com" in target and "/blob/" in target:
        return target.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    return target


def parse_version(v_str):
    if not v_str:
        return (0,)
    v_clean = str(v_str).lstrip("vV").strip()
    parts = []
    for num in re.findall(r"\d+", v_clean):
        try:
            parts.append(int(num))
        except ValueError:
            pass
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts) if parts else (0,)


def safe_call_from_thread(func, *args, **kwargs):
    if reactor and hasattr(reactor, "callFromThread"):
        reactor.callFromThread(func, *args, **kwargs)
    else:
        try:
            func(*args, **kwargs)
        except Exception as e:
            log_updater("Call from thread error: %s" % e)


def fetch_update_json(url=None):
    raw_url = get_raw_update_url(url)
    ctx = None
    if ssl:
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        except Exception:
            try:
                ctx = ssl._create_unverified_context()
            except Exception:
                pass

    req = urllib_request.Request(raw_url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache"
    })
    if ctx:
        resp = urllib_request.urlopen(req, timeout=10, context=ctx)
    else:
        resp = urllib_request.urlopen(req, timeout=10)

    raw_text = resp.read()
    if hasattr(raw_text, "decode"):
        raw_text = raw_text.decode("utf-8", "ignore")
    return json.loads(raw_text)


class OnlineUpdateMixin(object):
    """
    Online update checking and installation mixin for EmuInstaller.
    Checks remote update.json asynchronously and prompts the user to install
    if a newer version is detected.
    """

    def start_online_update_check(self, force=False, manual=False):
        now = time.time()
        if not force and not manual and LATEST_UPDATE_INFO and (now - LAST_CHECK_TIME < 600):
            self.update_info = LATEST_UPDATE_INFO
            return

        threading.Thread(
            target=self._check_online_update_worker,
            args=(manual,)
        ).start()

    def _check_online_update_worker(self, manual=False):
        global LAST_CHECK_TIME
        try:
            log_updater("Checking online update from: %s" % UPDATE_GITHUB_URL)
            data = fetch_update_json(UPDATE_GITHUB_URL)
            LAST_CHECK_TIME = time.time()
            safe_call_from_thread(self._handle_update_response, data, manual)
        except Exception as e:
            log_updater("Online update check error: %s" % e)
            safe_call_from_thread(self._handle_update_error, str(e), manual)

    def _handle_update_response(self, data, manual=False):
        global LATEST_UPDATE_INFO
        if not isinstance(data, dict):
            if manual:
                from Screens.MessageBox import MessageBox
                self.session.open(
                    MessageBox,
                    _("Invalid update response from server."),
                    MessageBox.TYPE_ERROR,
                    timeout=5
                )
            return

        remote_version = str(data.get("version", "")).strip()
        changelog = str(data.get("changelog", "")).strip()
        script_url = str(data.get("script_url", "")).strip()

        self.update_info = {
            "version": remote_version,
            "changelog": changelog,
            "script_url": script_url
        }
        LATEST_UPDATE_INFO = self.update_info

        if not remote_version:
            if manual:
                from Screens.MessageBox import MessageBox
                self.session.open(
                    MessageBox,
                    _("%s is up to date.") % PLUGIN_NAME,
                    MessageBox.TYPE_INFO,
                    timeout=5
                )
            return

        local_ver = parse_version(PLUGIN_VERSION)
        remote_ver = parse_version(remote_version)

        if remote_ver > local_ver:
            msg = _(
                "New update available for %s!\n\n"
                "• Current Version: %s\n"
                "• Latest Version:  v%s\n\n"
            ) % (PLUGIN_NAME, PLUGIN_VERSION, remote_version)
            if changelog:
                msg += _("What's New:\n%s\n\n") % changelog
            msg += _("Do you want to install this update now?")

            from Screens.MessageBox import MessageBox
            self.session.openWithCallback(
                self._on_update_prompt_answer,
                MessageBox,
                msg,
                MessageBox.TYPE_YESNO
            )
        else:
            if manual:
                from Screens.MessageBox import MessageBox
                msg = _("%s is up to date.\n\nCurrent Version: %s\nLatest Version:  %s") % (
                    PLUGIN_NAME, PLUGIN_VERSION, remote_version
                )
                self.session.open(
                    MessageBox, msg, MessageBox.TYPE_INFO, timeout=5)

    def _on_update_prompt_answer(self, confirmed):
        if confirmed:
            self._install_online_update()

    def _handle_update_error(self, err_msg, manual=False):
        if manual:
            from Screens.MessageBox import MessageBox
            self.session.open(
                MessageBox,
                _("Update check failed:\n%s") % err_msg,
                MessageBox.TYPE_ERROR,
                timeout=5
            )

    def _install_online_update(self):
        script_url = ""
        if hasattr(self, "update_info") and self.update_info:
            script_url = self.update_info.get("script_url") or ""
        if not script_url:
            script_url = DEFAULT_INSTALLER_URL

        cmd = "wget --no-check-certificate -qO - %s | /bin/sh" % script_url
        log_updater("Running online update: %s" % cmd)

        from Screens.MessageBox import MessageBox
        try:
            from Screens.Console import Console
            self.session.openWithCallback(
                self._on_update_finished,
                Console,
                title=_("Updating %s") % PLUGIN_NAME,
                cmdlist=[cmd],
                closeOnSuccess=False
            )
        except Exception as e:
            log_updater(
                "Screens.Console not available, running fallback: %s" % e)

            def _run():
                ret = os.system(cmd)

                def _done():
                    if ret == 0:
                        self.session.open(
                            MessageBox,
                            _("%s updated successfully!\nPlease restart Enigma2 (GUI).") % PLUGIN_NAME,
                            MessageBox.TYPE_INFO
                        )
                    else:
                        self.session.open(
                            MessageBox,
                            _("Update installation failed. Please check your internet connection."),
                            MessageBox.TYPE_ERROR
                        )

                safe_call_from_thread(_done)

            threading.Thread(target=_run).start()

    def _on_update_finished(self, *args, **kwargs):
        from Screens.MessageBox import MessageBox
        self.session.open(
            MessageBox,
            _("%s update finished!\nPlease restart Enigma2 (GUI) to apply changes.") % PLUGIN_NAME,
            MessageBox.TYPE_INFO,
            timeout=10
        )

    def show_update_info(self):
        from Screens.MessageBox import MessageBox
        if hasattr(self, "update_info") and self.update_info:
            remote_ver = self.update_info.get("version", "")
            if remote_ver and parse_version(remote_ver) > parse_version(PLUGIN_VERSION):
                ch = self.update_info.get("changelog", "")
                msg = _(
                    "Update Available: v%s (Current: %s)\n\n"
                ) % (remote_ver, PLUGIN_VERSION)
                if ch:
                    msg += _("What's New:\n%s\n\n") % ch
                msg += _("Do you want to install this update now?")
                self.session.openWithCallback(
                    self._on_update_prompt_answer,
                    MessageBox,
                    msg,
                    MessageBox.TYPE_YESNO
                )
                return

        info_text = _(
            "%s (v%s)\n\n"
            "Status: Up to date\n"
            "GitHub: %s"
        ) % (PLUGIN_NAME, PLUGIN_VERSION, UPDATE_GITHUB_URL)
        self.session.open(MessageBox, info_text, MessageBox.TYPE_INFO)
