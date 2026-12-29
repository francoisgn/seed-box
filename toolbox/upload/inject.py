#!/usr/bin/env python3
"""Cross-seed tracker .torrent files onto files already seeded, without copying them.

For each .torrent (files or folders given, plus any fetched with --fetch):
  1. skip it when qBittorrent already has its infohash;
  2. match every file of 1 MiB or more to a complete file of the same size in
     qBittorrent (smaller files only when the name matches too). Every video
     file (> 100 MB) must match, and the unmatched files must stay small
     (--max-missing): otherwise the torrent is reported and left alone;
  3. with --apply: hardlink the matched files over ssh under
     LINK_ROOT/TRACKER_DIR (the torrent's own layout, same filesystem as the
     library, so nothing is copied), add the torrent stopped there with its
     category, recheck, and start it only when what is left to download is
     no more than its unmatched files plus a boundary piece each. A torrent
     that checks worse stays stopped and is reported.

Without --apply nothing is written (plan only). Existing links are reused when
they are the same inode as the source, never overwritten otherwise.

--library-dir DIR (repeatable, qBittorrent's path) also matches files on disk
under DIR that no torrent covers (e.g. once the only torrent seeding a library
file was removed): listed over ssh, same size rules, qBittorrent's files
first. Their content is unproven until the recheck, which still decides.

--fetch QUERY (repeatable) searches Prowlarr's --prowlarr-indexer for a release
whose title is exactly QUERY (case and dots/spaces ignored) and saves its
.torrent in --fetch-dir before the run: for a release the tracker says it
already has under another name.

Paths: qBittorrent's paths (as it reports them) are turned into host paths
for ssh with --host-map QBT_PREFIX=HOST_PREFIX.

Usage: inject.py --tracker-dir NAME --ssh HOST [--host-map A=B] [--link-root DIR]
                 [--category C] [--tag T] [--max-missing BYTES] [--library-dir DIR]
                 [--fetch QUERY --prowlarr-indexer ID --fetch-dir DIR]
                 [--apply] [-v] [--tsv FILE] [TORRENT_OR_DIR ...]

Connection settings: as recheck.py (environment, or --seedbox-config folder).
"""

import argparse
import hashlib
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recheck as rc  # noqa: E402  (shared helpers: bencode, config, qBittorrent client)

MIN_SIZE_MATCH = 1024 * 1024  # below: match by size AND name only
CHECKING = ("checkingDL", "checkingUP", "checkingResumeData", "queuedDL", "queuedUP", "moving", "metaDL")


# --- .torrent ---------------------------------------------------------------------


def bencode(value):
    if isinstance(value, int):
        return b"i%de" % value
    if isinstance(value, bytes):
        return b"%d:%s" % (len(value), value)
    if isinstance(value, list):
        return b"l" + b"".join(bencode(v) for v in value) + b"e"
    if isinstance(value, dict):
        return b"d" + b"".join(bencode(k) + bencode(value[k]) for k in sorted(value)) + b"e"
    raise TypeError(type(value))


def text(raw):
    return raw.decode("utf-8", "replace")


def parse_torrent(path):
    with open(path, "rb") as handle:
        data = handle.read()
    meta, _ = rc.bdecode(data)
    info = meta[b"info"]
    name = text(info.get(b"name.utf-8", info[b"name"]))
    if b"files" in info:
        files = [
            {"rel": "/".join(text(p) for p in f.get(b"path.utf-8", f[b"path"])), "size": f[b"length"]}
            for f in info[b"files"]
        ]
        multi = True
    else:
        files, multi = [{"rel": name, "size": info[b"length"]}], False
    for f in files:
        parts = f["rel"].split("/")
        if f["rel"].startswith("/") or any(x in ("", ".", "..") for x in parts) or "/" in name or name in (".", ".."):
            raise ValueError(f"{path}: unsafe path in the torrent: {name}/{f['rel']}")
    return {
        "path": path,
        "data": data,
        "name": name,
        "multi": multi,
        "files": files,
        "piece": info[b"piece length"],
        "infohash": hashlib.sha1(bencode(info)).hexdigest(),
    }


def collect(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                out += [os.path.join(root, n) for n in sorted(names) if n.endswith(".torrent")]
        else:
            out.append(p)
    return out


# --- matching ---------------------------------------------------------------------


def size_index(qbt, link_root):
    """size -> list of complete file paths (qBittorrent's view); library paths first."""
    index = {}
    for t in qbt.get("torrents/info"):
        for f in qbt.get("torrents/files", hash=t["hash"]):
            if f.get("progress", 0) < 1 or f.get("priority", 1) == 0:
                continue
            full = os.path.join(t["save_path"], f["name"])
            index.setdefault(f["size"], []).append(full)
    order_index(index, link_root)
    return index


def order_index(index, link_root):
    for paths in index.values():
        paths[:] = sorted(set(paths), key=lambda p: (p.startswith(link_root), len(p)))


def qbt_path(path, host_map):
    """Inverse of host_path: a host path back to qBittorrent's view."""
    for qbt_prefix, host_prefix in host_map:
        if path == host_prefix or path.startswith(host_prefix.rstrip("/") + "/"):
            return qbt_prefix + path[len(host_prefix) :]
    return path


def library_script(dirs):
    """POSIX sh + GNU find: 'size<TAB>path<NUL>' for every file of 1 MiB or more, NAS trash/metadata skipped."""
    lines = ["set -e"]
    for d in dirs:
        q = shlex.quote(d)
        lines.append(
            f"find {q} \\( -name '#recycle' -o -name '@eaDir' \\) -prune -o "
            f"-type f -size +{MIN_SIZE_MATCH - 1}c -printf '%s\\t%p\\0'"
        )
    return "\n".join(lines) + "\n"


def parse_listing(raw, host_map):
    """size -> [qBittorrent paths] from library_script's output."""
    out = {}
    for entry in raw.split("\0"):
        size, sep, path = entry.partition("\t")
        if sep and size.isdigit():
            out.setdefault(int(size), []).append(qbt_path(path, host_map))
    return out


def add_library(index, listing, link_root):
    """Library files go after qBittorrent's files of the same size (those are known complete)."""
    for size, paths in listing.items():
        known = index.setdefault(size, [])
        extra = sorted({p for p in paths if p not in known}, key=lambda p: (p.startswith(link_root), len(p)))
        known += extra


def norm_name(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def match(tor, index, max_missing):
    """Plan for one torrent: (status, note, links [(src, rel)], missing bytes)."""
    links, missing = [], 0
    for f in tor["files"]:
        cands = index.get(f["size"], [])
        base = os.path.basename(f["rel"])
        named = [c for c in cands if os.path.basename(c) == base]
        if f["size"] < MIN_SIZE_MATCH:
            cands = named
        if not cands:
            if f["size"] > rc.MIN_VIDEO:
                return "nomatch", f"no file of {f['size']} bytes ({base})", [], 0
            missing += f["size"]
            continue
        # Same size: prefer the same name, then the library copy.
        links.append((named[0] if named else cands[0], f["rel"]))
    if missing > max_missing:
        return "nomatch", f"{missing} bytes unmatched (> --max-missing)", [], missing
    note = f"{len(links)}/{len(tor['files'])} files linked" + (f", {missing} bytes to download" if missing else "")
    return "plan", note, links, missing


# --- NAS side ---------------------------------------------------------------------


def host_path(path, host_map):
    for qbt_prefix, host_prefix in host_map:
        if path == qbt_prefix or path.startswith(qbt_prefix.rstrip("/") + "/"):
            return host_prefix + path[len(qbt_prefix) :]
    return path


def link_script(pairs):
    """POSIX sh: mkdir -p + ln, reuse a destination only when it is the same inode."""
    lines = ["set -e", 'same() { [ "$(stat -c %i -- "$1")" = "$(stat -c %i -- "$2")" ]; }']
    for src, dst in pairs:
        s, d = shlex.quote(src), shlex.quote(dst)
        lines.append(f"mkdir -p -- {shlex.quote(os.path.dirname(dst))}")
        refuse = f"{{ echo 'exists, other file: '{d} >&2; exit 3; }}"
        lines.append(f"if [ -e {d} ]; then same {s} {d} || {refuse}; else ln -- {s} {d}; fi")
    return "\n".join(lines) + "\n"


def run_ssh(host, script):
    done = subprocess.run(["ssh", host, "sh -s"], input=script, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"ssh {host}: exit {done.returncode}: {done.stderr.strip()[:300]}")
    return done.stdout


# --- qBittorrent writes -------------------------------------------------------------


def post(qbt, path, fields, files=()):
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, fname, data in files:
        body += (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                "Content-Type: application/x-bittorrent\r\n\r\n"
            ).encode()
            + data
            + b"\r\n"
        )
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        qbt.url + "/api/v2/" + path,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Referer": qbt.url},
    )
    with qbt.opener.open(req, timeout=60) as resp:
        return resp.read()


def find(qbt, infohash):
    return next(iter(qbt.get("torrents/info", hashes=infohash)), None)


def start(qbt, infohash):
    try:
        post(qbt, "torrents/start", {"hashes": infohash})
    except urllib.error.HTTPError as err:  # qBittorrent < 5
        if err.code != 404:
            raise
        post(qbt, "torrents/resume", {"hashes": infohash})


def apply(qbt, args, tor, links, missing, host_map):
    save = os.path.join(args.link_root, args.tracker_dir)
    top = os.path.join(save, tor["name"]) if tor["multi"] else save
    pairs = [(host_path(src, host_map), host_path(os.path.join(top, rel), host_map)) for src, rel in links]
    run_ssh(args.ssh, link_script(pairs))
    fields = {
        "savepath": save,
        "category": args.category,
        "stopped": "true",
        "paused": "true",
        "autoTMM": "false",
        "contentLayout": "Original",
    }
    if args.tag:
        fields["tags"] = args.tag
    post(qbt, "torrents/add", fields, [("torrents", os.path.basename(tor["path"]), tor["data"])])
    for _ in range(30):
        if find(qbt, tor["infohash"]):
            break
        time.sleep(1)
    else:
        raise RuntimeError("qBittorrent did not add the torrent")
    post(qbt, "torrents/recheck", {"hashes": tor["infohash"]})
    deadline, polls = time.time() + args.check_timeout, 0
    while time.time() < deadline:
        time.sleep(5)
        polls += 1
        try:
            t = find(qbt, tor["infohash"])
        except (TimeoutError, urllib.error.URLError):  # a busy NAS answers late during big rechecks
            continue
        if t is None:
            raise RuntimeError("torrent removed during its recheck")
        if t["state"] in CHECKING or polls < 3:
            continue
        left = t.get("amount_left", 0)
        allowed = missing + tor["piece"] * (len(tor["files"]) - len(links)) if missing else 0
        if left <= allowed:
            start(qbt, tor["infohash"])
            return "seeding" if not left else "started", f"{left} bytes left to download"
        return "stopped", f"recheck {t.get('progress', 0) * 100:.2f} %, {left} bytes left: left stopped"
    return "stopped", "recheck not finished in time: left stopped, check it in qBittorrent"


# --- fetch ------------------------------------------------------------------------


def fetch(args, query):
    url, key = os.environ.get("PROWLARR_URL", ""), rc.secret("PROWLARR_API_KEY")
    if not (url and key and args.prowlarr_indexer):
        rc.die("--fetch needs PROWLARR_URL, PROWLARR_API_KEY and --prowlarr-indexer")
    want = norm_name(query)
    try:
        found = rc.prowlarr_search(url, key, args.prowlarr_indexer, query)
    except urllib.error.HTTPError as err:  # 400 while Prowlarr has the indexer disabled after a failure
        rc.say("ko", f"fetch: search refused (HTTP {err.code}): {query}")
        return None
    hits = [r for r in found if norm_name(r.get("title", "")) == want]
    if not hits:
        rc.say("ko", f"fetch: no exact title on indexer {args.prowlarr_indexer}: {query}")
        return None
    dest = os.path.join(args.fetch_dir, re.sub(r"[/\\\0]", "_", hits[0]["title"]) + ".torrent")
    if not os.path.exists(dest):
        req = urllib.request.Request(hits[0]["downloadUrl"], headers={"X-Api-Key": key})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
        except urllib.error.HTTPError as err:  # 429 = indexer grab limit reached
            rc.say("ko", f"fetch: download refused (HTTP {err.code}): {query}")
            return None
        if not data.startswith(b"d"):
            rc.say("ko", f"fetch: not a .torrent: {query}")
            return None
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    rc.say("info", f"fetched {os.path.basename(dest)}")
    return dest


# --- main ---------------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--tracker-dir", required=True, help="link subfolder, e.g. the tracker's cross-seed folder name")
    ap.add_argument("--link-root", default="/video/.cross-seed", help="qBittorrent path of the link folders")
    ap.add_argument("--host-map", action="append", default=[], help="QBT_PREFIX=HOST_PREFIX for ssh paths")
    ap.add_argument("--ssh", required=True, help="ssh host holding the files")
    ap.add_argument("--category", default="cross-seed-link")
    ap.add_argument("--tag", default="")
    ap.add_argument("--max-missing", type=int, default=20 * 1024 * 1024, help="bytes of unmatched files allowed")
    ap.add_argument("--check-timeout", type=int, default=3600)
    ap.add_argument(
        "--library-dir", action="append", default=[], help="qBittorrent path also searched on disk (repeatable)"
    )
    ap.add_argument("--fetch", action="append", default=[])
    ap.add_argument("--prowlarr-indexer", type=int)
    ap.add_argument("--fetch-dir", default=".")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--tsv")
    ap.add_argument("-v", "--verbose", action="store_true", help="list each planned link")
    ap.add_argument("--seedbox-config", default=os.path.expanduser("~/.config/seedbox"))
    args = ap.parse_args()
    if os.path.isdir(args.seedbox_config):
        rc.load_seedbox_config(args.seedbox_config)
    host_map = []
    for m in args.host_map:
        a, sep, b = m.partition("=")
        if not sep:
            rc.die(f"--host-map wants QBT=HOST: {m}")
        host_map.append((a.rstrip("/"), b.rstrip("/")))

    paths = collect(args.paths) + [p for p in (fetch(args, q) for q in args.fetch) if p]
    if not paths:
        rc.die("no .torrent given")
    qbt = rc.Qbt(os.environ.get("QBT_URL", ""), os.environ.get("QBT_USER", "admin"), rc.secret("QBT_PASSWORD"))
    rc.say("info", "indexing qBittorrent files by size")
    index = size_index(qbt, args.link_root)
    if args.library_dir:
        rc.say("info", "listing --library-dir files over ssh")
        dirs = [host_path(d.rstrip("/"), host_map) for d in args.library_dir]
        try:
            listing = run_ssh(args.ssh, library_script(dirs))
        except RuntimeError as err:
            rc.die(f"--library-dir: {err}")
        add_library(index, parse_listing(listing, host_map), args.link_root)

    rows, failed = [], 0
    for p in paths:
        try:
            tor = parse_torrent(p)
        except (ValueError, KeyError) as err:
            rc.say("ko", f"{p}: {err}")
            failed += 1
            continue
        if find(qbt, tor["infohash"]):
            status, note = "ok", "already in qBittorrent"
        else:
            status, note, links, missing = match(tor, index, args.max_missing)
            if status == "plan" and args.apply:
                try:
                    status, note = apply(qbt, args, tor, links, missing, host_map)
                except (RuntimeError, TimeoutError, urllib.error.URLError) as err:
                    status, note = "ko", str(err)
            elif status == "plan" and args.verbose:
                for src, rel in links:
                    rc.say("info", f"  {rel}  <=  {src}")
        failed += status in ("ko", "stopped", "nomatch")
        level = {"plan": "info", "seeding": "ok", "started": "ok", "stopped": "warn", "nomatch": "warn"}.get(
            status, status
        )
        rc.say(level, f"{tor['name']}: {status}: {note}")
        rows.append((status, tor["name"], tor["infohash"], note))
    if args.tsv:
        with open(args.tsv, "w", encoding="utf-8") as handle:
            handle.write("status\tname\tinfohash\tnote\n")
            handle.writelines("\t".join(r) + "\n" for r in rows)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
