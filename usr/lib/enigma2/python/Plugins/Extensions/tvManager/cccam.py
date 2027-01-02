# -*- coding: utf-8 -*-
# CCcam Info in the vertical panel.
# What the screens do stays in data/CCcamInfo.py: here only their look changes.

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText

from . import _
from .data import CCcamInfo as old
from .data import CCcamOrganizer, CCcamPrioMaker
from .panel import ERR, KEYCOLORS, OFF, OK, BAR, FormPanel, Notice, Panel, RowList, buildRow
from .screens import tvManagerPage


class Entry(list):
    """a row as the old screens want it (a list), with its new look"""

    def __init__(self, value, **look):
        list.__init__(self, [value])
        self.look = look


class KeyText(StaticText):
    """text of a colour key: without a text its bar is hidden"""

    def __init__(self, bar, text=""):
        StaticText.__init__(self)
        self.bar = bar
        self.setText(text)

    def setText(self, text):
        StaticText.setText(self, text)
        if text:
            self.bar.show()
        else:
            self.bar.hide()

    text = property(StaticText.getText, setText)


class PlainList(RowList):
    """takes the lists of a MenuList and draws them like all the others"""

    def __init__(self, itemHeight):
        RowList.__init__(self, itemHeight)
        self.plain = []

    def setList(self, entries):
        self.plain = list(entries)
        rows = []
        for n, entry in enumerate(self.plain):
            if isinstance(entry, Entry):
                row = dict(entry.look)
            else:
                row = {
                    "t": str(
                        entry[0] if isinstance(
                            entry, (tuple, list)) else entry)}
            row["n"] = n
            rows.append(row)
        self.rows = None
        index = self.getSelectionIndex() or 0
        RowList.setRows(
            self,
            rows,
            lambda r,
            scroll: buildRow(
                r,
                scroll,
                self.itemHeight,
                self.width))
        if rows:
            self.moveToIndex(min(index, len(rows) - 1))

    def getCurrent(self):
        row = self.row()
        return self.plain[row["n"]] if row else None

    def getSelectedIndex(self):
        row = self.row()
        return row["n"] if row else 0


class Adopted(Panel):
    """an old screen: first it is built as before, then it gets the new look"""
    LIST = "list"
    ITEM = 66
    adopted = False
    firstTitle = ""

    def setTitle(self, title, *args, **kwargs):
        super().setTitle(title, *args, **kwargs)
        if self.adopted:
            self["sub"].text = title
        else:
            self.firstTitle = title

    def adopt(self, title=None, sub="CCcam"):
        keys = {}
        for name, unused in KEYCOLORS:
            if "key_" + name in self:
                keys[name] = self["key_" + name].getText()
        entries = self[self.LIST].list if self.LIST in self and self.KIND == "list" else []
        # labels of the old skins: their text has another place now
        for name in [x for x in self.keys() if isinstance(self[x], Label)]:
            self[name] = StaticText()
        self.setupSkin()
        self.setupPanel(title or self.firstTitle, sub)
        self["title"] = Notice(self.newTitle, title or self.firstTitle)
        self.adopted = True
        for name, text in keys.items():
            self["key_" + name] = KeyText(self["bar_" + name], text)
        if self.KIND == "list":
            if self.LIST != "list":
                del self["list"]
                self.skin = self.skin.replace(
                    'name="list"', 'name="%s"' %
                    self.LIST)
            self[self.LIST] = PlainList(self.ITEM)
            self[self.LIST].visibleRows = (940 - 138) // self.ITEM
            self.firstEntries = entries
            self.onLayoutFinish.insert(0, self.fillList)
        elif "HelpWindow" not in self:
            self["HelpWindow"] = Pixmap()

    def newTitle(self, text):
        self["sub"].text = text

    def fillList(self):
        if self.firstEntries:
            self[self.LIST].setList(self.firstEntries)


class AdoptedForm(Adopted):
    KIND = "config"
    ITEM = 56

    def adopt(self, title=None, sub="CCcam"):
        Adopted.adopt(self, title, sub)
        # as in the other forms: OK opens the keyboard, GREEN saves
        self["okAction"] = ActionMap(
            ["OkCancelActions"], {
                "ok": self.keyOk}, -3)
        self.setHint(_("left / right: change    OK: keyboard"))

    def keyOk(self):
        FormPanel.keyOk(self)


# --- rows -------------------------------------------------------------------

def menuEntry(name, idx):
    look = {"t": name}
    if idx < 10:
        look["v"] = str(idx)
    elif idx < 14:
        look["v"] = (_("red"), _("green"), _("yellow"), _("blue"))[idx - 10]
    elif idx < 16:
        look["v"] = ("MENU", "INFO")[idx - 14]
    return Entry(name, **look)


def serverEntry(name, colour):
    return Entry(name, t=name, dot={"red": ERR, "blue": BAR}.get(colour, OK), v={
                 "red": _("offline"), "blue": _("no card")}.get(colour, _("online")))


def shareEntry(hostname, kind, caid, system, uphops, maxdown):
    return Entry(
        (hostname, kind, caid, system, uphops, maxdown), t=hostname, s="   ".join(
            x for x in (
                caid, system, kind) if x), v="%s / %s" %
        (uphops, maxdown))


def shareViewEntry(caidprovider, name, cards, reshare):
    return Entry(
        (caidprovider,
         name,
         cards),
        t=name,
        s=caidprovider,
        v=cards,
        vs=_("reshare %s") %
        reshare)


def configEntry(path):
    name, content = old.getConfigNameAndContent(path)
    try:
        with open(old.CFG, "r") as f:
            active = f.read().replace("\r", "\n") == content
    except (IOError, OSError):
        active = False
    return Entry(
        path,
        t=name,
        s=path,
        dot=OK if active else OFF,
        v=_("Active") if active else "")


def menuConfigEntry(name, hidden):
    return Entry(name, t=name, dot=OFF if hidden else OK,
                 v=_("hidden") if hidden else _("shown"))


# --- screens ----------------------------------------------------------------

class tvManagerCCcam(Adopted, old.CCcamInfoMain):
    LIST = "menu"
    ITEM = 48       # all the entries in one page

    def __init__(self, session):
        super().__init__(session)
        self.adopt("CCcam Info", self.url.split("@")[-1])


class tvManagerCCcamInfo(tvManagerPage):
    def __init__(self, session, text, title):
        tvManagerPage.__init__(self, session, title, text, sub="CCcam Info")


class tvManagerCCcamEcm(Adopted, old.CCcamInfoEcmInfoSelection):
    def __init__(self, session):
        super().__init__(session)
        self.adopt()


class tvManagerCCcamList(Adopted, old.CCcamInfoSubMenu):
    ITEM = 76

    def __init__(self, session, names, infos, title):
        super().__init__(session, names, infos, title)
        self.adopt()
        self.firstEntries = [Entry(name, t=name, s="   ".join(
            [x for x in info if x != name][:3])) for name, info in zip(names, infos)]
        self.setHint(_("OK: details"))

    def okClicked(self):
        text = self.getInfo()
        if text:
            self.session.open(
                tvManagerCCcamInfo,
                text,
                self["list"].row()["t"])


class tvManagerCCcamServers(Adopted, old.CCcamInfoServerMenu):
    def __init__(self, session, infos, url):
        super().__init__(session, infos, url)
        self.adopt()
        for entry, info in zip(self.firstEntries, infos):
            entry.look.update(s="   ".join(info[1:4]))
        self.setHint(_("OK: cards of the server"))

    ITEM = 76


class tvManagerCCcamShares(Adopted, old.CCcamInfoShareInfo):
    ITEM = 76

    def __init__(self, session, hostname, url):
        super().__init__(session, hostname, url)
        self.adopt()

    def readSharesCallback(self, html):
        if self.alive:
            super().readSharesCallback(html)
            self.showCount()

    def refreshList(self):
        super().refreshList()
        self.showCount()

    def showCount(self):
        def text(value):
            return _("All") if value < 0 else str(value)
        self["sub"].text = "%s %d   (%s%s / %s%s)" % (
            _("Available shares:"), len(self["list"].plain), _("Uphops: "), text(self.uphops),
            _("Maxdown: "), text(self.maxdown))


class tvManagerCCcamShareView(Adopted, old.CCcamShareViewMenu):
    ITEM = 76

    def __init__(self, session, url):
        super().__init__(session, url)
        self.adopt(_("Share View"))
        self["bar_green"].show()
        self["key_green"].text = _("Show all")
        self.setHint(_("0-9, CH+ / CH-: hops    OK: servers"))

    def readProvidersCallback(self, html):
        if self.alive:
            super().readProvidersCallback(html)

    def readSharesCallback(self, html):
        if self.alive:
            super().readSharesCallback(html)


class tvManagerCCcamRemote(Adopted, old.CCcamInfoRemoteBoxMenu):
    def __init__(self, session):
        super().__init__(session)
        self.adopt(_("Remote box"))


class tvManagerCCcamSwitch(Adopted, old.CCcamInfoConfigSwitcher):
    ITEM = 76

    def __init__(self, session):
        super().__init__(session)
        self.adopt(_("Switch config"))


class tvManagerCCcamMenu(Adopted, old.CCcamInfoMenuConfig):
    ITEM = 48

    def __init__(self, session):
        super().__init__(session)
        self.adopt(_("Menu config"))


class tvManagerCCcamLine(AdoptedForm, old.CCcamLineEdit):
    def __init__(self, session, line):
        super().__init__(session, line)
        self.adopt()


class tvManagerCCcamProfile(AdoptedForm, old.CCcamInfoProfileSetup):
    def __init__(self, session, profile):
        super().__init__(session, profile)
        self.adopt()


class tvManagerCCcamPrio(AdoptedForm, CCcamPrioMaker.Ccprio_Setup):
    def __init__(self, session):
        super().__init__(session)
        self.adopt(_("CCPrioMaker Settings"))

    def layoutFinished(self):
        pass


class tvManagerCCcamOrganizer(Adopted, CCcamOrganizer.OrganizerMenu):
    LIST = "myMenu"

    def __init__(self, session, cfg=CCcamOrganizer.DEFAULT_CFG):
        super().__init__(session, cfg)
        self.adopt(_("CCcam Organizer"), self.cfg)


class tvManagerCCcamPeers(Adopted, CCcamOrganizer.OrganizerNewmenu):
    LIST = "Newmenu"

    def __init__(self, session, cfg, mode):
        super().__init__(session, cfg, mode)
        self.adopt(None, cfg)


# the old screens open each other by these names
old.CCcamListEntry = menuEntry
old.CCcamServerListEntry = serverEntry
old.CCcamShareListEntry = shareEntry
old.CCcamShareViewListEntry = shareViewEntry
old.CCcamConfigListEntry = configEntry
old.CCcamMenuConfigListEntry = menuConfigEntry
old.CCcamInfoInfoScreen = tvManagerCCcamInfo
old.CCcamInfoEcmInfoSelection = tvManagerCCcamEcm
old.CCcamInfoSubMenu = tvManagerCCcamList
old.CCcamInfoServerMenu = tvManagerCCcamServers
old.CCcamInfoShareInfo = tvManagerCCcamShares
old.CCcamShareViewMenu = tvManagerCCcamShareView
old.CCcamInfoRemoteBoxMenu = tvManagerCCcamRemote
old.CCcamInfoConfigSwitcher = tvManagerCCcamSwitch
old.CCcamInfoMenuConfig = tvManagerCCcamMenu
old.CCcamLineEdit = tvManagerCCcamLine
old.CCcamInfoProfileSetup = tvManagerCCcamProfile
CCcamPrioMaker.Ccprio_Setup = tvManagerCCcamPrio
CCcamOrganizer.OrganizerMenu = tvManagerCCcamOrganizer
CCcamOrganizer.OrganizerNewmenu = tvManagerCCcamPeers
