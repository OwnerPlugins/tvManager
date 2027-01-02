# -*- coding: utf-8 -*-
"""
Which softcam process belongs to which cam.

Two OSCam can run together: one started by tvManager, one by the softcam
manager of the image. The kind ("oscam") is not enough to tell them apart, so
the program and the config folder of every process are compared with what the
scripts of /usr/camscript start.

No enigma2 imports, so it can be tested on a PC. Python 2 and 3.
"""
import io
import os
import re
from glob import glob

from .camscripts import camscripts, script_path

KEYWORDS = (
    "oscam", "ncam", "cccam", "mgcamd", "gcam", "wicardd", "doscam", "gbox",
    "revcam", "movicam", "scam", "camd3", "evocamd", "rqcamd")
NOT_CAMS = ("sh", "bash", "ash", "busybox", "python", "python2", "python3")
IMAGE_DIRS = ("/usr/softcams/",)
IMAGE_SCRIPTS = (
    "/etc/init.d/softcam*", "/etc/init.d/cardserver*", "/etc/init.d/*cam*",
    "/etc/cam.d/*", "/usr/script/*cam*", "/usr/emuscript/*")


def keyword(name):
    low = (name or "").lower()
    for key in KEYWORDS:
        if key in low:
            return key
    return None


def _read(path):
    try:
        with io.open(path, "rb") as f:
            return f.read().decode("utf-8", "ignore")
    except (IOError, OSError):
        return u""


def _parent(pid):
    """0 when the process is gone or a zombie"""
    try:
        state, ppid = _read(
            "/proc/%s/stat" %
            pid).rsplit(
            ")", 1)[1].split()[
            :2]
        return 0 if state in "ZX" else int(ppid)
    except (IndexError, ValueError):
        return 0


def config_dir(args):
    """folder given with -c or --config-dir, None if not given"""
    for i, arg in enumerate(args):
        if arg in ("-c", "--config-dir"):
            return args[i + 1].rstrip("/") if i + 1 < len(args) else None
        if arg.startswith("--config-dir="):
            return arg.split("=", 1)[1].rstrip("/")
        if arg.startswith("-c/"):
            return arg[2:].rstrip("/")
    return None


def processes():
    """[{pid, exe, name, key, dir}] of the softcams running now.

    OSCam has two processes, one started by the other: only the first counts.
    """
    found = {}
    try:
        pids = [x for x in os.listdir("/proc") if x.isdigit()]
    except OSError:
        return []
    for pid in pids:
        args = [x for x in _read("/proc/%s/cmdline" % pid).split(u"\0") if x]
        if not args or os.path.basename(args[0]) in NOT_CAMS:
            continue
        exe = args[0]
        try:
            exe = os.readlink("/proc/%s/exe" % pid).replace(" (deleted)", "")
        except OSError:
            pass
        name = os.path.basename(args[0])
        key = keyword(name) or keyword(os.path.basename(exe))
        if not key or name.endswith((".sh", ".py")):
            continue
        parent = _parent(pid)
        if parent:
            found[int(pid)] = (parent, {
                "pid": int(pid), "exe": exe, "arg0": args[0], "name": name,
                "key": key, "dir": config_dir(args)})
    return [p for pid, (parent, p) in sorted(
        found.items()) if parent not in found]


def _code(text):
    """a script without comments and without its OSD label"""
    return u"\n".join(
        x for x in text.splitlines()
        if not x.strip().startswith(("#", "OSD")))


def _mentions(code, word):
    return bool(word) and re.search(
        r"(?<![\w.+-])%s(?![\w+-]|\.\w)" % re.escape(word), code) is not None


def score(proc, code):
    """how well a process fits a script, 0 when it is not its own"""
    folder = re.search(r"(?:-c|--config-dir)[ =]?\"?(/[^\s\"';&]+)", code)
    if folder and proc["dir"] and "$" not in folder.group(1) and \
            folder.group(1).rstrip("/") != proc["dir"]:
        return 0    # same program, but another OSCam
    points = 0
    for path in (proc["exe"], proc["arg0"]):
        if path.startswith("/") and _mentions(code, path):
            points = 4
    if not points and (_mentions(code, proc["name"]) or
                       _mentions(code, os.path.basename(proc["exe"]))):
        points = 2
    if points and folder and proc["dir"]:
        points += 1
    return points


def image_cam(proc):
    """started by the softcam manager of the image?"""
    if (proc["exe"] + " " + proc["arg0"]).find(IMAGE_DIRS[0]) >= 0:
        return True
    done = set()
    for pattern in IMAGE_SCRIPTS:
        for path in glob(pattern):
            real = os.path.realpath(path)
            if real in done or not os.path.isfile(real):
                continue
            done.add(real)
            if score(proc, _code(_read(real))):
                return True
    return False


def owners(active=None, scripts=None, procs=None):
    """({cam_id: process}, [processes that are not of tvManager])

    active: the cam chosen in tvManager. It wins when more scripts start the
    same program.
    """
    scripts = camscripts() if scripts is None else scripts
    codes = dict((c, _code(_read(script_path(c)))) for c, label in scripts)
    labels = dict(scripts)
    mine, others = {}, []
    for proc in (processes() if procs is None else procs):
        best = None
        for cam, code in codes.items():
            points = score(proc, code)
            if points < 4 and IMAGE_DIRS[0] in proc["exe"]:
                points = 0      # the same name is not enough
            if points and cam not in mine:
                rank = (cam == active, points, cam)
                if best is None or rank > best:
                    best = rank
        # a script of the image that starts exactly this program wins over a
        # cam that was not chosen in tvManager
        if best and (best[0] or not image_cam(proc)):
            mine[best[2]] = proc
        else:
            others.append(proc)
    if active in codes and active not in mine:
        # a script that hides the name of its program in variables
        key = keyword(active) or keyword(labels[active])
        for proc in others:
            if proc["key"] == key and not image_cam(proc):
                mine[active] = proc
                others.remove(proc)
                break
    return mine, others
