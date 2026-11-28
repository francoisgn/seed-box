#!/usr/bin/env python3
"""Build the two seedbox diagrams as .excalidraw files (light + dark).

Usage: python3 gen.py OUTDIR
Writes architecture.excalidraw, architecture-dark.excalidraw,
modules.excalidraw, modules-dark.excalidraw.
"""

import json
import random
import sys

LIGHT = {"bg": "#ffffff", "ink": "#1e1e1e", "muted": "#868e96"}
DARK = {"bg": "#0d1117", "ink": "#d0d7de", "muted": "#8b949e"}
# light fill -> dark fill (same hue, low luminance)
FILLS = {
    "blue": ("#a5d8ff", "#1b3a57"),
    "green": ("#b2f2bb", "#1d4428"),
    "teal": ("#c3fae8", "#143f37"),
    "red": ("#ffc9c9", "#562525"),
    "violet": ("#d0bfff", "#35275c"),
    "yellow": ("#ffec99", "#4a3f12"),
    "orange": ("#ffd8a8", "#563513"),
    "gray": ("#e9ecef", "#262c33"),
    "none": ("transparent", "transparent"),
}


class Scene:
    def __init__(self, dark):
        self.dark = dark
        self.pal = DARK if dark else LIGHT
        self.els = []
        self.n = 0
        self.rnd = random.Random(42)

    def _id(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def _base(self, kind, x, y, w, h, **kw):
        el = {
            "id": self._id(kind[:2]),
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

    def fill(self, name):
        return FILLS[name][1 if self.dark else 0]

    def text(self, x, y, s, size=16, align="left", w=None, color=None, container=None, valign="top"):
        lines = s.split("\n")
        h = len(lines) * size * 1.25
        if w is None:
            w = max(len(line) for line in lines) * size * 0.55
        el = self._base(
            "text",
            x,
            y,
            w,
            h,
            text=s,
            originalText=s,
            fontSize=size,
            fontFamily=1,
            textAlign=align,
            verticalAlign=valign,
            containerId=container,
            lineHeight=1.25,
            baseline=int(h - size * 0.3),
            strokeColor=color or self.pal["ink"],
        )
        return el

    def box(self, x, y, w, h, label="", fill="gray", size=16, dashed=False, ellipse=False, stroke=None, width=2):
        el = self._base(
            "ellipse" if ellipse else "rectangle",
            x,
            y,
            w,
            h,
            backgroundColor=self.fill(fill),
            strokeStyle="dashed" if dashed else "solid",
            strokeWidth=width,
            strokeColor=stroke or self.pal["ink"],
            roundness=None if ellipse else {"type": 3},
        )
        if label:
            nl = label.count("\n") + 1
            th = nl * size * 1.25
            t = self.text(
                x + 6, y + (h - th) / 2, label, size=size, align="center", w=w - 12, container=el["id"], valign="middle"
            )
            el["boundElements"].append({"type": "text", "id": t["id"]})
        return el

    def frame(self, x, y, w, h, title, size=20, fill="none"):
        el = self.box(x, y, w, h, fill=fill, dashed=True, stroke=self.pal["muted"])
        self.text(x + 14, y + 8, title, size=size, color=self.pal["muted"])
        return el

    def arrow(
        self, pts, label=None, lx=None, ly=None, size=14, both=False, dashed=False, start=None, end=None, lalign="left"
    ):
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
            strokeStyle="dashed" if dashed else "solid",
            roundness={"type": 2} if len(pts) == 2 else None,
            startBinding=None,
            endBinding=None,
        )
        for key, tgt in (("startBinding", start), ("endBinding", end)):
            if tgt is not None:
                el[key] = {"elementId": tgt["id"], "focus": 0, "gap": 4}
                tgt["boundElements"].append({"type": "arrow", "id": el["id"]})
        if label:
            self.text(lx, ly, label, size=size, align=lalign, color=self.pal["muted"] if False else self.pal["ink"])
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


def architecture(dark):
    s = Scene(dark)
    s.text(40, 24, "seedbox: system context", size=28)

    cfg = s.box(320, 70, 250, 70, "seedbox.toml\n+ env / *_FILE secrets", fill="gray", dashed=True)
    user = s.box(40, 250, 200, 90, "Browser (LAN)\ndashboard user", fill="blue", ellipse=True)
    plex = s.box(40, 520, 200, 80, "Plex\n(read-only)", fill="gray")
    ws = s.box(
        40, 650, 220, 90, "Workstation, no config\nseedbox make / disc\ntoolbox/", fill="gray", dashed=True, size=15
    )

    cont = s.frame(300, 190, 660, 450, "seedbox container (seedbox run)")
    srv = s.box(320, 250, 250, 80, "HTTP server\npages · live + write API", fill="blue")
    out = s.box(
        320,
        370,
        250,
        100,
        "output folder\nsnapshot.json · CSV histories\nindex / library / plex.html",
        fill="teal",
        size=15,
    )
    pan = s.box(320, 510, 250, 100, "side panels\nstatus · metrics · plex", fill="gray")
    act = s.box(690, 250, 250, 80, "write actions\n(LAN only, jobs)", fill="red")
    col = s.box(690, 370, 250, 100, "collector\nschedule or Collect now\ncorrelate · diagnose", fill="green")
    rel = s.box(690, 510, 250, 100, "release tools\nmatch · create\ncheck · upload", fill="violet")

    qbt = s.box(1080, 210, 240, 120, "qBittorrent\nWeb API v2", fill="yellow")
    xs = s.box(1080, 370, 240, 80, "cross-seed\n(cross-seed.db)", fill="yellow")
    prw = s.box(1080, 490, 240, 100, "Prowlarr\nindexers =\ndeclared trackers", fill="yellow")
    tmdb = s.box(1080, 630, 240, 60, "TMDB  (titles)", fill="gray")
    trk = s.box(1420, 210, 220, 410, "Private trackers\n\nTracker A\nTracker B\nTracker C\n...", fill="orange")

    s.box(300, 760, 1340, 180, fill="none", dashed=True, stroke=s.pal["muted"])
    s.text(314, 900, "Media disks: library mounted read-only in seedbox", size=20, color=s.pal["muted"])
    lib = s.box(330, 800, 440, 80, "library/Movies/Some.Entry/file.mkv", fill="gray", size=15)
    lnk = s.box(900, 800, 420, 80, ".cross-seed/tracker-a/Other.Name/x.mkv\n(link folder)", fill="gray", size=15)

    # config, user, plex, workstation
    s.arrow([(445, 140), (445, 190)], "load + validate", 455, 152, start=cfg, end=cont)
    s.arrow([(240, 295), (320, 290)], "pages,\n/api", 250, 245, start=user, end=srv)
    s.arrow([(320, 560), (240, 560)], "reads", 252, 566, start=pan, end=plex)
    s.arrow([(140, 650), (140, 600)], "disc: clips,\nssh copy, tags", 150, 606, start=ws, end=plex)
    # inside the container
    s.arrow([(445, 330), (445, 370)], "serves", 455, 340, start=srv, end=out)
    s.arrow([(570, 290), (690, 290)], "POST\n/api/action", 590, 250, start=srv, end=act)
    s.arrow([(690, 420), (570, 420)], "snapshot\n+ pages", 590, 378, start=col, end=out)
    # collector -> services
    s.arrow([(940, 385), (1080, 315)], "torrents\n+ files", 1005, 368, start=col, end=qbt)
    s.arrow([(940, 420), (1080, 410)], "reads a copy", 970, 418, start=col, end=xs)
    s.arrow([(940, 455), (1080, 520)], "indexers", 1000, 452, start=col, end=prw)
    s.arrow([(940, 280), (1080, 280)], "move · recheck\ninject · strip", 955, 240, start=act, end=qbt)
    s.arrow([(940, 560), (1080, 560)], "search", 985, 538, start=rel, end=prw)
    s.arrow([(940, 600), (1080, 655)], "titles", 975, 628, start=rel, end=tmdb)
    # services among themselves
    s.arrow([(1200, 370), (1200, 330)], "injects", 1210, 338, start=xs, end=qbt)
    s.arrow([(1200, 450), (1200, 490)], "Torznab", 1210, 458, start=xs, end=prw)
    s.arrow([(1320, 540), (1420, 540)], "search", 1340, 515, start=prw, end=trk)
    s.arrow([(1320, 260), (1420, 260)], "announce\n+ seed", 1335, 216, both=True, start=qbt, end=trk)
    # upload path, below the services
    s.arrow(
        [(815, 610), (815, 725), (1530, 725), (1530, 620)],
        "upload (API described in config)",
        1000,
        732,
        start=rel,
        end=trk,
    )
    # filesystem
    s.arrow([(690, 455), (630, 455), (630, 800)], "stat files\n-> (dev, ino)\nindex", 640, 650, start=col, end=lib)
    s.arrow(
        [(1320, 300), (1370, 300), (1370, 840), (1320, 840)], "seeds the\nlinked files", 1378, 640, start=qbt, end=lnk
    )
    s.arrow([(770, 840), (900, 840)], "same inode\n(hardlink)", 790, 798, both=True, dashed=True, start=lib, end=lnk)
    return s.doc()


def modules(dark):
    s = Scene(dark)
    s.text(40, 20, "seedbox/ package: module map", size=28)
    gx = [40, 380, 720, 1060, 1400]  # group x, width 290
    GW, BW = 290, 250
    GT, GB = 230, 640

    def mod(c, y, label, fill, h=56, x=None, w=BW, size=16):
        return s.box(x if x is not None else gx[c] + 20, y, w, h, label, fill=fill, size=size)

    main = s.box(40, 90, 110, 50, "__main__", fill="blue")
    cli = s.box(
        180,
        75,
        1510,
        85,
        "cli.py   commands: collect · check · status · run · match"
        " · make · disc\nHTTP handler (_Handler) + service loop"
        " (_Service)",
        fill="blue",
        size=18,
    )
    s.arrow([(150, 115), (180, 115)], start=main, end=cli)

    titles = ["Output", "Collection", "Live + write", "Release tools", "Workstation side"]
    frames = [s.frame(x, GT, GW, GB - GT, t) for x, t in zip(gx, titles, strict=True)]
    s.text(gx[4] + 14, GT + 36, "routed first, no config", size=14, color=s.pal["muted"])

    # Output
    rep = mod(0, 280, "report.py\nsnapshot files, histories", "teal")
    dash = mod(0, 352, "dashboard.py\npage skeletons + data", "teal")
    web = mod(0, 424, "web/\napp.js · app.css\nupload.js · plex.js", "teal", h=80)
    s.arrow([(185, 336), (185, 352)], start=rep, end=dash)
    s.arrow([(185, 408), (185, 424)], start=dash, end=web)
    s.text(
        gx[0] + 20,
        520,
        "static HTML pages,\ndata embedded as JSON,\ncharts computed in app.js",
        size=14,
        color=s.pal["muted"],
    )

    # Collection
    col = mod(1, 280, "collect.py\ncorrelate · diagnose", "green")
    lib = mod(1, 352, "library.py\nentries + inode index", "green")
    tit = mod(1, 424, "titles.py\nname -> title, year, ep.", "green")
    s.arrow([(525, 336), (525, 352)], start=col, end=lib)
    s.arrow([(525, 408), (525, 424)], start=lib, end=tit)
    s.text(gx[1] + 20, 520, "disk + qBittorrent + Prowlarr\n+ cross-seed -> snapshot", size=14, color=s.pal["muted"])
    s.arrow([(400, 300), (310, 300)], "snapshot", 318, 268, start=col, end=rep)

    # Live + write
    act = mod(2, 280, "actions.py\nwrites via qBittorrent", "red")
    sta = mod(2, 352, "status.py\nqBittorrent activity", "red")
    met = mod(2, 424, "metrics.py\nhost + qbt samples", "red")
    s.arrow([(865, 352), (865, 336)], start=sta, end=act)
    s.arrow([(740, 300), (650, 300)], "validates\nvs snapshot", 652, 310, start=act, end=col)

    # Release tools
    upl = mod(3, 280, "upload.py\nchecks + upload API", "violet")
    cre = mod(3, 352, "create.py\nnew .torrent, seed it", "violet")
    mat = mod(3, 424, "match.py\nrelease matching", "violet")
    nfo = mod(3, 500, "nfo.py\n.nfo text", "violet", x=1080, w=118)
    tfi = mod(3, 500, "torrentfile.py\nbencode, proof", "violet", x=1210, w=122, size=14)
    s.arrow([(1205, 336), (1205, 352)], start=upl, end=cre)
    s.arrow([(1205, 408), (1205, 424)], start=cre, end=mat)
    s.arrow([(1160, 480), (1139, 500)], start=mat, end=nfo)
    s.arrow([(1250, 480), (1271, 500)], start=mat, end=tfi)
    s.arrow([(1080, 390), (990, 315)], "inject\n· seed", 1000, 362, start=cre, end=act)

    # Workstation
    mk = mod(4, 352, "make.py\n.torrent + .nfo, any path", "orange")
    mod(4, 424, "disc.py\nPlex disc placeholders", "orange")
    s.arrow([(1420, 380), (1330, 380)], "reuses", 1345, 356, start=mk, end=cre)
    s.text(gx[4] + 20, 500, "disc: yt-dlp + ffmpeg,\nssh copy, Plex API", size=14, color=s.pal["muted"])

    # cli -> groups
    labels = [
        "report.write",
        "collect.run",
        "/api/action,\nstatus, metrics",
        "match, create,\ncheck, upload",
        "make, disc",
    ]
    for i, (x, lab) in enumerate(zip(gx, labels, strict=True)):
        cx = x + GW / 2
        s.arrow([(cx, 160), (cx, GT)], lab, cx + 10, 172, start=cli, end=frames[i])

    # External API clients
    s.box(210, 680, 1110, 130, fill="none", dashed=True, stroke=s.pal["muted"])
    s.text(224, 784, "External API clients", size=16, color=s.pal["muted"])
    xsd = mod(0, 715, "crossseed.py\ncross-seed.db copy", "yellow", x=230, w=170)
    prw = mod(0, 715, "prowlarr.py\nindexers, search", "yellow", x=415, w=165)
    qbt = mod(0, 715, "qbittorrent.py\nWeb API v2", "yellow", x=600, w=190)
    plx = mod(0, 715, "plex.py\nPlex page data", "yellow", x=860, w=170)
    tmd = mod(0, 715, "tmdb.py\nfilm titles", "yellow", x=1120, w=170)
    s.arrow([(390, GB), (390, 715)], start=frames[1], end=xsd)
    s.arrow([(495, GB), (495, 715)], start=frames[1], end=prw)
    s.arrow([(640, GB), (640, 715)], start=frames[1], end=qbt)
    s.arrow([(750, GB), (750, 715)], start=frames[2], end=qbt)
    s.arrow([(950, 480), (950, 715)], start=met, end=plx)
    s.arrow([(1200, GB), (1200, 715)], start=frames[3], end=tmd)
    s.arrow(
        [(1075, GB), (1075, 845), (495, 845), (495, 771)],
        "search a release on each indexer",
        620,
        851,
        start=frames[3],
        end=prw,
    )

    # Foundation
    s.frame(40, 890, 1650, 110, "Foundation: imported by most modules (arrows omitted)", size=16)
    found = [
        ("config.py\nTOML + env, path mapping", 250),
        ('schedule.py\n"HH:MM" schedules', 200),
        ("api.py\nurllib JSON helper", 200),
        ("ui.py\ncolours, spinner", 180),
        ("trackers.py\nURL -> tracker key", 210),
    ]
    x = 60
    for lab, w in found:
        mod(0, 925, lab, "gray", x=x, w=w)
        x += w + 30
    return s.doc()


def main():
    out = sys.argv[1]
    for name, fn in (("architecture", architecture), ("modules", modules)):
        for dark, suffix in ((False, ""), (True, "-dark")):
            with open(f"{out}/{name}{suffix}.excalidraw", "w") as f:
                json.dump(fn(dark), f, indent=1)


if __name__ == "__main__":
    main()
