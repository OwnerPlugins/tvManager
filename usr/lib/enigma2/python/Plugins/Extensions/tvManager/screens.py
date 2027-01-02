# -*- coding: utf-8 -*-
# Long texts and logs, commands, OSCam and NCam, own server.

import re

from os import chmod
from os.path import basename, dirname, exists
from shutil import copyfile

from enigma import eTimer, RT_HALIGN_LEFT, RT_VALIGN_CENTER

from Components.ActionMap import ActionMap
from Components.MultiContent import MultiContentEntryText
from Components.config import ConfigNumber, ConfigPassword, ConfigSelection, ConfigText, NoSave
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from . import _
from . import plugin as base
from .camwork import start_cam, stop_cam
from .data import camproc, camsettings
from .data.Console import Console
from .data.OScamStatus import CamApi, read_ecm_text
from .data.camscripts import camscripts, label_for
from .guide import wrap
from .panel import (
    DESIGNW, ERR, OFF, OK, ROWLINE, S, SELECTED, TEXT, WARN, WHITE,
    FormPanel, Panel, SubPanel)

LINE = 145      # characters of a line, on the safe side
GOOD = re.compile(r": (found|cache)|cardok", re.I)
BAD = re.compile(
    r"timeout|not found|rejected|error|fail|invalid|needinit",
    re.I)
ODD = re.compile(r"restart|disabled|warning|expired", re.I)
STATES = {"OK": OK, "CONNECTED": OK, "CARDOK": OK, "OFF": OFF, "ERROR": ERR,
          "NEEDINIT": WARN, "UNKNOWN": WARN, "N/A": OFF}


def line_color(text):
    for pattern, colour in ((GOOD, OK), (BAD, ERR), (ODD, WARN)):
        if pattern.search(text):
            return colour
    return TEXT


class tvManagerPage(SubPanel):
    """A text on the whole width.

    source: the text, or a function that reads it: it runs in a thread and
    returns (True, text) or (False, error). live: seconds, to read it again.
    """
    KIND = "page"

    def __init__(self, session, title, source, live=0, sub="", colours=False):
        SubPanel.__init__(self, session, title, sub)
        self.source = source
        self.live = live
        self.colours = colours
        self.paused = False
        self.filterText = ""
        self.text = ""
        self.liveTimer = eTimer()
        self.liveTimer.callback.append(self.read)
        self.onClose.append(self.liveTimer.stop)

    def start(self):
        self.updateKeys()
        if callable(self.source):
            self.setHint(_("Reading..."))
            self.read()
        else:
            self.text = self.source
            self.display()

    def updateKeys(self):
        self.setKeys(
            (_("Back"), self.close),
            (_("Resume") if self.paused else _("Pause"), self.pause) if self.live else None,
            (_("Show all") if self.filterText else _("Filter"), self.filter))

    def read(self):
        if self.live and not self.paused:
            self.liveTimer.start(self.live * 1000, True)
        if not self.busy and not self.paused:
            self.busy = True
            self.background(self.source, self.got)

    def got(self, answer):
        self.busy = False
        good, text = answer
        self.setHint("" if good else _("Error"))
        if good or not self.text:
            self.text = text
            self.display()

    def display(self):
        wanted = self.filterText.lower()
        rows = []
        for text in self.text.splitlines():
            if wanted in text.lower():
                colour = line_color(text) if self.colours else TEXT
                rows += [{"t": part, "c": colour}
                         for part in wrap(text.replace("\t", "    "), LINE)]
        listed = self["list"]
        end = self.live and (
            listed.rows is None or listed.getSelectionIndex() >= len(
                listed.list) - 1)
        listed.setRows(rows, self.build)
        if end and rows:
            listed.moveToIndex(len(rows) - 1)   # follows the new lines

    def build(self, r, scroll):
        width = DESIGNW - 88
        return [
            MultiContentEntryText(
                pos=(S(16), 0), size=(S(width - (46 if scroll else 26)), S(42) - 1), font=3,
                flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=r["t"], color=r["c"], color_sel=WHITE),
            MultiContentEntryText(
                pos=(0, S(42) - 1), size=(S(width), 1), font=2, text="",
                backcolor=ROWLINE, backcolor_sel=SELECTED)]

    def pause(self):
        self.paused = not self.paused
        self.updateKeys()
        if not self.paused:
            self.read()

    def filter(self):
        def typed(text):
            if text is not None:
                self.filterText = text.strip()
                self["list"].rows = None
                self.display()
                self.updateKeys()
        if self.filterText:
            typed("")
        else:
            self.session.openWithCallback(typed, VirtualKeyBoard, title=_(
                "Show only the lines with this text"), text="")


class tvManagerLog(tvManagerPage):
    """the log: the channel stays visible above"""
    KIND = "band"


class tvManagerConsole(Panel, Console):
    """a command and what it writes"""
    KIND = "console"

    def __init__(
            self,
            session,
            title="Console",
            cmdlist=None,
            finishedCallback=None,
            closeOnSuccess=False,
            showStartStopText=False,
            skin=None):
        Console.__init__(
            self,
            session,
            title,
            cmdlist,
            finishedCallback,
            closeOnSuccess,
            showStartStopText)
        self.setupSkin()
        text = self["text"]
        self.setupPanel(title.split("\n")[0])
        self["text"] = text
        self.setKeys((_("Cancel"), self.cancel), (_(
            "Hide"), self.toggleHideShow), None, (_("Restart GUI"), self.restartenigma))
        self.setHint(_("Please wait..."))

    def updateTitle(self):
        pass

    def runFinished(self, retval):
        Console.runFinished(self, retval)
        if self.alive and self.finished:
            self.setHint(_("Error: read the text")
                         if self.errorOcurred else _("Done"))
            self.setKeys((_("Exit"), self.cancel), None, None,
                         (_("Restart GUI"), self.restartenigma))


class tvManagerStatus(SubPanel):
    """OSCam and NCam: the same screen"""
    KIND = "home"

    def __init__(self, session, namebin):
        self.namebin = namebin
        self.name = "NCam" if namebin == "ncam" else "OSCam"
        SubPanel.__init__(self, session, self.name, _("Connecting..."))
        self.api = CamApi(namebin)
        self.target = None          # the cam to show, None: the first one
        self.targets = []
        self.info = {}
        self.working = False
        for i, text in enumerate(
                (_("readers"), _("clients"), _("memory"), _("running for"))):
            self["l%d" % i].text = text
            self["v%d" % i].text = "-"
        self["more"] = ActionMap(["MenuActions"], {"menu": self.openMenu}, -1)
        self.timer = eTimer()
        self.timer.callback.append(self.refresh)
        self.onClose.append(self.timer.stop)

    def start(self):
        self.updateKeys()
        self.refresh()

    # --- data ---

    def find(self):
        """[(name, folder, cam of tvManager or None)] of the running ones"""
        chosen = base.read_current_cam()
        mine, others = camproc.owners(chosen, camscripts())
        found = [
            (label_for(cam), proc["dir"], cam) for cam, proc in sorted(
                mine.items(), key=lambda x: x[0] != chosen) if proc["key"] == self.namebin or (
                self.namebin, proc["key"]) == (
                "oscam", "movicam")]
        return found + [(proc["name"], proc["dir"], None)
                        for proc in others if proc["key"] == self.namebin]

    def load(self):
        found = self.find()
        target = self.target if self.target in found else (
            found[0] if found else None)
        self.api.confdir = target[1] if target and target[1] and exists(
            "%s/%s.conf" % (target[1], self.namebin)) else None
        good, data = self.api.status()
        return found, target, good, data

    def refresh(self):
        self.timer.start(
            camsettings.settings_of(
                self.namebin).intervall.value *
            1000,
            True)
        if not self.busy and not self.working:
            self.busy = True
            self.background(self.load, self.loaded)

    def loaded(self, answer):
        self.busy = False
        if self.working:
            return
        self.targets, self.target, good, data = answer
        name = self.target[0] if self.target else self.name
        self["title"].text = name
        self["state"].text = _("running") if good else _("offline")
        if good:
            self.info, rows = data
            self["sub"].text = "%s   %s" % (self.info["version"], self.api.url)
            self.display(rows)
        else:
            self.info = {}
            self["sub"].text = self.api.url
            self.setRows([])
            self.toast(data, 8)
        self.updateKeys()

    def display(self, rows):
        shown = []
        for r in rows:
            if r["type"] in ("s", "h"):
                continue        # OSCam itself and its web interface
            state = r["status_key"].split("(")[0].strip()
            channel = r["channel"].split("\n")[0]
            reader = r["type"] in ("p", "r")
            shown.append({
                "id": r["type"] + r["user"] + r["port"], "t": r["user"] or r["ip"],
                "s": "   ".join(x for x in (r["protocol"].replace("\n", " "), channel) if x),
                "v": state, "vc": STATES.get(state.upper(), TEXT),
                "vs": r["lb"] if not reader else (r["status"].split("\n") + [""])[1].strip("()"),
                "dot": STATES.get(state.upper(), OK if reader else WARN) if reader else None,
                "icon": None if reader else "clients", "data": r,
                "ok": lambda r=r: self.details(r)})
        self.setRows(shown)
        readers = [x for x in shown if x["dot"] is not None]
        memory = dict(self.info.get("mem") or []).get("RSS") or "-"
        for name, text in (("v0", str(len(readers))), ("v1", str(len(shown) - len(readers))),
                           ("v2", str(memory)), ("v3", self.info.get("runtime") or "-")):
            self[name].text = text
        self.setHint(_("OK: details    MENU: ECM, statistics, settings"))

    def updateKeys(self):
        own = self.target[2] if self.target else None
        chosen = base.read_current_cam()
        start = own or (
            chosen if not self.targets and chosen and (
                camproc.keyword(chosen) or camproc.keyword(
                    label_for(chosen))) == self.namebin else None)
        self.setKeys(
            (_("Stop"),
             lambda: self.ask(
                _("Stop %s?"),
                own,
                True)) if own else None,
            (_("Restart") if own else _("Start"),
             lambda: self.ask(
                _("Restart %s?"),
                start,
                False)) if start else None,
            (_("Statistics"),
             self.statistics) if self.info else None,
            (_("Log"),
             self.log) if self.info else None)

    # --- pages ---

    def details(self, r):
        rows = [(name, r[key].replace("\n", "   ")) for name, key in (
            (_("Status"), "status"), (_("Protocol"), "protocol"), (_("Address"), "ip"),
            (_("Port"), "port"), (_("Channel"), "channel"), ("srvid:caid@provid", "srinfo"),
            (_("ECM / load balancing"), "lb"), ("AU", "au"), (_("Login / idle"), "times")) if r.get(key)]
        text = "\n".join("%s:  %s" % x for x in rows)
        if not r["has_entitlements"]:
            self.session.open(tvManagerPage, r["user"], text, sub=self.name)
            return

        def read():
            good, found = self.api.entitlements(r["user"])
            return True, "%s\n\n%s\n%s" % (text, _("Entitlements"), found)
        self.session.open(tvManagerPage, r["user"], read, sub=self.name)

    def log(self):
        self.session.open(
            tvManagerLog, _("Log of %s") % self.name, self.api.log, live=3,
            sub=self.target[0] if self.target else "", colours=True)

    def statistics(self):
        self.session.open(
            tvManagerPage,
            _("Reader statistics"),
            self.api.statistics,
            sub=self.name,
            colours=True)

    def capabilities(self):
        from .data import camwebif
        path = camwebif._version_file(self.namebin)

        def read():
            try:
                with open(path or "", "r", errors="ignore") as f:
                    return True, f.read()
            except (IOError, OSError) as e:
                return False, str(e)
        self.session.open(
            tvManagerPage,
            _("Capabilities"),
            read,
            sub=path or "")

    def openMenu(self):
        def chosen(answer):
            if answer:
                answer[1]()
        entries = [
            (_("ECM info"), lambda: self.session.open(
                tvManagerPage, _("ECM info"), read_ecm_text, live=3)),
            (_("Reader statistics"), self.statistics),
            (_("Capabilities"), self.capabilities)]
        if len(self.targets) > 1:
            entries += [(_("Show %s") % x[0], lambda x=x: self.show_target(x))
                        for x in self.targets if x != self.target]
        entries.append((_("Settings"), self.settings))
        self.session.openWithCallback(
            chosen, ChoiceBox, title=self.name, list=entries)

    def show_target(self, target):
        self.target = target
        self["list"].rows = None
        self.refresh()

    def settings(self):
        from .home import tvManagerSettings
        self.session.open(tvManagerSettings)

    # --- commands ---

    def ask(self, text, cam, stop):
        def answered(answer):
            if answer:
                self.change(cam, stop)
        if stop or self.target:
            self.session.openWithCallback(
                answered, MessageBox, text %
                label_for(cam), MessageBox.TYPE_YESNO, default=False)
        else:
            self.change(cam, stop)

    def change(self, cam, stop):
        if self.working:
            return
        self.working = True
        chosen = base.read_current_cam()
        self.toast(_("Please wait..."), 40)
        name = label_for(cam)

        def work():
            try:
                return stop_cam(
                    cam, chosen) if stop else start_cam(
                    cam, chosen)
            except Exception as e:
                print("[tvManager] cam: %s" % e)
                return False

        def done(good):
            self.working = False
            # the cam needs time to open its web interface
            self.timer.start(3000, True)
            self.toast((_("%s is stopped") if stop else _("%s is running")) % name if good
                       else (_("%s is still running") if stop else _(
                           "%s did not start: look at its script and its configuration")) % name, 6)
        self.background(work, done)


# ---------------------------------------------------------------------------

FILES = [
    ("/etc/CCcam.cfg", "CCcam"),
    ("/etc/tuxbox/config/oscam.server", "OSCam"),
    ("/etc/tuxbox/config/oscam-emu/oscam.server", "OSCam Emu"),
    ("/etc/tuxbox/config/Oscamicam/oscam.server", "Oscamicam"),
    ("/etc/tuxbox/config/ncam.server", "NCam"),
]


def server_text(path, host, port, user, password):
    """what is added to the file"""
    if path.endswith("CCcam.cfg"):
        return "\nC: %s %s %s %s\n" % (host, port, user, password)
    return (
        "\n[reader]\nlabel = Server_%s\nenable = 1\nprotocol = cccam\ndevice = %s,%s\n"
        "user = %s\npassword = %s\ninactivitytimeout = 30\ngroup = 3\n"
        "cccmaxhops = 1\nccckeepalive = 1\naudisabled = 1\n") % (host,
                                                                 host,
                                                                 port,
                                                                 user,
                                                                 password)


class tvManagerServer(FormPanel, Screen):
    """adds a server of the user to the configuration of a cam"""

    def __init__(self, session):
        self.setupSkin()
        Screen.__init__(self, session)
        self.session = session
        self.setupPanel(_("My server and EMM"),
                        _("Adds your server to the file of the cam"))
        found = [x for x in FILES if exists(dirname(x[0]))]
        self.file = NoSave(ConfigSelection(default=found[0][0], choices=found))
        self.host = NoSave(
            ConfigText(
                default="",
                fixed_size=False,
                visible_width=30))
        self.port = NoSave(ConfigNumber(default=12000))
        self.user = NoSave(
            ConfigText(
                default="",
                fixed_size=False,
                visible_width=30))
        self.password = NoSave(
            ConfigPassword(
                default="",
                fixed_size=False,
                visible_width=30))
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
            "ok": self.keyOk, "cancel": self.close, "red": self.close,
            "green": self.save, "yellow": self.emm,
            "blue": self.reset}, -1)
        self.setupForm(session)
        self.onLayoutFinish.append(self.start)

    def start(self):
        self.showFields()
        self.setHint(_("left / right: change    OK: keyboard"))
        self.setKeys((_("Back"), self.close), (_("Add"), self.save),
                     ("EMM Tivùsat", self.emm), (_("Reset"), self.reset))

    def fields(self):
        return [(_("File of"), self.file), (_("Address"), self.host), (_(
            "Port"), self.port), (_("User"), self.user), (_("Password"), self.password)]

    def save(self):
        path = self.file.value
        values = [str(x.value).strip()
                  for x in (self.host, self.port, self.user, self.password)]
        if not all(values) or any(re.search(r"\s", x) for x in values):
            self.toast(_("Fill in all the fields, without spaces"), 6)
            return
        if not exists(path):
            self.toast(_("%s does not exist") % path, 6)
            return
        try:
            with open(path, "a") as f:
                f.write(server_text(path, *values))
            chmod(path, 0o600)      # it holds a password
        except (IOError, OSError) as e:
            self.toast(str(e), 8)
            return
        self.toast(_("Added to %s: restart the cam") % path, 8)

    def reset(self):
        """puts back the file that comes with the plugin"""
        path = self.file.value
        source = "%s/data/%s" % (base.PLUGIN_PATH, basename(path))

        def answered(answer):
            if not answer:
                return
            try:
                if exists(path):
                    copyfile(path, path + ".bak")
                copyfile(source, path)
                chmod(path, 0o600)
            except (IOError, OSError) as e:
                self.toast(str(e), 8)
                return
            self.toast(
                _("%s is as new, the old one is in .bak") %
                basename(path), 8)
        self.session.openWithCallback(
            answered,
            MessageBox,
            _("Replace %s with the default file?\nThe servers written in it are lost.") %
            path,
            MessageBox.TYPE_YESNO,
            default=False)

    def emm(self):
        script = base.PLUGIN_PATH + "/data/emm_sender.sh"

        def answered(answer):
            if answer:
                self.session.open(
                    tvManagerConsole, _("Send EMM to Tivusat card"), [
                        "/bin/sh " + script])
        self.session.openWithCallback(
            answered, MessageBox,
            _("Send the Tivusat EMM to your card through OSCam?\n(OSCam with webif must be running)"),
            MessageBox.TYPE_YESNO)
