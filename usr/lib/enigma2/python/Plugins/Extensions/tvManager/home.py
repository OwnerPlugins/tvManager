# -*- coding: utf-8 -*-
# tvManager 4: the screens in the vertical panel.
# The commands (backup, keys, updates...) are the ones of plugin.py; here is how
# they look, and the start and stop of the cams in the background.

import platform
import re
import time

from os.path import basename, exists, getmtime
from xml.dom import minidom

from enigma import eTimer

from Components.ActionMap import ActionMap, NumberActionMap
from Components.config import configfile
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Tools.Directories import SCOPE_PLUGINS, resolveFilename

from . import FILE_XML, NAME_PLUG, _, __version__, ftpxml, installer_url
from . import plugin as base
from .data import camproc, camsettings
from .data.camscripts import camscripts, label_for, resolve_cam_id
from .camwork import start_cam, stop_cam
from .data.GetEcmInfo import current_ecm_file
from .data.Utils import b64decoder
from .guide import pages, topics
from .panel import ERR, MUTED, OFF, OK, SIDE, UPDATES, WARN, XOFFSET, FormPanel, Notice, Panel, SubPanel
from .screens import tvManagerConsole, tvManagerServer, tvManagerStatus

OSCAMMANAGER = resolveFilename(SCOPE_PLUGINS, "Extensions/OscamManager")
REFRESH = 3000      # ms
ECM_OLD = 60        # seconds: later the file belongs to another channel
INFO_NAMES = {
    "oscam": "OSCam Info",
    "movicam": "OSCam Info",
    "doscam": "OSCam Info",
    "ncam": "NCam Info",
    "cccam": "CCcam Info"}


# the commands of plugin.py open this one
base.Console = tvManagerConsole


# ---------------------------------------------------------------------------
# work in the background: no screens here
# ---------------------------------------------------------------------------

def read_ecm(path=None, now=None):
    """({caid, provid, reader, ms}) of the channel on air, {} if there is none"""
    path = path or current_ecm_file()
    try:
        if (now or time.time()) - getmtime(path) > ECM_OLD:
            return {}
        with open(path, "r", errors="ignore") as f:
            lines = f.read().splitlines()
    except (IOError, OSError):
        return {}
    values = {}
    ms = None
    for row in lines:
        low = row.strip().lower()
        if low.startswith("cw"):
            continue
        name, separator, value = row.partition(":")
        if separator:
            values.setdefault(name.strip().lower(), value.strip())
        found = re.search(r"(\d+)\s*msec", low)
        if found:
            ms = int(found.group(1))
    found = re.match(r"\d+(\.\d+)?", values.get("ecm time")
                     or values.get("response time") or "")
    if found:
        ms = int(
            round(
                float(
                    found.group(0)) *
                1000)) if found.group(1) else int(
            found.group(0))

    def number(*names):
        for name in names:
            if values.get(name):
                return values[name].split(",")[0].replace(
                    "0x", "").replace("0X", "").upper()
        return ""
    return {"caid": number("caid"), "provid": number("prov", "provid", "provider"), "reader": values.get(
        "reader") or values.get("address") or values.get("source") or values.get("using") or "", "ms": ms}


def ecm_line(ecm):
    if not ecm:
        return _("No ECM (clear channel or cam not decoding)")
    ident = ":".join(x for x in (ecm["caid"], ecm["provid"]) if x)
    return "   ".join(x for x in ("ECM " + ident, ecm["reader"]) if x.strip())


# ---------------------------------------------------------------------------
# screens
# ---------------------------------------------------------------------------

class tvManagerHome(Panel, base.tvManager):
    KIND = "home"

    def __init__(self, session):
        self.setupSkin()
        Screen.__init__(self, session)
        self.setupPanel(
            NAME_PLUG + " " + __version__,
            _("Scanning and retrieval list softcam ..."))
        base._session = session
        self.session = session
        self._closing = False
        self.softcamslist = []
        self.namelist = []
        self.others = []
        self.running = {}
        self.kind = None
        self.changing = False
        self.firstTime = True
        self.curCam = base.read_current_cam()
        self.resource_monitor = base.ResourceMonitor()
        self.backup_manager = base.ConfigBackupManager()
        self.resource_monitor._get_cpu_usage()      # first sample
        self["description"] = Notice(self.toast)
        for i, text in enumerate(
                (_("ECM time"), "CPU", "RAM", _("running cams"))):
            self["l%d" % i].text = text
            self["v%d" % i].text = "-"
        self["NumberActions"] = NumberActionMap(
            ["NumberActions"], dict(
                (str(n), self.keyNumberGlobal) for n in range(10)))
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "EPGSelectActions", "MenuActions"], {
                "ok": self.keyOk,
                "cancel": self.keyCancel,
                "menu": self.openMenu,
                "info": self.CfgInfo,
                "red": lambda: self.press("red"),
                "green": lambda: self.press("green"),
                "yellow": lambda: self.press("yellow"),
                "blue": lambda: self.press("blue"),
            }, -1)
        self["list"].onSelectionChanged.append(self.updateKeys)
        self.refreshTimer = eTimer()
        self.refreshTimer.callback.append(self.tick)
        self.onClose.append(self._stopTimers)
        self.onShown.append(self.refresh)
        if UPDATES.value:
            self.onLayoutFinish.append(self.autoCheckUpdate)
        self.setHint(_("OK: start    MENU: backup, keys, settings    INFO"))

    def keyCancel(self):
        self.close()

    def _stopTimers(self):
        self._closing = True
        self.refreshTimer.stop()

    # --- the list ---

    def tick(self):
        if self.alive and self.execing:
            self.refresh()
        elif self.alive:
            self.refreshTimer.start(REFRESH, True)

    def refresh(self):
        if not self.alive:
            return
        self.refreshTimer.start(REFRESH, True)
        if not self.busy and not self.changing:
            self.busy = True
            self.background(self.load, self.loaded)

    def readScripts(self):
        self.refresh()

    def load(self):
        raw = base.read_raw_current_cam()
        cur = resolve_cam_id(raw)
        if raw and cur and raw != cur:
            base.save_active_cam(cur)   # written by an old version
        scripts = camscripts()
        mine, others = camproc.owners(cur, scripts)
        for proc in others:
            proc["image"] = camproc.image_cam(proc)
        return cur, scripts, mine, others, read_ecm()

    def loaded(self, data):
        self.busy = False
        if not self.changing:
            self.display(*data)

    def display(self, cur, scripts, mine, others, ecm):
        self.curCam = cur
        self.running = mine
        self.others = others
        rows = []
        for cam, name in scripts:
            row = {
                "id": cam,
                "t": name,
                "s": cam + ".sh",
                "dot": OFF,
                "data": cam,
                "ok": self.startSelected}
            place = 2
            if cam in mine:
                row.update(v=_("Active"), vc=OK, dot=OK)
                place = 0
            elif cam == cur:
                row.update(v=_("Not running"), vc=ERR, dot=ERR)
                place = 0
            rows.append((place, name.lower(), row))
        for proc in others:
            rows.append((1, proc["name"].lower(), {
                "id": "pid %s" % proc["exe"], "t": proc["name"], "s": proc["dir"] or proc["exe"],
                "v": _("Active (image)") if proc["image"] else _("Active (other)"),
                "vc": WARN, "dot": WARN, "ok": self.notMine}))
        rows.sort(key=lambda x: x[:2])
        self.setRows([x[2] for x in rows])
        self.softcamslist = scripts
        self.namelist = scripts
        self.numbers(mine, others, scripts, ecm)
        online = bool(mine)
        self["state"].text = _("running") if online else _("stopped")
        self.kind = None
        for proc in [mine[c]
                     for c in (cur,) if c in mine] + list(mine.values()) + others:
            if proc["key"] in INFO_NAMES:
                self.kind = proc["key"]
                break
        if not scripts and self.firstTime:
            self.setHint(_("No cam installed: press YELLOW to download one"))
        elif scripts:
            self.setHint(
                _("OK: start    MENU: backup, keys, settings    INFO"))
        self.firstTime = False
        self.updateKeys()

    def numbers(self, mine, others, scripts, ecm):
        for name, text in (
                ("sub", ecm_line(ecm)),
                ("v0", "%d ms" % ecm["ms"] if ecm.get("ms") is not None else "-"),
                ("v1", self.resource_monitor._get_cpu_usage().replace("...", "-")),
                ("v2", self.resource_monitor._get_memory_usage()),
                ("v3", "%d / %d" % (len(mine) + len(others), len(scripts) + len(others)))):
            if self[name].text != text:
                self[name].text = text

    def selected(self):
        row = self["list"].row()
        return row.get("data") if row else None

    def target(self):
        """the cam that RED stops: the one under the cursor if it is running"""
        cam = self.selected()
        return cam if cam in self.running else self.curCam

    def updateKeys(self):
        if not self.alive or "key_red" not in self:
            return
        cam = self.selected()
        stop = self.target()
        self.setKeys(
            (_("Stop"), self.stop) if stop else None,
            (_("Restart") if cam in self.running else _("Start"), self.startSelected) if cam else None,
            (_("Download"), self.download),
            (INFO_NAMES[self.kind], self.openInfo) if self.kind else None)

    # --- start and stop ---

    def notMine(self):
        self.toast(_("This cam is managed by the image, not by tvManager"))

    def startSelected(self):
        cam = self.selected()
        if cam:
            before = self.curCam
            self.change(
                lambda: start_cam(
                    cam,
                    before),
                _("Restarting %s...") %
                label_for(cam) if cam in self.running else _("Starting %s...") %
                label_for(cam),
                _("%s is running") %
                label_for(cam),
                _("%s did not start: look at its script and its configuration") %
                label_for(cam))

    def stop(self):
        cam = self.target()
        if cam:
            chosen = self.curCam
            self.change(
                lambda: stop_cam(
                    cam,
                    chosen),
                _("Stopping %s...") %
                label_for(cam),
                _("%s is stopped") %
                label_for(cam),
                _("%s is still running") %
                label_for(cam))

    def change(self, work, wait, good, bad):
        """the channel stops for a moment, so the new cam is asked again"""
        if self.changing:
            return
        self.changing = True
        session = self.session
        service = session.nav.getCurrentlyPlayingServiceReference()
        session.nav.stopService()
        self.toast(wait, 40)
        self["state"].text = _("please wait")

        def play():
            if service and not session.nav.getCurrentlyPlayingServiceReference():
                session.nav.playService(service)

        def done(success):
            self.changing = False
            self.refresh()
            self.toast(good if success else bad, 4 if success else 10)

        def safe():
            try:
                return work()
            except Exception as e:
                print("[tvManager] cam: %s" % e)
                return False
        self.background(safe, done, play)

    def action(self):
        self.startSelected()

    # --- other screens ---

    def openInfo(self):
        {"ncam": self.open_ncam_info, "cccam": self.open_cccam_info}.get(
            self.kind, self.open_oscam_info)()

    def open_oscam_info(self):
        self.session.open(tvManagerStatus, "oscam")

    def open_ncam_info(self):
        self.session.open(tvManagerStatus, "ncam")

    def open_cccam_info(self):
        from .cccam import tvManagerCCcam
        self.session.open(tvManagerCCcam)

    def openLines(self):
        from .lines import tvManagerLines
        self.session.open(tvManagerLines)

    def openServer(self):
        self.session.open(tvManagerServer)

    def openOscamManager(self):
        from Plugins.Extensions.OscamManager.plugin import main
        main(self.session)

    def CfgInfo(self):
        self.session.open(tvManagerInfo)

    def download(self):
        self.session.open(tvManagerGroups)

    def openMenu(self):
        backups = self.backup_manager.list_backups()
        entries = [
            ("system", "OSCam Info", "2", self.open_oscam_info),
            ("system", "NCam Info", "3", self.open_ncam_info),
            ("clients", "CCcam Info", "1", self.open_cccam_info),
            ("folder", _("Create backup"), "4", self.create_backup),
            ("template", _("Restore backup") + (" (%d)" % len(backups) if backups else ""), "5", self.show_restore_menu),
            ("rights", _("Update Softcam Keys"), "0", self.messagekd),
            ("rights", _("Update OSCam Tivusat codes"), "7", self.update_oscam_codes),
            ("services", _("Cam Download"), "", self.download),
            ("failban", _("Cleanup system"), "6", self.cleanup_system),
            ("power", _("Restart GUI"), "9", self.restart_gui),
            ("config", _("Settings"), "", self.openSettings),
            ("servers", _("My server and EMM"), "", self.openServer),
            ("servers", _("CCcam lines"), "", self.openLines),
        ]
        if exists(OSCAMMANAGER):
            entries.append(
                ("readers", "OscamManager", "", self.openOscamManager))
        entries += [
            ("guide", _("Guide"), "8", self.show_help),
            ("users", _("Information and updates"), "", self.CfgInfo),
        ]
        self.session.openWithCallback(self.menuClosed, tvManagerMenu, entries)

    def show_help(self):
        self.session.open(tvManagerGuide)

    def openSettings(self):
        self.session.openWithCallback(self.settingsClosed, tvManagerSettings)

    def settingsClosed(self, moved=None):
        if moved:
            self.close(True)        # opened again in the new place

    def menuClosed(self, function=None):
        if function:
            function()


class tvManagerMenu(SubPanel):
    ITEM = 50       # 16 entries without scrolling

    def __init__(self, session, entries):
        SubPanel.__init__(self, session, "Menu", NAME_PLUG + " " + __version__)
        self.entries = entries

    def start(self):
        self.setRows([
            {"icon": icon, "t": text, "v": number, "vc": MUTED, "ok": lambda f=function: self.close(f)}
            for icon, text, number, function in self.entries])
        self.setHint(_("The numbers work also in the main screen"))
        self.setKeys((_("Back"), self.close))


class tvManagerGroups(SubPanel):
    """groups of cams of the online list"""
    ITEM = 66

    def __init__(self, session):
        SubPanel.__init__(self, session, _("Cam Download"), "Levi45 Multicam")

    def start(self):
        self.keys(False)
        self.setHint(_("Getting the list, please wait ..."))
        self.background(lambda: base.http_get(b64decoder(ftpxml)), self.got)

    def keys(self, failed):
        self.setKeys(
            (_("Back"), self.close),
            (_("Local list"), self.local) if exists(FILE_XML) else None,
            (_("Try again"), self.start) if failed else None)

    def local(self):
        with open(FILE_XML, "r") as f:
            self.got((True, f.read()))

    def got(self, answer):
        good, data = answer
        if not good:
            self.keys(True)
            self.setHint(_("Try again later ...") + "  " + data[:60])
            return
        try:
            groups = read_groups(data)
        except Exception as e:
            print("[tvManager] list: %s" % e)
            self.keys(True)
            self.setHint(_("Error processing server addons data"))
            return
        self.setRows([
            {"id": name, "icon": "services", "t": name, "v": str(len(items)),
             "ok": lambda n=name, i=items: self.session.open(tvManagerPackages, n, i)}
            for name, items in groups])
        self.keys(False)
        self.setHint(_("Please select ..."))


def read_groups(data):
    """[(group, [(name, url)])], without the packages for DreamOS"""
    groups = []
    for group in minidom.parseString(data).getElementsByTagName("plugins"):
        name = str(group.getAttribute("cont"))
        if "deb" in name.lower():
            continue
        items = []
        for item in group.getElementsByTagName("plugin"):
            urls = item.getElementsByTagName("url")
            url = "".join(x.data for x in urls[0].childNodes) if urls else ""
            url = url.replace('"', "").strip()
            if url and not url.endswith(".deb"):
                items.append((str(item.getAttribute("name")), url))
        items.sort(key=lambda x: x[0].lower())
        groups.append((name, items))
    return groups


class tvManagerPackages(SubPanel):
    ITEM = 66

    def __init__(self, session, name, items):
        SubPanel.__init__(self, session, name, _("Select and Install"))
        self.items_ = items

    def start(self):
        self.setRows([
            {"id": url, "t": name, "ok": lambda n=name, u=url: self.install(n, u)}
            for name, url in self.items_])
        self.setHint(_("OK: download and install"))
        self.setKeys((_("Back"), self.close), None,
                     (_("Restart GUI"), self.restartGui))

    def install(self, name, url):
        def answered(answer):
            if answer:
                self.com = url
                self.dom = name
                base.GetipkTv.prombt(self)
        self.session.openWithCallback(
            answered, MessageBox, _("Install %s?") %
            name, MessageBox.TYPE_YESNO)

    def restartGui(self):
        base.GetipkTv.restart(self)

    def restartnow(self, answer=False):
        base.GetipkTv.restartnow(self, answer)


class tvManagerInfo(SubPanel):
    """this receiver, and the updates of the plugin"""

    def __init__(self, session):
        SubPanel.__init__(
            self,
            session,
            _("Information"),
            "tvManager %s by Lululla" %
            __version__)
        self.Update = False
        self.new_version = ""
        self.new_changelog = ""

    def start(self):
        self.updateKeys()
        self.background(self.load, self.display)
        self.background(
            lambda: base.http_get(
                b64decoder(installer_url)),
            self.gotVersion)
        self.setHint(_("Looking for updates..."))

    def updateKeys(self):
        self.setKeys(
            (_("Back"), self.close),
            # never an older version over a newer one
            (_("Reinstall"), self.reinstall) if self.new_version and not base.version_tuple(
                __version__) > base.version_tuple(self.new_version) else None,
            (_("Update"), self.update) if self.Update else None,
            (_("Guide"), lambda: self.session.open(tvManagerGuide)))

    def load(self):
        cam = base.read_current_cam()
        good, arch = base.safe_system_call(
            "opkg print-architecture | tail -n 1", 1, 5)
        good2, ssl = base.safe_system_call(
            "ls -1 /usr/lib/libssl.so* 2>/dev/null | tail -n 1", 1, 5)
        good3, disk = base.safe_system_call("df -h / | tail -n 1", 1, 5)

        def text(x):
            return (
                x.decode(
                    "utf-8",
                    "ignore") if isinstance(
                    x,
                    bytes) else x or "").strip()
        disk = text(disk).split() if good3 else []
        arch = text(arch).split() if good else []
        return [
            (_("Chosen cam"), label_for(cam) if cam else _("none")),
            (_("Image"), image_name()),
            (_("Receiver"), platform.node()),
            (_("Architecture"), " ".join([platform.machine()] + arch[1:2])),
            ("Python", platform.python_version()),
            ("OpenSSL", basename(text(ssl)) if good2 and text(ssl) else _("none")),
            (_("Free space"), "%s / %s" % (disk[3], disk[1]) if len(disk) > 4 else "-"),
            ("RAM", base.ResourceMonitor._get_memory_usage()),
        ]

    def display(self, rows):
        self.setRows([{"id": n, "t": name, "v": value}
                     for n, (name, value) in enumerate(rows)])

    def gotVersion(self, answer):
        good, data = answer
        if not good:
            self.setHint(_("GitHub cannot be reached"))
            return
        base.mark_update_checked()
        self.new_version, self.new_changelog = base.parse_installer(data)
        self.Update = base.version_tuple(
            __version__) < base.version_tuple(self.new_version)
        self.setHint(
            _("New version %s available") % self.new_version if self.Update
            else _("You have the latest version!"))
        self.updateKeys()

    def update(self):
        self.ask(
            _("New version %s is available.\n\nChangelog: %s \n\nInstall now?") %
            (self.new_version, self.new_changelog))

    def reinstall(self):
        self.ask(
            _("Install the version of GitHub (%s) again?") %
            (self.new_version or "?"))

    def ask(self, text):
        self.session.openWithCallback(
            self.answered,
            MessageBox,
            text,
            MessageBox.TYPE_YESNO,
            default=False)

    def answered(self, answer):
        if answer:
            self.session.open(
                base.Console,
                _("Upgrading..."),
                cmdlist=[
                    base.plugin_update_cmd()],
                closeOnSuccess=False)


def image_name():
    for path in ("/etc/issue", "/etc/image-version"):
        try:
            with open(path, "r") as f:
                text = re.sub(r"\\[a-z]", "", f.read()).strip()
        except (IOError, OSError):
            continue
        rows = [x.strip() for x in text.splitlines() if x.strip()]
        if rows:
            return rows[-1]
    return _("none")


class tvManagerGuide(SubPanel):
    ITEM = 66

    def __init__(self, session):
        SubPanel.__init__(
            self,
            session,
            _("Guide"),
            NAME_PLUG +
            " " +
            __version__)

    def start(self):
        self.setRows([
            {"id": n, "icon": "guide", "t": title, "ok": lambda n=n: self.session.open(tvManagerText, n)}
            for n, (title, text) in enumerate(topics())])
        self.setKeys((_("Back"), self.close))


class tvManagerText(SubPanel):
    KIND = "text"

    def __init__(self, session, topic=0):
        SubPanel.__init__(self, session, "", _("Guide"))
        self.topics = topics()
        self.topic = topic
        self.page = 0
        self.pages = [""]
        self["moves"] = ActionMap(["DirectionActions"], {
            "left": lambda: self.turn(-1),
            "right": lambda: self.turn(1),
            "up": lambda: self.move(-1),
            "down": lambda: self.move(1),
        }, -1)

    def start(self):
        self.setKeys((_("Back"), self.close))
        self.move(0)

    def move(self, step):
        self.topic = max(0, min(len(self.topics) - 1, self.topic + step))
        title, paragraphs = self.topics[self.topic]
        self["title"].text = title
        self.pages = pages(paragraphs)
        self.page = 0
        if self.topic == len(self.topics) - 1:
            self["qr"].show()
        else:
            self["qr"].hide()
        self.turn(0)

    def turn(self, step):
        self.page = max(0, min(len(self.pages) - 1, self.page + step))
        self["text"].setText(self.pages[self.page])
        many = len(self.pages) > 1
        self["state"].text = "%d / %d" % (self.page + 1,
                                          len(self.pages)) if many else ""
        self.setHint(_("left / right: page   up / down: topic")
                     if many else _("up / down: topic"))

    def keyOk(self):
        if self.page + 1 < len(self.pages):
            self.turn(1)
        else:
            self.close()


class tvManagerSettings(FormPanel, Screen):

    def __init__(self, session):
        self.setupSkin()
        Screen.__init__(self, session)
        self.session = session
        self.setupPanel(_("Settings"), NAME_PLUG + " " + __version__)
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
            "ok": self.keyOk,
            "cancel": self.keyExit,
            "red": self.keyExit,
            "green": self.save,
        }, -1)
        self.setupForm(session)
        self.before = SIDE.value, XOFFSET.value
        self.onLayoutFinish.append(self.start)

    def start(self):
        self.showFields()
        self.setHint(_("left / right: change    OK: keyboard"))
        self.setKeys((_("Cancel"), self.keyExit), (_("Save"), self.save))

    def fields(self):
        return [
            (_("Side of the panel"), SIDE),
            (_("Distance from the edge"), XOFFSET),
            (_("Look for updates when it opens"), UPDATES),
        ] + camsettings.fields("oscam", _) + camsettings.fields("ncam", _)

    def elements(self):
        """also the ones that are not shown now"""
        found = [SIDE, XOFFSET, UPDATES]
        for name in ("oscam", "ncam"):
            cfg = camsettings.settings_of(name)
            found += [cfg.userdatafromconf, cfg.ip, cfg.port,
                      cfg.username, cfg.password, cfg.intervall]
        return found

    def save(self):
        for item in self.elements():
            item.save()
        configfile.save()
        # the place of the panel is read when it opens
        self.close(self.before != (SIDE.value, XOFFSET.value))

    def keyExit(self):
        for item in self.elements():
            item.cancel()
        self.close()
