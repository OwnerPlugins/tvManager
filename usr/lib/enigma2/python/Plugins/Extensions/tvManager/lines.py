# -*- coding: utf-8 -*-
# The screen of data/datas.py with the look of the panel. Its code is not
# changed.

from . import _
from .cccam import AdoptedForm
from .data import Console, datas
from .panel import Notice
from .screens import tvManagerConsole, tvManagerPage


class tvManagerLines(AdoptedForm, datas.tv_config):
    """the screen of data/datas.py, which is not changed"""

    def __init__(self, session):
        super().__init__(session)
        self.adopt(_("CCcam lines"), "")
        self["description"] = Notice(self.newTitle)
        self["info"] = Notice(self.toast)


class tvManagerText(tvManagerPage):
    def __init__(self, session, info):
        tvManagerPage.__init__(self, session, _("Information"), str(info))


# datas.py opens these
datas.InfoScreen = tvManagerText
Console.Console = tvManagerConsole
