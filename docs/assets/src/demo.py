#!/usr/bin/env python3
"""Dashboard with made-up data, for screenshots (docs/assets/dashboard.png).

Usage: python3 docs/assets/src/demo.py OUTDIR [--png FILE]
Builds a small fake library (sparse files, placeholder titles) in a temporary
folder, a fake qBittorrent and Prowlarr with three placeholder trackers, runs
a real collection and writes the pages to OUTDIR. With --png, headless Chrome
($CHROME, else the macOS default) renders index.html to FILE.
No network, no real tracker or title: safe for a public repository.
"""

import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))

from seedbox import collect, config, report, ui  # noqa: E402

TRACKERS = ["tracker-a.example", "tracker-b.example", "tracker-c.example"]
GB = 1024**3
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def sparse(path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.truncate(size)


class FakeQbt:
    def __init__(self, torrents, files, trackers):
        self._t, self._f, self._tr = torrents, files, trackers

    def torrents(self):
        return self._t

    def files(self, h):
        return [{"name": n} for n in self._f[h]]

    def trackers(self, h):
        return [{"url": u, "status": 2, "msg": ""} for u in self._tr[h]]

    def piece_states(self, h):
        return []

    def categories(self):
        return {"movies": {}, "tv": {}}


def build(root):
    rnd = random.Random(42)
    movies, shows = os.path.join(root, "movies"), os.path.join(root, "shows")
    torrents, files, trackers = [], {}, {}
    now = int(time.time())
    n = 0

    def add(save, name, rel_files, size, keys, progress=1.0, state="stalledUP"):
        nonlocal n
        for key in keys:
            n += 1
            h = f"{n:040x}"
            up = int(size * rnd.uniform(0.2, 4.0)) if progress == 1 else 0
            torrents.append(
                {
                    "hash": h,
                    "name": name,
                    "save_path": save,
                    "content_path": os.path.join(save, name),
                    "progress": progress,
                    "state": state if progress == 1 else "downloading",
                    "size": size,
                    "uploaded": up,
                    "downloaded": size,
                    "ratio": up / size,
                    "added_on": now - rnd.randint(1, 700) * 86400,
                    "seeding_time": rnd.randint(1, 500) * 86400,
                    "category": "movies" if save == movies else "tv",
                    "tracker": f"https://{key}/announce/x",
                    "num_complete": rnd.randint(1, 40),
                    "num_incomplete": 0,
                    "amount_left": int(size * (1 - progress)),
                    "availability": -1,
                    "auto_tmm": False,
                }
            )
            files[h] = rel_files
            trackers[h] = [f"https://{key}/announce/x"]

    for i in range(1, 49):
        name = f"Some.Film.{i:02d}.{rnd.choice([1998, 2004, 2011, 2016, 2021])}.1080p"
        size = rnd.randint(4, 18) * GB
        sparse(os.path.join(movies, name, f"{name}.mkv"), size)
        r = rnd.random()
        if r < 0.55:
            keys = TRACKERS
        elif r < 0.85:
            keys = rnd.sample(TRACKERS, rnd.randint(1, 2))
        elif r < 0.92:
            keys = []
        else:
            add(movies, name, [f"{name}/{name}.mkv"], size, [TRACKERS[0]], progress=0.6)
            continue
        add(movies, name, [f"{name}/{name}.mkv"], size, keys)
    for s in range(1, 7):
        for season in (1, 2):
            show, name = f"Some.Show.{s}", f"S{season:02d}"
            rel = [f"{name}/Some.Show.{s}.S{season:02d}E{e:02d}.1080p.mkv" for e in range(1, 9)]
            for f in rel:
                sparse(os.path.join(shows, show, f), 2 * GB)
            add(os.path.join(shows, show), name, rel, 16 * GB, TRACKERS if (s + season) % 3 else TRACKERS[:2])
    return movies, shows, FakeQbt(torrents, files, trackers)


def indexers():
    return {
        key: {
            "id": i + 1,
            "name": f"Tracker {'ABC'[i]}",
            "enabled": True,
            "privacy": "private",
            "failing": False,
            "queries": 100 * (i + 1),
            "grabs": 20 * (i + 1),
            "failed": 0,
        }
        for i, key in enumerate(TRACKERS)
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--png")
    ap.add_argument("--hide", default="attention", help="comma-separated section ids left out of the PNG")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        movies, shows, qbt = build(tmp)
        env = {"SEEDBOX_ROOTS": f"{movies},{shows}", "SEEDBOX_OUTPUT_DIR": os.path.abspath(args.out)}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(config, "DEFAULT_PATHS", ()):
            cfg = config.load()
        cfg.prowlarr_url = "http://prowlarr.invalid"
        with (
            mock.patch.object(collect, "QbtClient", lambda *a, **k: qbt),
            mock.patch.object(collect.prowlarr, "ProwlarrClient", lambda *a, **k: None),
            mock.patch.object(collect.prowlarr, "indexers", lambda *a, **k: indexers()),
        ):
            snap = collect.run(cfg, ui)
        report.write(cfg, snap)
    page = os.path.join(os.path.abspath(args.out), "index.html")
    print(page)
    if args.png:
        # Screenshot copy: sections with nothing to show (no warning in a demo) left out.
        shot = os.path.join(os.path.abspath(args.out), "_shot.html")
        hide = ",".join(f"#{s.strip()}" for s in args.hide.split(",") if s.strip())
        with open(page, encoding="utf-8") as src, open(shot, "w", encoding="utf-8") as dst:
            html = src.read()
            if hide:
                html = html.replace("</head>", f"<style>{hide}{{display:none!important}}</style></head>", 1)
            dst.write(html)
        # Own throwaway profile: works while a regular Chrome is open.
        profile = tempfile.mkdtemp(prefix="seedbox-demo-chrome-")
        started = time.time()
        result = subprocess.run(
            [
                CHROME,
                "--headless",
                f"--user-data-dir={profile}",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--window-size=1440,1200",
                "--virtual-time-budget=5000",
                f"--screenshot={os.path.abspath(args.png)}",
                "file://" + shot,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        shutil.rmtree(profile, ignore_errors=True)
        # Chrome may exit non-zero on display noise (screen asleep) yet write the
        # file: judge by the file, not the exit code.
        png = os.path.abspath(args.png)
        if not os.path.exists(png) or os.path.getmtime(png) < started:
            sys.exit(f"screenshot failed (exit {result.returncode}):\n{result.stderr[-2000:]}")
        print(args.png)


if __name__ == "__main__":
    main()
