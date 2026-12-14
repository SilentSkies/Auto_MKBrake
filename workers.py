"""Background encoder threads."""
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import handbrake
from config import Settings
from utils import log

_POLL_SECONDS = 0.5

TYPE_NAMES = {"dvd": "DVD", "bluray": "Blu-ray", "uhd": "4K Blu-ray"}


@dataclass(frozen=True)
class EncodeJob:
    source: Path
    output: Path
    description: str   # Shown in messages, e.g. "WESTWORLD_S1_D1 title 3".
    log_path: Path     # HandBrake output is appended here.


class EncoderPool:
    def __init__(self, handbrake_bin: str, settings: Settings):
        self._bin = handbrake_bin
        self._settings = settings
        self._queue: queue.Queue[EncodeJob | None] = queue.Queue()
        self._stopping = threading.Event()
        self._threads = [
            threading.Thread(target=self._run, name=f"encoder-{i}", daemon=True)
            for i in range(max(1, settings.encoder_worker_threads))
        ]

    def start(self) -> None:
        for t in self._threads:
            t.start()

    def submit(self, job: EncodeJob) -> None:
        self._queue.put(job)

    def wait(self) -> None:
        """Block until every submitted job has finished."""
        # Poll rather than Queue.join(), so Ctrl+C can interrupt the wait on Windows.
        while self._queue.unfinished_tasks:
            time.sleep(_POLL_SECONDS)

    def stop(self) -> list[EncodeJob]:
        """Stop the threads after their current job. Return the jobs not started."""
        dropped = []
        while True:
            try:
                job = self._queue.get_nowait()
            except queue.Empty:
                break
            if job is not None:
                dropped.append(job)
            self._queue.task_done()
        # Set after emptying the queue, so every skipped job is in dropped.
        self._stopping.set()
        for _ in self._threads:
            self._queue.put(None)
        for t in self._threads:
            while t.is_alive():
                t.join(_POLL_SECONDS)
        return dropped

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                if job is None:
                    return
                if not self._stopping.is_set():
                    self._process(job)
            except Exception:
                log.exception("Encoder error on %s", job.description if job else "?")
            finally:
                self._queue.task_done()

    def _process(self, job: EncodeJob) -> None:
        disc_type = handbrake.source_type(self._bin, job.source, job.log_path)
        if self._stopping.is_set():
            # Ctrl+C during the scan. Don't start an encode.
            return
        if disc_type is None:
            log.error("Encode failed: %s: could not read the resolution. See %s. Raw file kept: %s",
                      job.description, job.log_path.name, job.source)
            return
        profile = self._settings.profile(disc_type)
        log.info("Encoding: %s (%s, %s RF %s)", job.description, TYPE_NAMES[disc_type],
                 profile.codec, profile.quality)
        error = handbrake.encode(self._bin, job.source, job.output, self._settings,
                                 profile, job.log_path)
        if error:
            log.error("Encode failed: %s: %s. Raw file kept: %s",
                      job.description, error, job.source)
            return
        log.info("Finished: %s -> %s", job.description, job.output)
        if not self._settings.keep_raw_files:
            try:
                job.source.unlink()
            except OSError as e:
                log.warning("Could not delete raw file %s: %s", job.source, e)
