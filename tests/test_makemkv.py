import tempfile
import unittest
from pathlib import Path
from unittest import mock

import makemkv
from makemkv import MakeMKVError, Title

# Robot output in the format of `makemkvcon -r info`. Written by hand, not captured from a disc.
SCAN_OUTPUT = """\
MSG:1005,0,1,"MakeMKV v1.17.7 win(x64-release) started","%1 started","MakeMKV v1.17.7 win(x64-release)"
DRV:0,2,999,1,"BD-RE DRIVE","WESTWORLD_S1_D1","D:"
TCOUNT:3
TINFO:0,2,0,"Westworld"
TINFO:0,9,0,"1:02:13"
TINFO:0,10,0,"9.8 GB"
TINFO:0,27,0,"Westworld_t00.mkv"
TINFO:1,9,0,"0:01:12"
TINFO:1,10,0,"120.5 MB"
TINFO:1,27,0,"Westworld_t01.mkv"
TINFO:9,9,0,"58.1 GB"
TINFO:9,10,0,"5:12:40"
TINFO:9,27,0,"Westworld, Part 2_t09.mkv"
TINFO:bad,9,0,"0:10:00"
"""


class ParseDurationTests(unittest.TestCase):
    def test_hours_minutes_seconds(self):
        self.assertEqual(makemkv.parse_duration("1:02:13"), 3733)

    def test_minutes_seconds(self):
        self.assertEqual(makemkv.parse_duration("45:12"), 2712)

    def test_invalid(self):
        for value in ("", "abc", "1:2", None):
            self.assertEqual(makemkv.parse_duration(value), 0)


class ParseTitlesTests(unittest.TestCase):
    def setUp(self):
        self.titles = makemkv.parse_titles(SCAN_OUTPUT)

    def test_title_ids_are_disc_title_numbers(self):
        self.assertEqual([t.id for t in self.titles], [0, 1, 9])

    def test_fields(self):
        self.assertEqual(
            self.titles[0],
            Title(id=0, duration="1:02:13", size="9.8 GB", seconds=3733,
                  filename="Westworld_t00.mkv"),
        )

    def test_swapped_duration_and_size(self):
        self.assertEqual(self.titles[2].duration, "5:12:40")
        self.assertEqual(self.titles[2].size, "58.1 GB")

    def test_quoted_comma_in_filename(self):
        self.assertEqual(self.titles[2].filename, "Westworld, Part 2_t09.mkv")

    def test_default_filename(self):
        titles = makemkv.parse_titles('TINFO:4,9,0,"0:30:00"\n')
        self.assertEqual(titles[0].filename, "title_t04.mkv")


class MessageTests(unittest.TestCase):
    def test_parse_messages(self):
        output = 'MSG:5010,0,0,"Failed to open disc","Failed to open disc"\nTINFO:0,9,0,"1:00:00"'
        self.assertEqual(makemkv.parse_messages(output), ["Failed to open disc"])

    def test_licence_error(self):
        self.assertIn("expired", makemkv.licence_error("The Evaluation period has expired"))
        self.assertIsNone(makemkv.licence_error("all fine"))


def completed(returncode=0, stdout=""):
    return mock.Mock(returncode=returncode, stdout=stdout, stderr="")


class ScanTests(unittest.TestCase):
    def test_returns_titles(self):
        with mock.patch("makemkv.subprocess.run", return_value=completed(stdout=SCAN_OUTPUT)):
            self.assertEqual(len(makemkv.scan("makemkvcon", "D:")), 3)

    def test_failure_reports_messages(self):
        output = 'MSG:5010,0,0,"Failed to open disc","x"\n'
        with mock.patch("makemkv.subprocess.run", return_value=completed(1, output)):
            with self.assertRaisesRegex(MakeMKVError, "Failed to open disc"):
                makemkv.scan("makemkvcon", "D:")

    def test_licence_problem_is_raised(self):
        output = 'MSG:5021,0,0,"Evaluation period has expired","x"\n'
        with mock.patch("makemkv.subprocess.run", return_value=completed(0, output)):
            with self.assertRaisesRegex(MakeMKVError, "expired"):
                makemkv.scan("makemkvcon", "D:")


class RipArgsTests(unittest.TestCase):
    def test_each_option_is_a_separate_argument_before_the_command(self):
        args = makemkv.rip_args("D:", 9, Path("C:/Raw/X"))
        self.assertEqual(args[:3], ["--decrypt", "--cache=1024", "--directio=true"])
        self.assertEqual(args[3:6], ["mkv", "dev:D:", "9"])


class RipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self.tmp.name)
        self.log = self.dest / "rip.log"
        self.title = Title(id=1, duration="1:00:00", size="5 GB", seconds=3600,
                           filename="X_t01.mkv")

    def tearDown(self):
        self.tmp.cleanup()

    def rip_writing(self, names, rc=0):
        """Run rip with a fake MakeMKV that creates the given files."""
        def fake_run(cmd, log_path, low_priority=False):
            for name in names:
                (self.dest / name).write_bytes(b"x")
            return rc
        with mock.patch("makemkv.utils.run_logged", side_effect=fake_run):
            return makemkv.rip("makemkvcon", "D:", self.title, self.dest, self.log)

    def test_returns_expected_file(self):
        (self.dest / "X_t00.mkv").write_bytes(b"old")
        self.assertEqual(self.rip_writing(["X_t01.mkv"]), self.dest / "X_t01.mkv")

    def test_returns_new_file_with_unexpected_name(self):
        self.assertEqual(self.rip_writing(["other.mkv"]), self.dest / "other.mkv")

    def test_ignores_earlier_files_when_nothing_is_written(self):
        (self.dest / "X_t00.mkv").write_bytes(b"old")
        with self.assertRaisesRegex(MakeMKVError, "no .mkv"):
            self.rip_writing([])
        self.assertTrue((self.dest / "X_t00.mkv").exists())

    def test_failure_deletes_partial_file_only(self):
        (self.dest / "X_t00.mkv").write_bytes(b"old")
        with self.assertRaisesRegex(MakeMKVError, "exit code 3"):
            self.rip_writing(["X_t01.mkv"], rc=3)
        self.assertFalse((self.dest / "X_t01.mkv").exists())
        self.assertTrue((self.dest / "X_t00.mkv").exists())

    def test_interrupt_deletes_partial_file(self):
        def interrupted(cmd, log_path, low_priority=False):
            (self.dest / "X_t01.mkv").write_bytes(b"x")
            raise KeyboardInterrupt
        with mock.patch("makemkv.utils.run_logged", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                makemkv.rip("makemkvcon", "D:", self.title, self.dest, self.log)
        self.assertFalse((self.dest / "X_t01.mkv").exists())


if __name__ == "__main__":
    unittest.main()
