"""MakeMKV: licence check, disc scan and rip."""
import csv
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import utils

_DURATION_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*$")
_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([GMK]i?B)\s*$", re.IGNORECASE)

# TINFO attribute codes in MakeMKV's robot (-r) output.
_TINFO_DURATION = 9
_TINFO_SIZE = 10
_TINFO_OUTPUT_FILE = 27

_LICENCE_ERRORS = {
    "evaluation period has expired": "MakeMKV evaluation period has expired. Update the key.",
    "key is invalid": "MakeMKV registration key is invalid.",
    "version is too old": "MakeMKV is too old. Update it.",
}


class MakeMKVError(Exception):
    pass


@dataclass(frozen=True)
class Title:
    id: int          # MakeMKV's title number on the disc.
    duration: str    # As MakeMKV shows it, e.g. "1:45:12".
    size: str        # As MakeMKV shows it, e.g. "31.2 GB".
    seconds: int
    filename: str    # File name MakeMKV writes, e.g. "title_t00.mkv".


def parse_duration(value: str) -> int:
    """Convert H:MM:SS or MM:SS to seconds. Return 0 if value is not a duration."""
    match = _DURATION_RE.fullmatch((value or "").strip())
    if not match:
        return 0
    hours, minutes, seconds = match.group(1), match.group(2), match.group(3)
    if seconds is None:
        return int(hours) * 60 + int(minutes)
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def parse_messages(output: str) -> list[str]:
    """Return the text of each MSG line in robot output."""
    messages = []
    for line in output.splitlines():
        if not line.startswith("MSG:"):
            continue
        fields = next(csv.reader([line[4:]]), [])
        if len(fields) >= 4:
            messages.append(fields[3])
    return messages


def parse_titles(output: str) -> list[Title]:
    """Return every title in robot output, in title number order."""
    attrs: dict[int, dict[int, str]] = {}
    for line in output.splitlines():
        if not line.startswith("TINFO:"):
            continue
        fields = next(csv.reader([line[6:]]), [])
        if len(fields) < 4:
            continue
        try:
            title_id, code = int(fields[0]), int(fields[1])
        except ValueError:
            continue
        attrs.setdefault(title_id, {})[code] = fields[3]

    titles = []
    for title_id in sorted(attrs):
        a = attrs[title_id]
        duration = a.get(_TINFO_DURATION, "")
        size = a.get(_TINFO_SIZE, "")
        # Some MakeMKV versions report these two the other way round.
        if _SIZE_RE.match(duration) and _DURATION_RE.match(size):
            duration, size = size, duration
        titles.append(Title(
            id=title_id,
            duration=duration,
            size=size,
            seconds=parse_duration(duration),
            filename=a.get(_TINFO_OUTPUT_FILE) or f"title_t{title_id:02d}.mkv",
        ))
    return titles


def licence_error(output: str) -> str | None:
    """Return a licence problem found in MakeMKV output, or None."""
    lower = output.lower()
    for text, message in _LICENCE_ERRORS.items():
        if text in lower:
            return message
    return None


def _run_capture(cmd: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, text=True, capture_output=True, check=False,
                              encoding="utf-8", errors="replace")
    except OSError as e:
        raise MakeMKVError(f"Could not run MakeMKV: {e}") from e


def verify_licence(makemkv_bin: str) -> None:
    """Raise MakeMKVError if MakeMKV reports a licence problem."""
    result = _run_capture([makemkv_bin, "-r", "info"])
    problem = licence_error((result.stdout or "") + (result.stderr or ""))
    if problem:
        raise MakeMKVError(problem)


def scan(makemkv_bin: str, drive_letter: str) -> list[Title]:
    """Return every title on the disc. Raise MakeMKVError if the scan fails."""
    result = _run_capture([makemkv_bin, "-r", "--cache=1", "info", f"dev:{drive_letter}"])
    output = (result.stdout or "") + (result.stderr or "")
    problem = licence_error(output)
    if problem:
        raise MakeMKVError(problem)
    if result.returncode != 0:
        detail = "; ".join(parse_messages(output)[-3:]) or "no message"
        raise MakeMKVError(f"Scan failed (exit code {result.returncode}): {detail}")
    return parse_titles(result.stdout or "")


def rip_args(drive_letter: str, title_id: int, dest: Path) -> list[str]:
    return [
        "--decrypt", "--cache=1024", "--directio=true",
        "mkv", f"dev:{drive_letter}", str(title_id), str(dest),
    ]


def rip(makemkv_bin: str, drive_letter: str, title: Title, dest: Path, log_path: Path) -> Path:
    """Rip title into dest and return the new .mkv file.

    If the rip fails or is interrupted, the files it created are deleted.
    """
    dest.mkdir(parents=True, exist_ok=True)
    before = set(dest.glob("*.mkv"))
    try:
        rc = utils.run_logged([makemkv_bin, *rip_args(drive_letter, title.id, dest)], log_path)
        if rc != 0:
            raise MakeMKVError(f"MakeMKV exit code {rc}. See {log_path.name}")

        expected = dest / title.filename
        if expected.exists() and expected not in before:
            return expected
        new_files = set(dest.glob("*.mkv")) - before
        if len(new_files) == 1:
            return new_files.pop()
        if not new_files:
            raise MakeMKVError("MakeMKV finished but wrote no .mkv file")
        raise MakeMKVError(
            "MakeMKV wrote more than one .mkv file: "
            + ", ".join(sorted(p.name for p in new_files))
        )
    except BaseException:
        for path in set(dest.glob("*.mkv")) - before:
            path.unlink(missing_ok=True)
        raise
