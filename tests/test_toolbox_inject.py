"""Pure helpers of toolbox/upload/inject.py (no network)."""

import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "..", "toolbox", "upload")
SCRIPT = os.path.join(FOLDER, "inject.py")
if not os.path.isfile(SCRIPT):
    # The image ships the tests but not toolbox/ (workstation tools).
    raise unittest.SkipTest("toolbox/ not present")
sys.path.insert(0, FOLDER)
SPEC = importlib.util.spec_from_file_location("inject", SCRIPT)
inject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inject)

MB = 1000 * 1000


def write_torrent(folder, info):
    path = os.path.join(folder, "x.torrent")
    with open(path, "wb") as handle:
        handle.write(inject.bencode({b"announce": b"http://t.example/a", b"info": info}))
    return path


class ParseTorrent(unittest.TestCase):
    def test_multi_file_and_infohash(self):
        info = {
            b"name": b"Show.S01",
            b"piece length": 16384,
            b"pieces": b"",
            b"files": [
                {b"length": 300 * MB, b"path": [b"Show.S01E01.mkv"]},
                {b"length": 10, b"path": [b"sub", b"a.nfo"]},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tor = inject.parse_torrent(write_torrent(tmp, info))
        self.assertTrue(tor["multi"])
        self.assertEqual([f["rel"] for f in tor["files"]], ["Show.S01E01.mkv", "sub/a.nfo"])
        self.assertEqual(tor["infohash"], hashlib.sha1(inject.bencode(info)).hexdigest())

    def test_single_file(self):
        info = {b"name": b"Film.mkv", b"piece length": 16384, b"pieces": b"", b"length": 5}
        with tempfile.TemporaryDirectory() as tmp:
            tor = inject.parse_torrent(write_torrent(tmp, info))
        self.assertFalse(tor["multi"])
        self.assertEqual(tor["files"], [{"rel": "Film.mkv", "size": 5}])

    def test_unsafe_path_refused(self):
        info = {
            b"name": b"Pack",
            b"piece length": 16384,
            b"pieces": b"",
            b"files": [{b"length": 5, b"path": [b"..", b"escape.mkv"]}],
        }
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            inject.parse_torrent(write_torrent(tmp, info))


class Match(unittest.TestCase):
    def tor(self, *files):
        return {"files": [{"rel": r, "size": s} for r, s in files]}

    def test_video_by_size_prefers_same_name(self):
        index = {300 * MB: ["/video/films/Other.mkv", "/video/.cross-seed/TrackerA/Film.mkv"]}
        status, _, links, missing = inject.match(self.tor(("Film.mkv", 300 * MB)), index, 0)
        self.assertEqual((status, missing), ("plan", 0))
        self.assertEqual(links, [("/video/.cross-seed/TrackerA/Film.mkv", "Film.mkv")])

    def test_small_file_needs_name(self):
        index = {300 * MB: ["/v/Film.mkv"], 10: ["/v/other.nfo"]}
        status, _, links, missing = inject.match(self.tor(("Film.mkv", 300 * MB), ("film.nfo", 10)), index, 100)
        self.assertEqual((status, missing, len(links)), ("plan", 10, 1))

    def test_missing_video_is_nomatch(self):
        status, _, _, _ = inject.match(self.tor(("Film.mkv", 300 * MB)), {}, 10**12)
        self.assertEqual(status, "nomatch")

    def test_too_much_missing(self):
        index = {300 * MB: ["/v/Film.mkv"]}
        status, _, _, _ = inject.match(self.tor(("Film.mkv", 300 * MB), ("extra.bin", 50 * MB)), index, MB)
        self.assertEqual(status, "nomatch")


class Paths(unittest.TestCase):
    def test_host_path(self):
        m = [("/video", "/volume1/video")]
        self.assertEqual(inject.host_path("/video/a b/c.mkv", m), "/volume1/video/a b/c.mkv")
        self.assertEqual(inject.host_path("/videos/x", m), "/videos/x")

    def test_link_script_quotes(self):
        script = inject.link_script([("/s/it's.mkv", "/d/TrackerB/it's.mkv")])
        self.assertIn("ln -- '/s/it'\"'\"'s.mkv' '/d/TrackerB/it'\"'\"'s.mkv'", script)
        self.assertIn("mkdir -p -- /d/TrackerB", script)


class Library(unittest.TestCase):
    M = [("/video", "/volume1/video")]

    def test_qbt_path_inverts_host_path(self):
        self.assertEqual(inject.qbt_path("/volume1/video/films/a b.mkv", self.M), "/video/films/a b.mkv")
        self.assertEqual(inject.qbt_path("/volume1/videos/x", self.M), "/volume1/videos/x")
        p = "/video/films/x.mkv"
        self.assertEqual(inject.qbt_path(inject.host_path(p, self.M), self.M), p)

    def test_parse_listing(self):
        raw = f"{300 * MB}\t/volume1/video/films/Film\tname.mkv\0{2 * MB}\t/volume1/video/films/b.srt\0bad\0"
        self.assertEqual(
            inject.parse_listing(raw, self.M),
            {300 * MB: ["/video/films/Film\tname.mkv"], 2 * MB: ["/video/films/b.srt"]},
        )

    def test_library_script(self):
        script = inject.library_script(["/volume1/video/my films"])
        self.assertTrue(script.startswith("set -e\n"))
        self.assertIn("find '/volume1/video/my films' ", script)
        self.assertIn("#recycle", script)
        self.assertIn(f"-size +{inject.MIN_SIZE_MATCH - 1}c", script)

    def test_add_library_after_qbt_files(self):
        index = {300 * MB: ["/video/.cross-seed/TrackerA/Film.mkv"]}
        listing = {
            300 * MB: ["/video/films/Film.mkv", "/video/.cross-seed/TrackerA/Film.mkv"],
            400 * MB: ["/video/films/Other.mkv"],
        }
        inject.add_library(index, listing, "/video/.cross-seed")
        self.assertEqual(index[300 * MB], ["/video/.cross-seed/TrackerA/Film.mkv", "/video/films/Film.mkv"])
        self.assertEqual(index[400 * MB], ["/video/films/Other.mkv"])

    def test_library_file_makes_a_plan(self):
        index = {}
        inject.add_library(index, {300 * MB: ["/video/films/Film.mkv"]}, "/video/.cross-seed")
        status, _, links, _ = inject.match({"files": [{"rel": "Film.mkv", "size": 300 * MB}]}, index, 0)
        self.assertEqual((status, links), ("plan", [("/video/films/Film.mkv", "Film.mkv")]))


if __name__ == "__main__":
    unittest.main()
