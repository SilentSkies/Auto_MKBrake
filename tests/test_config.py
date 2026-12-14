import tempfile
import unittest
from pathlib import Path

from config import ConfigError, Settings, load_settings, video_type


class VideoTypeTests(unittest.TestCase):
    def test_types(self):
        self.assertEqual(video_type(720, 480), "dvd")
        self.assertEqual(video_type(720, 576), "dvd")
        self.assertEqual(video_type(1280, 720), "bluray")
        self.assertEqual(video_type(1920, 1080), "bluray")
        self.assertEqual(video_type(3840, 2160), "uhd")
        self.assertEqual(video_type(4096, 1714), "uhd")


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
        self.assertEqual(s.bluray, Settings().bluray)

    def test_profile_table_overrides_only_given_keys(self):
        s = self.load("[bluray]\nquality = 26\nmax_bitrate = 30000\n")
        self.assertEqual(s.bluray.quality, "26")
        self.assertEqual(s.bluray.max_bitrate, 30000)
        self.assertEqual(s.bluray.codec, Settings().bluray.codec)
        self.assertEqual(s.dvd, Settings().dvd)

    def test_unknown_profile_setting(self):
        with self.assertRaisesRegex(ConfigError, r"\[uhd\]: unknown setting 'rf'"):
            self.load("[uhd]\nrf = 20\n")

    def test_old_video_setting_names_its_replacement(self):
        with self.assertRaisesRegex(ConfigError, r"'video_quality' was replaced by 'quality'"):
            self.load("video_quality = '23'\n")

    def test_profile_must_be_a_table(self):
        with self.assertRaisesRegex(ConfigError, "must be a table"):
            self.load("dvd = 22\n")

    def test_profile_wrong_type(self):
        with self.assertRaisesRegex(ConfigError, "whole number"):
            self.load("[dvd]\nmax_bitrate = '10M'\n")

    def test_number_for_text_setting(self):
        self.assertEqual(self.load("[dvd]\nquality = 22\n").dvd.quality, "22")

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
