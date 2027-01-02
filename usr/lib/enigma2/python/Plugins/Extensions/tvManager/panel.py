# -*- coding: utf-8 -*-
# The vertical panel: skin, list, colour keys, work in the background.
# Same look as OscamManager. Not for DreamOS, which keeps the old screens.

from twisted.internet import threads

from enigma import eListboxPythonMultiContent, eTimer, getDesktop, gFont, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER, BT_SCALE, BT_KEEP_ASPECT_RATIO

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryPixmapAlphaBlend, MultiContentEntryText
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Components.config import ConfigInteger, ConfigSelection, ConfigSubsection, ConfigText, ConfigYesNo, config, getConfigListEntry
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Tools.Directories import SCOPE_PLUGINS, resolveFilename
from Tools.LoadPixmap import LoadPixmap

from . import _

PLUGINPATH = resolveFilename(SCOPE_PLUGINS, "Extensions/tvManager/")

config.plugins.tvManagerPanel = ConfigSubsection()
SIDE = config.plugins.tvManagerPanel.side = ConfigSelection(
    default="right", choices=[("right", _("right")), ("left", _("left"))])
XOFFSET = config.plugins.tvManagerPanel.xOffset = ConfigInteger(
    default=0, limits=(0, 600))
UPDATES = config.plugins.tvManagerPanel.updates = ConfigYesNo(default=True)

# One skin for every resolution: all numbers below are for 1920x1080 and
# S() scales them.
SCREENW = getDesktop(0).size().width()
SCREENH = getDesktop(0).size().height()
TOP = {"home": 224}
BANDS = {"band": 520, "page": 1080, "console": 1080}     # height
FACTOR = min(SCREENH / 1080.0, SCREENW / 1280.0)
DESIGNW = int(SCREENW / FACTOR)
PANELW = 720

BACK, RAISED, LINE, ROWLINE = 0x0f151c, 0x18212b, 0x2a3644, 0x1e2833
TEXT, VALUE, MUTED, WHITE, MUTEDSEL = 0xeef2f6, 0xcfd8e0, 0xa3b0bd, 0xffffff, 0xdbe8f2
SELECTED = 0x1f5f8b
OK, WARN, ERR, OFF, BAR = 0x5cc48a, 0xe3b341, 0xef7f7c, 0x6b7885, 0x6fa8cc
KEYCOLORS = (("red", 0xd9433f), ("green", 0x3f9e54),
             ("yellow", 0xd8b02c), ("blue", 0x3b78d0))


def S(n):
    return int(round(n * FACTOR))


def box(x, y, w, h):
    return 'position="%d,%d" size="%d,%d"' % (S(x), S(y), S(w), S(h))


def color(c):
    return "#%06x" % c


def label(kind, name, area, size, fg=TEXT, align="left", bg=BACK, wrap=True):
    return '<widget %s="%s" %s%s font="Regular;%d" halign="%s" valign="center" foregroundColor="%s" backgroundColor="%s" transparent="1" zPosition="2"%s/>' % (
        kind, name, ' render="Label" ' if kind == "source" else " ", area, S(size), align, color(fg), color(bg), "" if wrap else ' noWrap="1"')


def line(x, y, w, h, c):
    return '<eLabel %s backgroundColor="%s" zPosition="1"/>' % (
        box(x, y, w, h), color(c))


def keysSkin(x, y, width):
    out = []
    for i, (name, c) in enumerate(KEYCOLORS):
        out.append(label("source", "key_" + name, box(x + i *
                   (width + 16), y, width, 30), 22, wrap=False))
        out.append('<widget name="bar_%s" %s backgroundColor="%s" zPosition="2"/>' %
                   (name, box(x + i * (width + 16), y + 38, width, 6), color(c)))
    return out


def panelX():
    offset = min(int(XOFFSET.value), SCREENW - S(PANELW))
    return offset if SIDE.value == "left" else SCREENW - S(PANELW) - offset


def panelSkin(kind, itemHeight):
    """kind: list, home (four numbers on top), config, text"""
    top = TOP.get(kind, 138)
    rows = (940 - top) // itemHeight
    out = [
        '<screen name="tvManagerPanel" title="tvManager" flags="wfNoBorder" position="%d,0" size="%d,%d" backgroundColor="%s">' %
        (panelX(), S(PANELW), SCREENH, color(BACK))]
    out.append(label("source", "title", box(36, 24, 490, 46), 36, wrap=False))
    out.append(
        label(
            "source", "sub", box(
                36, 70, 648, 32), 22, MUTED, wrap=False))
    out.append(
        label(
            "source", "state", box(
                530, 30, 154, 36), 22, MUTED, "right", wrap=False))
    out.append(line(0, 122, PANELW, 2, LINE))
    if kind == "home":
        for i in range(4):
            out.append(
                label(
                    "source", "v%d" %
                    i, box(
                        36 + i * 162, 134, 158, 44), 32, wrap=False))
            out.append(
                label(
                    "source", "l%d" %
                    i, box(
                        36 + i * 162, 178, 158, 30), 20, MUTED, wrap=False))
    colors = 'backgroundColor="%s" foregroundColor="%s" backgroundColorSelected="%s" foregroundColorSelected="%s"' % tuple(
        color(c) for c in (BACK, TEXT, SELECTED, WHITE))
    # whole rows after the rounding, or the last one would not fit in HD
    area = 'position="%d,%d" size="%d,%d"' % (
        S(20), S(top), S(680), rows * S(itemHeight))
    if kind == "config":
        out.append(
            '<widget name="config" %s itemHeight="%d" font="Regular;%d" scrollbarMode="showOnDemand" %s zPosition="2"/>' %
            (area, S(itemHeight), S(25), colors))
        out.append(
            '<widget name="HelpWindow" %s zPosition="1" transparent="1" alphatest="on"/>' %
            box(60, 640, 2, 2))
    elif kind == "text":
        out.append(
            '<widget name="text" %s font="Regular;%d" halign="left" valign="top" foregroundColor="%s" backgroundColor="%s" zPosition="2"/>' %
            (box(
                36,
                142,
                648,
                794),
                S(25),
                color(TEXT),
                color(BACK)))
        out.append(
            '<widget name="qr" %s pixmap="%sres/pics/qr-code.png" scale="1" alphatest="blend" zPosition="3"/>' %
            (box(220, 620, 280, 280), PLUGINPATH))
    else:
        out.append(
            '<widget name="list" %s scrollbarMode="showOnDemand" %s zPosition="2"/>' %
            (area, colors))
    out.append(
        label(
            "source", "hint", box(
                36, 944, 648, 36), 21, MUTED, wrap=False))
    out.append(line(0, 988, PANELW, 2, LINE))
    out += keysSkin(36, 1006, 150)
    out.append("</screen>")
    return "\n".join(out)


def bandSkin(kind):
    """log, long texts and commands: a wide band at the bottom, or the whole screen"""
    height = BANDS[kind]
    rows = (height - 172) // 42
    out = [
        '<screen name="tvManagerBand" title="tvManager" flags="wfNoBorder" position="0,%d" size="%d,%d" backgroundColor="%s">' %
        (SCREENH - S(height), SCREENW, S(height), color(BACK))]
    out.append(label("source", "title", box(60, 16, 700, 46), 34, wrap=False))
    out.append(
        label(
            "source", "sub", box(
                DESIGNW - 860, 20, 800, 40), 24, MUTED, "right", wrap=False))
    out.append(line(0, 74, DESIGNW, 2, LINE))
    colors = tuple(color(c) for c in (BACK, TEXT, SELECTED, WHITE))
    area = 'position="%d,%d" size="%d,%d"' % (
        S(44), S(84), S(DESIGNW - 88), rows * S(42))
    if kind == "console":
        out.append(
            '<widget name="text" %s font="Regular;%d" backgroundColor="%s" foregroundColor="%s" zPosition="2"/>' %
            ((area, S(24)) + colors[:2]))
    else:
        out.append(
            '<widget name="list" %s scrollbarMode="showOnDemand" backgroundColor="%s" foregroundColor="%s" backgroundColorSelected="%s" foregroundColorSelected="%s" zPosition="2"/>' %
            ((area,) + colors))
    out.append(line(0, height - 82, DESIGNW, 2, LINE))
    out += keysSkin(60, height - 66, 220)
    out.append(
        label(
            "source", "hint", box(
                1020, height - 66, DESIGNW - 1080, 40), 22, MUTED, "right", wrap=False))
    out.append("</screen>")
    return "\n".join(out)


def icon(name):
    return LoadPixmap(PLUGINPATH + "res/icons/%s.png" % name)


class RowList(MenuList):
    def __init__(self, itemHeight, width=680):
        MenuList.__init__(self, [], True, eListboxPythonMultiContent)
        self.itemHeight = itemHeight
        self.width = width
        for i, size in enumerate((29, 26, 22, 24)):
            self.l.setFont(i, gFont("Regular", S(size)))
        self.l.setItemHeight(S(itemHeight))
        self.rows = None
        self.visibleRows = 1

    def postWidgetCreate(self, instance):
        MenuList.postWidgetCreate(self, instance)
        instance.setItemHeight(S(self.itemHeight))

    def setRows(self, rows, build):
        """redraws only when something changed, so a refresh does not flicker"""
        shown = [
            dict(
                (k, v) for k, v in r.items() if k not in (
                    "ok", "data")) for r in rows]
        if shown == self.rows and self.list:
            # same look: only the attached functions and data are new
            for old, new in zip(self.list, rows):
                old[0].clear()
                old[0].update(new)
            return
        # a cam that moves in the list keeps the cursor
        index = self.getSelectionIndex() if self.rows else 0
        before = (self.row() or {}).get("id") if self.rows else None
        if before is not None:
            for n, r in enumerate(rows):
                if r.get("id") == before:
                    index = n
        self.rows = shown
        scroll = len(rows) > self.visibleRows
        MenuList.setList(self, [[dict(r)] + build(r, scroll) for r in rows])
        if rows:
            self.moveToIndex(min(index, len(rows) - 1))

    def row(self):
        current = MenuList.getCurrent(self)
        return current[0] if current else None


def textWidth(text, size):
    """rough width, only to share the row between the left and the right text"""
    return int(len(text) * size * 0.56) + 12


def buildRow(r, scroll, height, width):
    """t title, s second line, v value, vs second line of the value, icon, dot, vc value colour"""
    right = width - (36 if scroll else 16)
    x = 16
    out = []

    def text(area, font, value, c, csel, flags):
        out.append(MultiContentEntryText(pos=(S(area[0]), S(area[1])), size=(S(area[2]), S(
            area[3])), font=font, flags=flags | RT_VALIGN_CENTER, text=value, color=c, color_sel=csel))

    if r.get("dot") is not None:
        h = min(46, height - 16)
        out.append(MultiContentEntryText(pos=(S(x),
                                              S((height - h) // 2)),
                                         size=(S(10),
                                               S(h)),
                                         font=2,
                                         text="",
                                         backcolor=r["dot"],
                                         backcolor_sel=r["dot"]))
        x += 28
    if r.get("icon"):
        size = r.get("iconsize", (42, 42))
        out.append(MultiContentEntryPixmapAlphaBlend(pos=(S(x),
                                                          S((height - size[1]) // 2)),
                                                     size=(S(size[0]),
                                                           S(size[1])),
                                                     png=icon(r["icon"]) if "/" not in r["icon"] else LoadPixmap(r["icon"]),
                                                     flags=BT_SCALE | BT_KEEP_ASPECT_RATIO))
        x += size[0] + 18
    title, second, value, below = [
        r.get(k) or "" for k in (
            "t", "s", "v", "vs")]
    big = height >= 60
    space = right - x
    vw = max(
        textWidth(
            value, 26), textWidth(
            below, 22)) if value or below else 0
    vw = min(vw, max(space - textWidth(title, 29 if big else 26) - 16, space // 3))
    tw = space - vw - (12 if vw else 0)
    two = bool(second or below)
    half = (height - 72) // 2
    font = 0 if big and not two else 1
    if two:
        text((x, half, tw if value else space, 38),
             1, title, TEXT, WHITE, RT_HALIGN_LEFT)
        text((x, half + 38, space - (textWidth(below, 22) if below else 0),
             32), 2, second, MUTED, MUTEDSEL, RT_HALIGN_LEFT)
        if value:
            text((right -
                  vw, half if below else 0, vw, 38 if below else height -
                  1), 1, value, r.get("vc", VALUE), WHITE, RT_HALIGN_RIGHT)
        if below:
            text((right - vw, half + 38, vw, 32), 2,
                 below, MUTED, MUTEDSEL, RT_HALIGN_RIGHT)
    else:
        text((x, 0, tw, height - 1), font, title, TEXT, WHITE, RT_HALIGN_LEFT)
        if value:
            text((right - vw, 0, vw, height - 1), 1, value,
                 r.get("vc", VALUE), WHITE, RT_HALIGN_RIGHT)
    out.append(
        MultiContentEntryText(
            pos=(
                0,
                S(height) - 1),
            size=(
                S(width),
                1),
            font=2,
            text="",
            backcolor=ROWLINE,
            backcolor_sel=SELECTED))
    return out


class Notice(StaticText):
    """the older screens write here: show() decides where the text goes"""

    def __init__(self, show, text=""):
        StaticText.__init__(self, text)
        self.notify = show

    def setText(self, text):
        if text:
            self.notify(text)


class Panel(object):
    """What every panel has. Mixed with a Screen, which is made first."""
    KIND = "list"
    ITEM = 76

    # a closed screen loses its attributes: work that ends later finds this
    alive = False

    def setupSkin(self):
        self.skin = bandSkin(
            self.KIND) if self.KIND in BANDS else panelSkin(
            self.KIND, self.ITEM)

    def setupPanel(self, title, sub=""):
        # after Screen.__init__, which writes the class name here: the skin of
        # the image has a screen called "Menu" and would use that one
        self.skinName = ["tvManagerPanel_%s" % self.KIND]
        self.alive = True
        self.busy = False
        self.keyFuncs = {}
        self.hint = ""
        self["title"] = StaticText(title)
        self["sub"] = StaticText(sub)
        if self.KIND not in BANDS:
            self["state"] = StaticText("")
        self["hint"] = StaticText("")
        for name, unused in KEYCOLORS:
            self["key_" + name] = StaticText("")
            self["bar_" + name] = Label("")
            self["bar_" + name].hide()
        if self.KIND == "home":
            for i in range(4):
                self["v%d" % i] = StaticText("")
                self["l%d" % i] = StaticText("")
        if self.KIND in ("list", "home"):
            self["list"] = RowList(self.ITEM)
            self["list"].visibleRows = (
                940 - TOP.get(self.KIND, 138)) // self.ITEM
        if self.KIND in ("band", "page"):
            self["list"] = RowList(42, DESIGNW - 88)
            self["list"].visibleRows = (BANDS[self.KIND] - 172) // 42
        if self.KIND == "text":
            self["text"] = Label("")
            self["qr"] = Pixmap()
        self.toastTimer = eTimer()
        self.toastTimer.callback.append(self.endToast)
        self.onClose.append(self.closePanel)

    def closePanel(self):
        self.alive = False
        self.toastTimer.stop()

    def setKeys(self, *keys):
        keys = list(keys) + [None] * 4
        for (name, unused), key in zip(KEYCOLORS, keys):
            self.keyFuncs[name] = key and key[1]
            text = key[0] if key else ""
            if self["key_" + name].text != text:
                self["key_" + name].text = text
            if key:
                self["bar_" + name].show()
            else:
                self["bar_" + name].hide()

    def press(self, name):
        if self.keyFuncs.get(name):
            self.keyFuncs[name]()

    def setHint(self, text):
        self.hint = text
        if not self.toastTimer.isActive() and self["hint"].text != text:
            self["hint"].text = text

    def toast(self, text, seconds=4):
        self["hint"].text = text
        self.toastTimer.start(seconds * 1000, True)

    def endToast(self):
        self["hint"].text = self.hint

    def setRows(self, rows):
        self["list"].setRows(
            rows, lambda r, scroll: buildRow(r, scroll, self.ITEM, 680))

    def keyOk(self):
        row = self["list"].row()
        if row and row.get("ok"):
            row["ok"]()

    def background(self, work, done, always=None):
        """work() in a thread, then done(result) if the screen is still open.

        always(): run at the end even when the screen was closed.
        """
        def finished(result):
            if always:
                always()
            if self.alive:
                done(result)

        def failed(failure):
            failure.printTraceback()
            if always:
                always()
            if self.alive:
                self.busy = False
                self.toast(
                    "%s: %s" %
                    (failure.value.__class__.__name__, failure.value), 8)

        threads.deferToThread(work).addCallbacks(finished, failed).addErrback(
            lambda failure: failure.printTraceback())


class SubPanel(Panel, Screen):
    """a panel opened from another one"""

    def __init__(self, session, title, sub=""):
        self.setupSkin()
        Screen.__init__(self, session)
        self.session = session
        self.setupPanel(title, sub)
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
            "ok": self.keyOk,
            "cancel": self.close,
            "red": lambda: self.press("red"),
            "green": lambda: self.press("green"),
            "yellow": lambda: self.press("yellow"),
            "blue": lambda: self.press("blue"),
        }, -1)
        self.onLayoutFinish.append(self.start)

    def start(self):
        pass


class FormPanel(Panel, ConfigListScreen):
    """A list of settings. Mixed with a Screen, like Panel."""
    KIND = "config"
    ITEM = 56

    def setupForm(self, session):
        self["HelpWindow"] = Pixmap()
        ConfigListScreen.__init__(
            self, [], session=session, on_change=self.changed)

    def fields(self):
        """[(label, element)]"""
        return []

    def showFields(self):
        self["config"].setList([getConfigListEntry(*x) for x in self.fields()])

    def changed(self):
        current = self["config"].getCurrent()
        if current and isinstance(current[1], ConfigYesNo):
            self.showFields()       # some fields follow a yes or a no

    def keyOk(self):
        current = self["config"].getCurrent()
        if not current:
            return
        if isinstance(current[1], ConfigText):
            def typed(text):
                if text is not None:
                    current[1].value = text
                    self["config"].invalidateCurrent()
            self.session.openWithCallback(
                typed,
                VirtualKeyBoard,
                title=current[0],
                text=current[1].value)
        else:
            self.keyRight()
