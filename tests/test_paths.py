import tempfile
import unittest
from pathlib import Path

import paths


class PathsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.raw = root / "Raw"
        self.enc = root / "Encoded"
        self.raw.mkdir()
        self.enc.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_unused_label(self):
        self.assertEqual(paths.disc_folder_name("DVD_VIDEO", self.raw, self.enc), "DVD_VIDEO")

    def test_repeated_label_gets_a_number(self):
        (self.raw / "DVD_VIDEO").mkdir()
        (self.enc / "DVD_VIDEO_2").mkdir()
        self.assertEqual(paths.disc_folder_name("DVD_VIDEO", self.raw, self.enc), "DVD_VIDEO_3")

    def test_empty_label(self):
        self.assertEqual(paths.disc_folder_name("", self.raw, self.enc), paths.DEFAULT_LABEL)

    def test_label_is_sanitized(self):
        self.assertEqual(paths.disc_folder_name("A:B/C", self.raw, self.enc), "A_B_C")

    def test_find_unencoded(self):
        disc = self.raw / "DISC"
        disc.mkdir()
        (disc / "title_t00.mkv").write_bytes(b"x")
        (disc / "title_t01.mkv").write_bytes(b"x")
        (disc / "handbrake_title_t00.log").write_text("log")
        (self.enc / "DISC").mkdir()
        (self.enc / "DISC" / "title_t00.mp4").write_bytes(b"x")
        (self.enc / "DISC" / "title_t01.partial.mp4").write_bytes(b"x")
        (self.raw / "auto_mkbrake.log").write_text("log")

        self.assertEqual(
            paths.find_unencoded(self.raw, self.enc),
            [(disc / "title_t01.mkv", self.enc / "DISC" / "title_t01.mp4")],
        )

    def test_find_unencoded_without_raw_folder(self):
        self.assertEqual(paths.find_unencoded(self.raw / "missing", self.enc), [])


if __name__ == "__main__":
    unittest.main()
