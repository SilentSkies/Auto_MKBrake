import tempfile
import unittest
from pathlib import Path

from config import ConfigError, Settings, load_settings


class LoadSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.toml"

    def tearDown(self):
        self.tmp.cleanup()

    def load(self, text):
        self.path.write_text(text, encoding="utf-8")
        return load_settings(self.path)

    def test_missing_file_gives_defaults(self):
        self.assertEqual(load_settings(self.path), Settings())

    def test_overrides(self):
        s = self.load("drive_letter = 'E:'\nraw_directory = 'D:\\Rips'\n"
                      "keep_raw_files = true\nmin_title_length = 120\n")
        self.assertEqual(s.drive_letter, "E:")
        self.assertEqual(s.raw_directory, Path(r"D:\Rips"))
        self.assertTrue(s.keep_raw_files)
        self.assertEqual(s.min_title_length, 120)
        self.assertEqual(s.video_codec, Settings().video_codec)

    def test_number_for_text_setting(self):
        self.assertEqual(self.load("video_quality = 22\n").video_quality, "22")

    def test_unknown_setting(self):
        with self.assertRaisesRegex(ConfigError, "unknown setting 'drive'"):
            self.load("drive = 'E:'\n")

    def test_wrong_type(self):
        with self.assertRaisesRegex(ConfigError, "whole number"):
            self.load("min_title_length = '120'\n")
        with self.assertRaisesRegex(ConfigError, "whole number"):
            self.load("encoder_worker_threads = true\n")
        with self.assertRaisesRegex(ConfigError, "bool"):
            self.load("keep_raw_files = 'yes'\n")

    def test_invalid_toml(self):
        with self.assertRaises(ConfigError):
            self.load("drive_letter = \n")

    def test_example_file_loads(self):
        example = Path(__file__).resolve().parent.parent / "config.example.toml"
        self.assertEqual(load_settings(example), Settings())


if __name__ == "__main__":
    unittest.main()
