#!/usr/bin/env python3
"""Recheck an upload kit (.torrent files waiting for a manual upload) against a tracker.

A kit is a snapshot: between the day it is built and the day each release is
uploaded, cross-seed may inject the tracker's own copy, or someone else may
upload it. Run this right before an upload session.

For each .torrent in KIT (recursive):
  1. qBittorrent: a torrent of that tracker (announce host or save path) with
     the same total size, or holding files of the same sizes as all the kit's
     video files (> 100 MB) -> dupe, already seeded there; only some of them
     (episodes of a pack) -> warn.
  2. Prowlarr (optional): search the tracker's indexer by title and year; a
     result with the same total or video size -> dupe; same title, year and
     resolution (when both names give one) within 10 % of the size -> warn (maybe the same video in
     another container: only the tracker's own content check can tell, look
     by hand). Other versions of the film are not reported. The first search
     Prowlarr refuses (indexer query limit) stops the searches for this run.

Statuses: ok (nothing found), warn (check by hand), dupe, skip (not searched). Exit 1 when a dupe
is found. Read-only unless --move-to: then each dupe's .torrent and its .nfo
sidecar move into that folder (never deleted, never overwritten).

Usage: recheck.py --announce HOST [--announce HOST] [--save-path-part PART]
                  [--prowlarr-indexer ID] [--max-queries N] [--delay S]
                  [--move-to DIR] [--tsv FILE] KIT

Environment (wins over --seedbox-config):
  QBT_URL, QBT_USER, QBT_PASSWORD or QBT_PASSWORD_CMD   qBittorrent WebUI
  PROWLARR_URL, PROWLARR_API_KEY or PROWLARR_API_KEY_CMD (only with --prowlarr-indexer)

--seedbox-config DIR (default ~/.config/seedbox when it exists): the seedbox
deployment config folder. Its deploy.conf gives the *_PASSWORD_CMD / *_API_KEY_CMD
settings (KEY=value lines, `include` followed), and the seedbox.toml it names
(SEEDBOX_TOML, default seedbox.toml) gives the qBittorrent and Prowlarr URLs and
the qBittorrent user.
"""

import argparse
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

MIN_VIDEO = 100 * 1000 * 1000  # files below this are sidecars (nfo, srt, jpg)

if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
    COLORS = {
        "ok": "\033[32m",
        "warn": "\033[33m",
        "dupe": "\033[31m",
        "ko": "\033[31m",
        "info": "\033[34m",
        "skip": "\033[34m",
    }
    RESET = "\033[0m"
else:
    COLORS, RESET = {}, ""


def say(status, text):
    stream = sys.stderr if status == "ko" else sys.stdout
    print(f"{COLORS.get(status, '')}{status:<5}{RESET} {text}", file=stream, flush=True)


def die(text):
    say("ko", text)
    sys.exit(2)


# --- .torrent reading (bencode, info dict only) ---------------------------------


def bdecode(data, i=0):
    c = data[i : i + 1]
    if c == b"i":
        end = data.index(b"e", i)
        return int(data[i + 1 : end]), end + 1
    if c == b"l":
        out, i = [], i + 1
        while data[i : i + 1] != b"e":
            v, i = bdecode(data, i)
            out.append(v)
        return out, i + 1
    if c == b"d":
        out, i = {}, i + 1
        while data[i : i + 1] != b"e":
            k, i = bdecode(data, i)
            v, i = bdecode(data, i)
            out[k] = v
        return out, i + 1
    colon = data.index(b":", i)
    n = int(data[i:colon])
    return data[colon + 1 : colon + 1 + n], colon + 1 + n


def read_torrent(path):
    with open(path, "rb") as handle:
        meta, _ = bdecode(handle.read())
    info = meta[b"info"]
    name = info.get(b"name.utf-8", info[b"name"]).decode("utf-8", "replace")
    sizes = [f[b"length"] for f in info[b"files"]] if b"files" in info else [info[b"length"]]
    return {"name": name, "total": sum(sizes), "videos": {s for s in sizes if s > MIN_VIDEO}}


# --- title and year from a release name ---------------------------------------

YEAR = re.compile(r"^(19[2-9]\d|20[0-4]\d)$")
STOP = re.compile(
    r"^(s\d{1,2}(e\d{1,3})?|\d{3,4}p|multi|french|truefrench|vff|vfq|vfi|vof|vostfr|integrale|complete|bluray|web|webrip|hdtv|dvdrip)$",
    re.I,
)


def title_year(name):
    base = re.sub(r"\.(mkv|mp4|avi|m2ts|ts)$", "", name, flags=re.I)
    words = [w for w in re.split(r"[ ._\-\[\]()]+", base) if w]
    head = []
    for w in words:
        if STOP.match(w):
            break
        head.append(w)
    # The last year before the tags is the release year: "Film 1984 2020" is (Film 1984, 2020).
    for i in range(len(head) - 1, 0, -1):
        if YEAR.match(head[i]):
            return " ".join(head[:i]), head[i]
    return " ".join(head), ""


RES = re.compile(r"(?<![0-9])(480|576|720|1080|2160)[pi]", re.I)
CLOSE = 0.10  # same video in another container: sizes within 10 %


def resolution(name):
    found = RES.search(name)
    return found.group(1) if found else ""


def norm(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())


# --- secrets and HTTP ----------------------------------------------------------


CONFIG_KEYS = ("QBT_PASSWORD", "QBT_PASSWORD_CMD", "PROWLARR_API_KEY", "PROWLARR_API_KEY_CMD")


def unquote(value):
    """Drop one pair of matching surrounding quotes, nothing else (a command may end with a quote)."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def read_deploy_conf(path, depth=0):
    """KEY=value settings of a seedbox deploy.conf, includes followed (relative to the including file)."""
    out = {}
    if depth > 8:
        die(f"{path}: include nesting too deep")
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if re.match(r"include\s", line):
                inc = os.path.expanduser(unquote(line[len("include") :].strip()))
                out.update(read_deploy_conf(os.path.join(os.path.dirname(path), inc), depth + 1))
            elif "=" in line:
                key, value = line.split("=", 1)
                out[key.strip()] = unquote(value.strip())
    return out


def load_seedbox_config(folder):
    """Fill the environment from a seedbox config folder; variables already set win."""
    conf_path = os.path.join(folder, "deploy.conf")
    conf = read_deploy_conf(conf_path) if os.path.isfile(conf_path) else {}
    for key in CONFIG_KEYS:
        if conf.get(key):
            os.environ.setdefault(key, conf[key])
    toml_path = os.path.join(folder, conf.get("SEEDBOX_TOML") or "seedbox.toml")
    if os.path.isfile(toml_path):
        with open(toml_path, "rb") as handle:
            cfg = tomllib.load(handle)
        qbt, prowlarr = cfg.get("qbittorrent", {}), cfg.get("prowlarr", {})
        for key, value in (
            ("QBT_URL", qbt.get("url")),
            ("QBT_USER", qbt.get("username")),
            ("PROWLARR_URL", prowlarr.get("url")),
        ):
            if value:
                os.environ.setdefault(key, value)


def secret(var):
    if os.environ.get(var):
        return os.environ[var]
    cmd = os.environ.get(var + "_CMD")
    if cmd:
        done = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if done.returncode:
            die(f"{var}_CMD failed (exit {done.returncode}): {done.stderr.strip()[:200]}")
        return done.stdout.strip()
    return ""


class Qbt:
    def __init__(self, url, user, password):
        self.url = url.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        body = urllib.parse.urlencode({"username": user, "password": password}).encode()
        req = urllib.request.Request(self.url + "/api/v2/auth/login", data=body, headers={"Referer": self.url})
        # Recent versions answer 204 with no body, older ones "Ok."; refused = "Fails." or 401/403.
        try:
            body = self.opener.open(req, timeout=30).read().strip()
        except urllib.error.HTTPError as err:
            die(f"qBittorrent login refused (HTTP {err.code})")
        if body == b"Fails.":
            die("qBittorrent login refused (QBT_USER / QBT_PASSWORD)")

    def get(self, path, **params):
        query = ("?" + urllib.parse.urlencode(params)) if params else ""
        with self.opener.open(self.url + "/api/v2/" + path + query, timeout=60) as resp:
            return json.load(resp)


def prowlarr_search(url, key, indexer, query):
    params = urllib.parse.urlencode({"query": query, "indexerIds": indexer, "type": "search"})
    req = urllib.request.Request(url.rstrip("/") + "/api/v1/search?" + params, headers={"X-Api-Key": key})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)


# --- checks ----------------------------------------------------------------------


def tracker_matcher(qbt, announces, parts):
    """Predicate: is this qBittorrent torrent on the tracker (save path part or announce host)?"""

    def on_tracker(t):
        if any(p in (t.get("save_path") or "") for p in parts):
            return True
        if any(a in (t.get("tracker") or "") for a in announces):
            return True
        if t.get("tracker") or not announces:
            return False
        # Stopped torrents show no current tracker: ask for their list.
        urls = [x.get("url", "") for x in qbt.get("torrents/trackers", hash=t["hash"])]
        return any(a in u for a in announces for u in urls)

    return on_tracker


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("kit", help="folder of .torrent files to upload (searched recursively)")
    ap.add_argument("--announce", action="append", default=[], help="announce host of the tracker (repeat for aliases)")
    ap.add_argument(
        "--save-path-part", action="append", default=[], help="save path part marking the tracker's torrents"
    )
    ap.add_argument("--prowlarr-indexer", help="Prowlarr indexer id of the tracker (enables the search)")
    ap.add_argument("--max-queries", type=int, default=50, help="Prowlarr searches at most (default 50)")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between Prowlarr searches (default 2)")
    ap.add_argument("--move-to", help="move each dupe's .torrent and .nfo into this folder")
    ap.add_argument("--tsv", help="write status, release, reason as TSV to this file")
    ap.add_argument(
        "--seedbox-config", help="seedbox config folder (deploy.conf + seedbox.toml), default ~/.config/seedbox"
    )
    args = ap.parse_args()

    folder = args.seedbox_config or os.path.expanduser("~/.config/seedbox")
    if args.seedbox_config and not os.path.isdir(folder):
        die(f"{folder}: not a folder")
    if os.path.isdir(folder):
        load_seedbox_config(folder)

    if not args.announce and not args.save_path_part:
        die("give --announce HOST and/or --save-path-part PART to recognise the tracker's torrents")
    if not os.path.isdir(args.kit):
        die(f"{args.kit}: not a folder")
    if args.move_to and os.path.abspath(args.move_to).startswith(os.path.abspath(args.kit) + os.sep):
        die("--move-to must be outside the kit")

    kit = []
    for root, _, files in os.walk(args.kit):
        for f in sorted(files):
            if f.endswith(".torrent"):
                path = os.path.join(root, f)
                try:
                    kit.append((path, read_torrent(path)))
                except (ValueError, KeyError, IndexError) as err:
                    say("warn", f"{os.path.relpath(path, args.kit)}: unreadable .torrent ({err})")
    if not kit:
        die("no .torrent in the kit")
    say("info", f"{len(kit)} .torrent in the kit")

    url = os.environ.get("QBT_URL") or die("QBT_URL not set")
    password = secret("QBT_PASSWORD") or die("QBT_PASSWORD or QBT_PASSWORD_CMD not set")
    qbt = Qbt(url, os.environ.get("QBT_USER", "admin"), password)

    # Only torrents whose size matches a kit size need their tracker checked.
    wanted = set()
    for _, m in kit:
        wanted |= {m["total"]} | m["videos"]
    torrents = qbt.get("torrents/info")
    on_tracker = tracker_matcher(qbt, args.announce, args.save_path_part)
    seeded = {}
    for t in torrents:
        if t["size"] in wanted and on_tracker(t):
            seeded.setdefault(t["size"], []).append(t["name"])
    # Multi-file torrents: a kit video may be one file of a bigger torrent (season packs).
    for t in torrents:
        if t["size"] in wanted or t["size"] < MIN_VIDEO:
            continue
        # Cheap test only here: no tracker-list call for every big torrent.
        if not any(p in (t.get("save_path") or "") for p in args.save_path_part) and not any(
            a in (t.get("tracker") or "") for a in args.announce
        ):
            continue
        for f in qbt.get("torrents/files", hash=t["hash"]):
            if f["size"] in wanted:
                seeded.setdefault(f["size"], []).append(t["name"])
    say("info", f"qBittorrent: {sum(len(v) for v in seeded.values())} size matches on the tracker")

    search = None
    if args.prowlarr_indexer:
        purl = os.environ.get("PROWLARR_URL") or die("PROWLARR_URL not set")
        key = secret("PROWLARR_API_KEY") or die("PROWLARR_API_KEY or PROWLARR_API_KEY_CMD not set")
        search = lambda q: prowlarr_search(purl, key, args.prowlarr_indexer, q)  # noqa: E731

    rows, queries, counts = [], 0, {"ok": 0, "warn": 0, "dupe": 0, "skip": 0}
    limited = ""
    for path, m in kit:
        rel = os.path.relpath(path, args.kit)
        sizes = {m["total"]} | m["videos"]
        status, reason = "ok", ""
        hits = sorted({n for s in sizes for n in seeded.get(s, [])})
        found = [v for v in m["videos"] if v in seeded]
        if m["total"] in seeded or (m["videos"] and len(found) == len(m["videos"])):
            status, reason = "dupe", "seeded in qBittorrent: " + "; ".join(hits[:3])
        elif found:
            # Part of a pack (some episodes) is on the tracker: the pack itself may still be welcome.
            status = "warn"
            reason = f"{len(found)}/{len(m['videos'])} video files seeded in qBittorrent: " + "; ".join(hits[:3])
        elif search:
            title, year = title_year(m["name"])
            if not title:
                status, reason = "skip", "no title found in the name, not searched"
            elif limited:
                status, reason = "skip", f"not searched ({limited})"
            elif queries >= args.max_queries:
                status, reason = "skip", "not searched (--max-queries reached)"
            else:
                if queries:
                    time.sleep(args.delay)
                queries += 1
                try:
                    results = search(f"{title} {year}".strip())
                except urllib.error.HTTPError as err:
                    # Prowlarr answers 400/429 once the indexer's query limit is reached: stop searching.
                    limited = f"Prowlarr refused a search (HTTP {err.code}), indexer limit reached?"
                    results, status, reason = [], "skip", f"not searched ({limited})"
                    say("warn", limited + " no more searches this run")
                except OSError as err:
                    results, status, reason = [], "skip", f"search failed ({err})"
                same = [r["title"] for r in results if int(r.get("size") or 0) in sizes]
                res = resolution(m["name"])
                others = [
                    f"{r['title']} ({int(r.get('size') or 0) / 1e9:.2f} GB)"
                    for r in results
                    if norm(title) in norm(r.get("title", ""))
                    and (not year or year in r.get("title", ""))
                    and (not res or resolution(r.get("title", "")) in ("", res))
                    and abs(int(r.get("size") or 0) - m["total"]) <= m["total"] * CLOSE
                ]
                if same:
                    status, reason = "dupe", "same size on the tracker: " + "; ".join(same[:3])
                elif others and status == "ok":
                    status, reason = (
                        "warn",
                        "close size, same resolution (same video, other container?): " + "; ".join(others[:3]),
                    )
        counts[status] += 1
        say(status, rel + (f"  [{reason}]" if reason else ""))
        rows.append((status, rel, reason))
        if status == "dupe" and args.move_to:
            dest = os.path.join(args.move_to, os.path.dirname(rel))
            os.makedirs(dest, exist_ok=True)
            for src in (path, path[: -len(".torrent")] + ".nfo"):
                target = os.path.join(dest, os.path.basename(src))
                if os.path.exists(src) and not os.path.exists(target):
                    shutil.move(src, target)

    if args.tsv:
        with open(args.tsv, "w", encoding="utf-8") as out:
            out.write("status\trelease\treason\n")
            out.writelines(f"{s}\t{r}\t{why}\n" for s, r, why in rows)
    say(
        "dupe" if counts["dupe"] else "ok",
        f"{counts['dupe']} dupe, {counts['warn']} to check, {counts['ok']} ok, {counts['skip']} not searched"
        f" ({queries} searches)",
    )
    return 1 if counts["dupe"] else 0


if __name__ == "__main__":
    sys.exit(main())
