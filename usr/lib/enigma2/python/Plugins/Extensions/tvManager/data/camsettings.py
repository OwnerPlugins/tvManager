# -*- coding: utf-8 -*-
"""
How tvManager reaches the web interface of OSCam and NCam.

The names of the sections are the ones of the old OScamInfo.py and
NcamInfo.py, so the values already saved stay valid.
"""
from Components.config import (
    ConfigInteger, ConfigIP, ConfigPassword, ConfigSubsection, ConfigText,
    ConfigYesNo, config)


def _section():
    cfg = ConfigSubsection()
    cfg.userdatafromconf = ConfigYesNo(default=True)
    cfg.username = ConfigText(
        default="username", fixed_size=False, visible_width=12)
    cfg.password = ConfigPassword(default="password", fixed_size=False)
    cfg.ip = ConfigIP(default=[127, 0, 0, 1], auto_jump=True)
    cfg.port = ConfigInteger(default=8181, limits=(0, 65536))
    cfg.intervall = ConfigInteger(default=10, limits=(2, 600))
    return cfg


config.tvm_oscaminfo = _section()
config.NcamInfo = _section()


def settings_of(namebin):
    return config.NcamInfo if namebin == "ncam" else config.tvm_oscaminfo


def fields(namebin, _):
    """[(label, element)] of the settings of one cam, only the useful ones"""
    cfg = settings_of(namebin)
    name = "NCam" if namebin == "ncam" else "OSCam"
    out = [
        (_("%s: address from its own configuration") %
         name, cfg.userdatafromconf)]
    if not cfg.userdatafromconf.value:
        out += [
            (_("%s: IP address") % name, cfg.ip),
            (_("%s: port") % name, cfg.port),
            (_("%s: user") % name, cfg.username),
            (_("%s: password") % name, cfg.password)]
    out.append((_("%s: refresh (seconds)") % name, cfg.intervall))
    return out
