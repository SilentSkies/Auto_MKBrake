import tempfile
import unittest
from pathlib import Path
from unittest import mock

import handbrake
from config import Settings, VideoProfile


class EncodeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.source = root / "raw" / "title_t00.mkv"
        self.output = root / "enc" / "DISC" / "title_t00.mp4"
        self.log = root / "hb.log"

    def tearDown(self):
        self.tmp.cleanup()

    def encode_writing(self, size, rc=0):
        """Run encode with a fake HandBrake that writes size bytes to its -o path."""
        def fake_run(cmd, log_path, low_priority=False):
            self.assertTrue(low_priority)
            out = Path(cmd[cmd.index("-o") + 1])
            if size is not None:
                out.write_bytes(b"x" * size)
            return rc
        with mock.patch("handbrake.utils.run_logged", side_effect=fake_run):
            return handbrake.encode("HandBrakeCLI", self.source, self.output, Settings(),
                                    Settings().bluray, self.log)

    def test_success_renames_partial_file(self):
        self.assertIsNone(self.encode_writing(5000))
        self.assertTrue(self.output.exists())
        self.assertFalse(handbrake.partial_path(self.output).exists())

    def test_failure_leaves_no_output(self):
        self.assertIn("exit code 2", self.encode_writing(5000, rc=2))
        self.assertFalse(self.output.exists())
        self.assertFalse(handbrake.partial_path(self.output).exists())

    def test_missing_output(self):
        self.assertIn("no file", self.encode_writing(None))
        self.assertFalse(self.output.exists())

    def test_empty_output(self):
        self.assertIn("empty", self.encode_writing(10))
        self.assertFalse(self.output.exists())

    def test_interrupt_leaves_no_output(self):
        def interrupted(cmd, log_path, low_priority=False):
            Path(cmd[cmd.index("-o") + 1]).write_bytes(b"x" * 5000)
            raise KeyboardInterrupt
        with mock.patch("handbrake.utils.run_logged", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                handbrake.encode("HandBrakeCLI", self.source, self.output, Settings(),
                                 Settings().bluray, self.log)
        self.assertFalse(self.output.exists())
        self.assertFalse(handbrake.partial_path(self.output).exists())

    def test_partial_path(self):
        self.assertEqual(handbrake.partial_path(Path("a/b.mp4")), Path("a/b.partial.mp4"))


# A line from HandBrakeCLI 1.11.2 --scan output.
SCAN_LINE = "  + size: 1920x1080, pixel aspect: 1/1, display aspect: 1.78, 23.976 fps\n"


class ProfileArgsTests(unittest.TestCase):
    def test_uses_profile_codec_quality_and_preset(self):
        p = VideoProfile("nvenc_h265_10bit", "25", "p6", 0)
        args = handbrake.encode_args(Path("in.mkv"), Path("out.mp4"), Settings(), p)
        self.assertEqual(args[args.index("-e") + 1], "nvenc_h265_10bit")
        self.assertEqual(args[args.index("-q") + 1], "25")
        self.assertEqual(args[args.index("--encoder-preset") + 1], "p6")
        self.assertNotIn("--encopts", args)

    def test_nvenc_rate_limit_in_bits(self):
        p = VideoProfile("nvenc_h265", "24", "p5", 40000)
        args = handbrake.encode_args(Path("in.mkv"), Path("out.mp4"), Settings(), p)
        self.assertEqual(args[args.index("--encopts") + 1], "maxrate=40000000:bufsize=80000000")

    def test_x265_rate_limit_in_kbps(self):
        p = VideoProfile("x265_10bit", "22", "medium", 40000)
        self.assertEqual(handbrake.rate_limit_option(p), "vbv-maxrate=40000:vbv-bufsize=80000")

    def test_other_encoders_get_no_limit(self):
        self.assertIsNone(handbrake.rate_limit_option(VideoProfile("qsv_h265", "22", "speed", 40000)))


class SourceTypeTests(unittest.TestCase):
    def test_parse_scan_size(self):
        self.assertEqual(handbrake.parse_scan_size("x\n" + SCAN_LINE), (1920, 1080))
        self.assertIsNone(handbrake.parse_scan_size("No title found.\n"))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "hb.log"

    def tearDown(self):
        self.tmp.cleanup()

    def scan_returning(self, output):
        """Run source_type with a fake HandBrake that appends output to the log."""
        def fake_run(cmd, log_path, low_priority=False):
            self.assertIn("--scan", cmd)
            self.assertTrue(low_priority)
            with log_path.open("a", encoding="utf-8") as f:
                f.write(output)
            return 0
        with mock.patch("handbrake.utils.run_logged", side_effect=fake_run):
            return handbrake.source_type("HandBrakeCLI", Path("in.mkv"), self.log)

    def test_source_type(self):
        self.assertEqual(self.scan_returning(SCAN_LINE), "bluray")
        self.assertEqual(self.scan_returning(SCAN_LINE.replace("1920x1080", "3840x2160")), "uhd")
        self.assertEqual(self.scan_returning(SCAN_LINE.replace("1920x1080", "720x480")), "dvd")

    def test_reads_only_this_scan(self):
        self.log.write_text("earlier encode\n" + SCAN_LINE, encoding="utf-8")
        self.assertIsNone(self.scan_returning("No title found.\n"))

    def test_scan_failure(self):
        self.assertIsNone(self.scan_returning("No title found.\n"))


if __name__ == "__main__":
    unittest.main()
