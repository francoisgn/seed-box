"""Pure helpers of toolbox/upload/recheck.py (no network)."""

import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "toolbox", "upload", "recheck.py")
if not os.path.isfile(SCRIPT):
    # The image ships the tests but not toolbox/ (workstation tools).
    raise unittest.SkipTest("toolbox/ not present")
SPEC = importlib.util.spec_from_file_location("recheck", SCRIPT)
recheck = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recheck)


def bencode(value):
    if isinstance(value, int):
        return b"i%de" % value
    if isinstance(value, bytes):
        return b"%d:%s" % (len(value), value)
    if isinstance(value, list):
        return b"l" + b"".join(bencode(v) for v in value) + b"e"
    return b"d" + b"".join(bencode(k) + bencode(value[k]) for k in sorted(value)) + b"e"


class TitleYear(unittest.TestCase):
    def test_dotted_release(self):
        self.assertEqual(
            recheck.title_year("Some.Film.Title.2016.MULTi.1080p.BluRay.x264-GROUP.mkv"), ("Some Film Title", "2016")
        )

    def test_spaces_and_parentheses(self):
        self.assertEqual(
            recheck.title_year("Film & Other - The Middle (2023).mkv"), ("Film & Other The Middle", "2023")
        )

    def test_year_in_title_kept(self):
        self.assertEqual(recheck.title_year("Film.1984.2020.MULTi.1080p-GROUP.mkv"), ("Film 1984", "2020"))

    def test_series_stops_at_season(self):
        self.assertEqual(recheck.title_year("Some.Show.S03.MULTi.2160p.WEB-GROUP"), ("Some Show", ""))


class Helpers(unittest.TestCase):
    def test_resolution(self):
        self.assertEqual(recheck.resolution("Film.2016.1080p.BluRay"), "1080")
        self.assertEqual(recheck.resolution("Film (2016).mkv"), "")

    def test_norm_drops_accents_and_punctuation(self):
        self.assertEqual(recheck.norm("Étoile & Cie"), recheck.norm("Etoile.Cie"))


class ReadTorrent(unittest.TestCase):
    def read(self, info):
        with tempfile.NamedTemporaryFile(suffix=".torrent", delete=False) as handle:
            handle.write(bencode({b"announce": b"http://tracker.example/announce", b"info": info}))
        try:
            return recheck.read_torrent(handle.name)
        finally:
            os.unlink(handle.name)

    def test_single_file(self):
        m = self.read({b"name": b"film.mkv", b"length": 200_000_000, b"piece length": 16384, b"pieces": b""})
        self.assertEqual((m["name"], m["total"], m["videos"]), ("film.mkv", 200_000_000, {200_000_000}))

    def test_multi_file_skips_sidecars(self):
        files = [{b"length": 300_000_000, b"path": [b"a.mkv"]}, {b"length": 4_000, b"path": [b"a.nfo"]}]
        m = self.read({b"name": b"Pack", b"files": files, b"piece length": 16384, b"pieces": b""})
        self.assertEqual((m["total"], m["videos"]), (300_004_000, {300_000_000}))


if __name__ == "__main__":
    unittest.main()
