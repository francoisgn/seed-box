#!/usr/bin/env python3
"""Build the two README diagrams as .excalidraw files (light + dark).

Usage: python3 gen.py OUTDIR
Writes functional (how a library gets seeded) and architecture (what seedbox is
made of), each as NAME.excalidraw and NAME-dark.excalidraw. Layout as code:
fixed coordinates, fixed seeds, so a second run gives the same files.
"""

import json
import random
import sys

LIGHT = {"bg": "#ffffff", "ink": "#1e1e1e", "muted": "#6b737c", "stop": "#c92a2a"}
DARK = {"bg": "#0d1117", "ink": "#d0d7de", "muted": "#8b949e", "stop": "#ff8787"}
# light fill -> dark fill (same hue, low luminance)
FILLS = {
    "blue": ("#a5d8ff", "#1b3a57"),
    "green": ("#b2f2bb", "#1d4428"),
    "teal": ("#c3fae8", "#143f37"),
    "red": ("#ffc9c9", "#562525"),
    "violet": ("#d0bfff", "#35275c"),
    "yellow": ("#ffec99", "#4a3f12"),
    "gray": ("#e9ecef", "#262c33"),
    "none": ("transparent", "transparent"),
}
EXCALIFONT = 5
CHAR_W = 0.5  # average glyph width / font size, enough to size free text


class Scene:
    def __init__(self, dark):
        self.dark = dark
        self.pal = DARK if dark else LIGHT
        self.els = []
        self.n = 0
        self.rnd = random.Random(42)

    def _base(self, kind, x, y, w, h, **kw):
        self.n += 1
        el = {
            "id": f"{kind[:2]}{self.n}",
            "type": kind,
            "x": x,
            "y": y,
            "width": w,
            "height": h,
            "angle": 0,
            "strokeColor": self.pal["ink"],
            "backgroundColor": "transparent",
            "fillStyle": "solid",
            "strokeWidth": 2,
            "strokeStyle": "solid",
            "roughness": 1,
            "opacity": 100,
            "groupIds": [],
            "frameId": None,
            "roundness": None,
            "seed": self.rnd.randint(1, 2**31 - 1),
            "version": 1,
            "versionNonce": self.rnd.randint(1, 2**31 - 1),
            "isDeleted": False,
            "boundElements": [],
            "updated": 1,
            "link": None,
            "locked": False,
        }
        el.update(kw)
        self.els.append(el)
        return el

    def text(self, x, y, s, size=20, align="left", w=None, color=None, container=None, valign="top"):
        lines = s.split("\n")
        h = len(lines) * size * 1.25
        if w is None:
            w = max(len(line) for line in lines) * size * CHAR_W
        return self._base(
            "text",
            x,
            y,
            w,
            h,
            text=s,
            originalText=s,
            fontSize=size,
            fontFamily=EXCALIFONT,
            textAlign=align,
            verticalAlign=valign,
            containerId=container,
            lineHeight=1.25,
            autoResize=True,
            strokeColor=self.pal.get(color, color) or self.pal["ink"],
        )

    def note(self, x, y, s, size=18, color="muted"):
        return self.text(x, y, s, size=size, color=color)

    def box(self, x, y, w, h, label="", fill="gray", size=20, dashed=False, ellipse=False, stroke=None, width=2):
        el = self._base(
            "ellipse" if ellipse else "rectangle",
            x,
            y,
            w,
            h,
            backgroundColor=FILLS[fill][1 if self.dark else 0],
            strokeStyle="dashed" if dashed else "solid",
            strokeWidth=width,
            strokeColor=self.pal.get(stroke, stroke) or self.pal["ink"],
            roundness=None if ellipse else {"type": 3},
        )
        if label:
            th = (label.count("\n") + 1) * size * 1.25
            t = self.text(
                x + 6, y + (h - th) / 2, label, size=size, align="center", w=w - 12, container=el["id"], valign="middle"
            )
            el["boundElements"].append({"type": "text", "id": t["id"]})
        return el

    def frame(self, x, y, w, h, title, size=22, stroke="muted", width=2):
        el = self.box(x, y, w, h, fill="none", stroke=stroke, width=width)
        self.text(x + 14, y + 10, title, size=size, color=stroke)
        return el

    def arrow(self, pts, both=False, dashed=False, start=None, end=None, color=None):
        x0, y0 = pts[0]
        rel = [[px - x0, py - y0] for px, py in pts]
        xs = [p[0] for p in rel]
        ys = [p[1] for p in rel]
        el = self._base(
            "arrow",
            x0,
            y0,
            max(xs) - min(xs),
            max(ys) - min(ys),
            points=rel,
            lastCommittedPoint=None,
            startArrowhead="arrow" if both else None,
            endArrowhead="arrow",
            elbowed=False,
            strokeStyle="dashed" if dashed else "solid",
            strokeColor=self.pal.get(color, color) or self.pal["ink"],
            roundness={"type": 2} if len(pts) == 2 else None,
            startBinding=None,
            endBinding=None,
        )
        for key, tgt in (("startBinding", start), ("endBinding", end)):
            if tgt is not None:
                el[key] = {"elementId": tgt["id"], "focus": 0, "gap": 4}
                tgt["boundElements"].append({"type": "arrow", "id": el["id"]})
        return el

    def doc(self):
        return {
            "type": "excalidraw",
            "version": 2,
            "source": "https://excalidraw.com",
            "elements": self.els,
            "appState": {"viewBackgroundColor": self.pal["bg"], "gridSize": None},
            "files": {},
        }


def functional(dark):
    """From what is on disk and in qBittorrent to a fix, with the checks on the way."""
    s = Scene(dark)
    s.text(40, 20, "seedbox: how a library gets seeded on every tracker", size=30)
    s.note(40, 66, "solid: done by seedbox · dashed: outside it")

    sources = (
        "Media folders\nlibrary and torrent data",
        "qBittorrent\ntorrents and their files",
        "Prowlarr (optional)\nyour trackers",
    )
    tops = [s.box(40 + i * 300, 110, 270, 84, lab, fill="gray", dashed=True) for i, lab in enumerate(sources)]
    collect = s.box(
        40,
        256,
        870,
        88,
        "1 · Collect, on schedule or on demand\ntorrents matched to library files by inode, not by name",
        "green",
    )
    for i, top in enumerate(tops):
        s.arrow([(175 + i * 300, 194), (175 + i * 300, 256)], start=top, end=collect)
    s.text(188, 212, "read", size=18)

    dash = s.box(40, 406, 500, 88, "2 · Dashboard\ncoverage per tracker, problems, fixes", "teal")
    you = s.box(660, 400, 250, 100, "You\nin a browser", "blue", dashed=True, ellipse=True)
    s.arrow([(290, 344), (290, 406)], start=collect, end=dash)
    s.arrow([(540, 450), (660, 450)], start=dash, end=you)
    s.text(566, 418, "shows", size=18)

    gate = s.box(
        40, 566, 870, 84, "3 · Are actions switched on?\noff by default: the dashboard then only reads", "yellow"
    )
    s.arrow([(785, 500), (785, 566)], start=you, end=gate)
    s.text(692, 520, "choose", size=18)

    fixes = (
        (
            "Fix a torrent\n\nmove, recheck, start,\nstrip trackers, remove\n\ncheck: the request is\nvalidated again",
            "red",
        ),
        (
            "Find it under\nanother name\n\nsame size on a tracker\n\ncheck: pieces hashed\nfrom the local file",
            "violet",
        ),
        (
            "Share it where\nit is missing\n\nmakes .torrent and .nfo\n"
            "\ncheck: API upload only\nafter a tracker search",
            "violet",
        ),
    )
    boxes = [s.box(40 + i * 300, 714, 270, 196, lab, fill, size=19) for i, (lab, fill) in enumerate(fixes)]
    qbt = s.box(40, 974, 870, 88, "4 · qBittorrent applies the change\nand seeds on your trackers", "gray", dashed=True)
    for i, b in enumerate(boxes):
        x = 175 + i * 300
        s.arrow([(x, 650), (x, 714)], start=gate, end=b)
        s.arrow([(x, 910), (x, 974)], start=b, end=qbt)
    s.text(188, 670, "yes", size=18)
    s.note(40, 1080, "The next collection shows the result.")
    return s.doc()


def architecture(dark):
    """Folders and files, CI, the image, the container and what it talks to."""
    s = Scene(dark)
    s.text(40, 20, "seedbox: what it is made of", size=30)
    s.note(40, 66, "solid: in this repository · dashed: outside it")

    s.frame(40, 106, 900, 266, "This repository")
    pkg = s.box(60, 154, 400, 84, "seedbox/ · Dockerfile · tests/\nPython, standard library only", "blue")
    ci = s.box(60, 270, 400, 84, ".github/workflows/\nCI, image scan, release", "yellow")
    s.box(520, 154, 400, 84, "toolbox/ · seedbox make, disc\nrun outside the service", "gray")
    dep = s.box(520, 270, 400, 84, "deploy/deploy.sh\ncompose, config and .env templates", "green")
    s.arrow([(260, 238), (260, 270)], start=pkg, end=ci)

    img = s.box(60, 446, 400, 70, "Container image on ghcr.io", "gray", dashed=True)
    s.arrow([(260, 354), (260, 446)], start=ci, end=img)
    s.text(274, 388, "version tag", size=18)

    cont = s.frame(40, 580, 900, 404, "seedbox container, on your Docker host")
    s.arrow([(260, 516), (260, 580)], start=img, end=cont)
    s.text(274, 534, "pull", size=18)
    s.arrow([(720, 354), (720, 580)], start=dep, end=cont)
    s.text(734, 446, "over SSH", size=18)

    cli = s.box(
        60,
        630,
        860,
        84,
        "cli.py · status.py · metrics.py · plex.py\nweb server, API, live panels, collection schedule",
        "blue",
    )
    col = s.box(60, 760, 400, 84, "collect.py · library.py\nmatch torrents and files by inode", "green")
    out = s.box(60, 880, 400, 84, "report.py · dashboard.py · web/\nsnapshot and pages, in /data", "teal")
    act = s.box(520, 760, 400, 84, "actions.py\nvalidated changes, list of jobs", "red")
    rel = s.box(520, 880, 400, 84, "match.py · create.py · upload.py\nrelease tools", "violet")
    s.arrow([(260, 714), (260, 760)], start=cli, end=col)
    s.arrow([(260, 844), (260, 880)], start=col, end=out)
    s.arrow([(720, 714), (720, 760)], start=cli, end=act)
    s.arrow([(490, 714), (490, 922), (520, 922)], start=cli, end=rel)

    services = (
        "Media folders\nread-only, except\n.cross-seed",
        "qBittorrent\nreads, and every\nchange to a torrent",
        "Prowlarr (optional)\nyour trackers,\nrelease search",
        "Also optional\ncross-seed, Plex,\nTMDB, upload API",
    )
    for i, lab in enumerate(services):
        x = 40 + i * 230
        b = s.box(x, 1046, 210, 104, lab, "gray", dashed=True, size=19)
        s.arrow([(x + 105, 984), (x + 105, 1046)], start=cont, end=b)
    return s.doc()


def main():
    out = sys.argv[1]
    for name, fn in (("functional", functional), ("architecture", architecture)):
        for dark, suffix in ((False, ""), (True, "-dark")):
            with open(f"{out}/{name}{suffix}.excalidraw", "w") as f:
                json.dump(fn(dark), f, indent=1)
                f.write("\n")


if __name__ == "__main__":
    main()
