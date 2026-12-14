import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import main
from config import Settings
from main import parse_selection
from makemkv import MakeMKVError, Title


def title(id, seconds):
    return Title(id=id, duration="x", size="y", seconds=seconds, filename=f"L_t{id:02d}.mkv")


class ProcessDiscTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = replace(Settings(), raw_directory=root / "Raw",
                                encoded_directory=root / "Encoded", min_title_length=600)
        (root / "Raw" / "LABEL").mkdir(parents=True)  # An earlier disc with the same label.
        self.pool = mock.Mock()
        self.titles = [title(0, 7200), title(1, 60), title(9, 3000)]

    def tearDown(self):
        self.tmp.cleanup()

    def run_disc(self, answer, rip=None, label="LABEL"):
        def fake_rip(bin, drive_letter, t, dest, log_path):
            return dest / t.filename
        with mock.patch("main.drive") as drive, \
                mock.patch("main.makemkv.scan", return_value=self.titles), \
                mock.patch("main.makemkv.rip", side_effect=rip or fake_rip) as rip_mock, \
                mock.patch("builtins.input", return_value=answer), \
                mock.patch("builtins.print"):
            drive.volume_label.return_value = label
            main.process_disc(self.settings, "makemkvcon", self.pool)
        return drive, rip_mock

    def test_rips_selected_titles_and_queues_encodes(self):
        drive, rip = self.run_disc("all")
        self.assertEqual([c.args[2].id for c in rip.call_args_list], [0, 9])
        raw_dir = self.settings.raw_directory / "LABEL_2"
        jobs = [c.args[0] for c in self.pool.submit.call_args_list]
        self.assertEqual([j.source for j in jobs], [raw_dir / "L_t00.mkv", raw_dir / "L_t09.mkv"])
        self.assertEqual(jobs[1].output, self.settings.encoded_directory / "LABEL_2" / "L_t09.mp4")
        self.assertIn("title 9", jobs[1].description)
        drive.eject.assert_called_once()

    def test_hidden_title_cannot_be_selected(self):
        _, rip = self.run_disc("1")
        rip.assert_not_called()
        self.pool.submit.assert_not_called()

    def test_rip_failure_continues_with_next_title(self):
        def failing_rip(bin, drive_letter, t, dest, log_path):
            if t.id == 0:
                raise MakeMKVError("read error")
            return dest / t.filename
        self.run_disc("0,9", rip=failing_rip)
        jobs = [c.args[0] for c in self.pool.submit.call_args_list]
        self.assertEqual([j.source.name for j in jobs], ["L_t09.mkv"])

    def test_disc_without_label(self):
        self.run_disc("0", label="")
        job = self.pool.submit.call_args.args[0]
        self.assertEqual(job.source.parent.name, "DISC")


class ParseSelectionTests(unittest.TestCase):
    ids = [0, 1, 2, 9]

    def test_all(self):
        self.assertEqual(parse_selection(" ALL ", self.ids), [0, 1, 2, 9])

    def test_list_and_range(self):
        self.assertEqual(parse_selection("0, 2-9", self.ids), [0, 2, 9])

    def test_reversed_range(self):
        self.assertEqual(parse_selection("2-0", self.ids), [0, 1, 2])

    def test_ignores_invalid_parts(self):
        self.assertEqual(parse_selection("x,1,,3,4-", self.ids), [1])

    def test_empty(self):
        self.assertEqual(parse_selection("", self.ids), [])

    def test_huge_range(self):
        self.assertEqual(parse_selection("1-99999999999999", self.ids), [1, 2, 9])


class MainTests(unittest.TestCase):
    def test_format_length(self):
        self.assertEqual(main.format_length(480), "8 minutes")
        self.assertEqual(main.format_length(90), "90 seconds")

    def test_missing_config_file_is_an_error(self):
        with mock.patch("main.rip_discs") as rip_discs, mock.patch("main.utils.setup_logging"):
            self.assertEqual(main.main(["--config", "no-such-file.toml"]), 1)
        rip_discs.assert_not_called()


if __name__ == "__main__":
    unittest.main()
