# -*- coding: utf-8 -*-
# The guide: one entry for each topic, text divided in pages.

from . import _, paypal

CHARS = 46      # in a line, on the safe side
LINES = 21


def topics():
    """[(title, paragraphs)]; the last one is shown with the QR code"""
    return [
        (_("First steps"), [
            _("The list shows the cams found in /usr/camscript, one script for each cam."),
            _("OK or GREEN starts the cam under the cursor. If another cam of tvManager is running it is stopped first. If the cam is already running it is restarted."),
            _("RED stops it. The cam you chose is started again when the receiver starts."),
            _("If there is no cam, press YELLOW to download one."),
        ]),
        (_("Colours of the list"), [
            _("Green: started by tvManager and running."),
            _("Yellow: running, but started by the softcam manager of the image. tvManager shows it and does not touch it."),
            _("Red: it is the chosen cam, but it is not running. Look at its script and at its configuration."),
            _("Grey: installed, not running."),
        ]),
        (_("Two cams together"), [
            _("The image and tvManager can each start a cam. Two OSCam work together only if they have different folders and different ports: httpport, and the ports of the protocols."),
            _("If you need only one, switch off the one of the image in its softcam manager."),
        ]),
        (_("Keys"), [
            _("OK: start or restart\nRED: stop\nGREEN: start or restart\nYELLOW: download\nBLUE: information about the running cam\nMENU: all the commands\nINFO: this receiver and updates"),
            _("0: softcam keys\n1: CCcam info\n2: OSCam info\n3: NCam info\n4: create a backup\n5: restore a backup\n6: cleanup\n7: OSCam Tivusat codes\n8: this guide\n9: restart the GUI"),
        ]),
        (_("OSCam and NCam information"), [
            _("The same screen for both: readers, clients, log and memory. OK on a reader shows its entitlements, BLUE the whole log, MENU the ECM, the statistics and the settings."),
            _("Address, port and password are read from the configuration of the cam. In the settings you can write them by hand, for a cam on another receiver too."),
            _("If it does not connect: check that [webif] has httpport, and 127.0.0.1 in httpallowed."),
        ]),
        (_("Backup"), [
            _("It saves the configuration of CCcam, OSCam and NCam, SoftCam.Key and the chosen cam in /etc/tvManager/backup. The last 10 are kept."),
            _("After a restore, restart the cam to use the files."),
        ]),
        (_("If a cam does not start"), [
            _("Look at the version: the cam must be built for the processor of this receiver. INFO shows the architecture."),
            _("Start its script from telnet to read the error, for example:\n/usr/camscript/NAME.sh cam_up"),
            _("An error about libssl or libcrypto means that the cam wants another version of OpenSSL than the one of the image."),
        ]),
        (_("About"), [
            _("tvManager by Lululla. First skin by MMark. Cams of the online list by Levi45."),
            "github.com/OwnerPlugins/tvManager",
            paypal(),
        ]),
    ]


def wrap(text, chars=CHARS):
    rows = []
    for part in text.split("\n"):
        row = ""
        for word in part.split(" "):
            if row and len(row) + 1 + len(word) > chars:
                rows.append(row)
                row = word
            else:
                row = (row + " " + word) if row else word
        rows.append(row)
    return rows


def pages(paragraphs, lines=LINES):
    """texts of the pages; a paragraph is divided only when it is too long"""
    out, page = [], []
    for paragraph in paragraphs:
        rows = wrap(paragraph)
        if page and len(page) + 1 + len(rows) > lines:
            out.append(page)
            page = []
        if page:
            page.append("")
        page += rows
        while len(page) > lines:
            out.append(page[:lines])
            page = page[lines:]
    if page:
        out.append(page)
    return ["\n".join(x) for x in out] or [""]
