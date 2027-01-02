# -*- coding: utf-8 -*-
# Start and stop of the cams. It takes some seconds: always in a thread.

import time

from os import chmod, remove, stat
from os.path import exists
from subprocess import call, DEVNULL

from . import ECM_INFO
from . import plugin as base
from .data import camproc
from .data.camscripts import script_path


def cam_script(cam, action):
    """the script stays in the background: some of them never end"""
    path = script_path(cam)
    for name in (path, "/usr/bin/" + cam):
        try:
            if not stat(name).st_mode & 0o100:
                chmod(name, 0o755)
        except OSError:
            pass
    call(["/bin/sh", "-c", 'cd /; "$0" "$1" >/dev/null 2>&1 &', path, action],
         stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL, close_fds=True,
         start_new_session=True)


def is_running(cam, active=None):
    return cam in camproc.owners(active or cam)[0]


def wait_cam(cam, wanted, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if is_running(cam) == wanted:
            return True
        time.sleep(0.5)
    return is_running(cam) == wanted


def start_cam(cam, before):
    """start or restart cam; before is the one that tvManager used until now.
    True when its process is there"""
    if before and before != cam and exists(script_path(before)):
        cam_script(before, "cam_down")
        wait_cam(before, False, 6)
    if is_running(cam, cam):
        cam_script(cam, "cam_res")
        time.sleep(2)
    else:
        cam_script(cam, "cam_up")
    base.save_active_cam(cam)
    if not wait_cam(cam, True, 10):
        return False
    time.sleep(1)       # a wrong program starts and ends at once
    return is_running(cam)


def stop_cam(cam, chosen):
    """True when its process is gone"""
    if exists(script_path(cam)):
        cam_script(cam, "cam_down")
    if cam == chosen:
        base.save_active_cam("")
    gone = wait_cam(cam, False, 8)
    try:
        remove(ECM_INFO)
    except OSError:
        pass
    return gone
