import tempfile
import unittest
from pathlib import Path
from unittest import mock

import handbrake
from config import Settings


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
            return handbrake.encode("HandBrakeCLI", self.source, self.output, Settings(), self.log)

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
                handbrake.encode("HandBrakeCLI", self.source, self.output, Settings(), self.log)
        self.assertFalse(self.output.exists())
        self.assertFalse(handbrake.partial_path(self.output).exists())

    def test_partial_path(self):
        self.assertEqual(handbrake.partial_path(Path("a/b.mp4")), Path("a/b.partial.mp4"))


if __name__ == "__main__":
    unittest.main()
