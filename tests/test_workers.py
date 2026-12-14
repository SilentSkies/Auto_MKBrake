import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from config import Settings
from workers import EncodeJob, EncoderPool


class EncoderPoolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def job(self, name):
        source = self.root / f"{name}.mkv"
        source.write_bytes(b"x")
        return EncodeJob(source, self.root / f"{name}.mp4", name, self.root / "hb.log")

    def test_success_deletes_raw_file(self):
        job = self.job("a")
        pool = EncoderPool("hb", replace(Settings(), encoder_worker_threads=2))
        with mock.patch("workers.handbrake.encode", return_value=None):
            pool.submit(job)
            pool.start()
            pool.wait()
            pool.stop()
        self.assertFalse(job.source.exists())

    def test_failure_keeps_raw_file(self):
        job = self.job("a")
        pool = EncoderPool("hb", Settings())
        with mock.patch("workers.handbrake.encode", return_value="failed"):
            pool.submit(job)
            pool.start()
            pool.wait()
            pool.stop()
        self.assertTrue(job.source.exists())

    def test_keep_raw_files(self):
        job = self.job("a")
        pool = EncoderPool("hb", replace(Settings(), keep_raw_files=True))
        with mock.patch("workers.handbrake.encode", return_value=None):
            pool.submit(job)
            pool.start()
            pool.wait()
            pool.stop()
        self.assertTrue(job.source.exists())

    def test_error_does_not_stop_worker(self):
        jobs = [self.job("a"), self.job("b")]
        pool = EncoderPool("hb", replace(Settings(), encoder_worker_threads=1))
        with mock.patch("workers.handbrake.encode", side_effect=[RuntimeError("boom"), None]):
            for j in jobs:
                pool.submit(j)
            pool.start()
            pool.wait()
            pool.stop()
        self.assertTrue(jobs[0].source.exists())
        self.assertFalse(jobs[1].source.exists())

    def test_stop_returns_jobs_not_started(self):
        started, release = threading.Event(), threading.Event()

        def slow_encode(*args):
            started.set()
            release.wait(5)

        jobs = [self.job(n) for n in "abc"]
        pool = EncoderPool("hb", replace(Settings(), encoder_worker_threads=1))
        with mock.patch("workers.handbrake.encode", side_effect=slow_encode):
            for j in jobs:
                pool.submit(j)
            pool.start()
            self.assertTrue(started.wait(5))
            threading.Timer(0.2, release.set).start()
            dropped = pool.stop()
        self.assertEqual(dropped, jobs[1:])


if __name__ == "__main__":
    unittest.main()
