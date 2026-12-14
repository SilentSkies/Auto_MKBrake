"""HandBrakeCLI: read a source's resolution, encode one file."""
import re
from pathlib import Path

import utils
from config import Settings, VideoProfile, video_type

# Outputs at or below this size count as failed encodes.
MIN_OUTPUT_BYTES = 1024

_SIZE_RE = re.compile(r"\+ size: (\d+)x(\d+)")
_X26X = ("x264", "x265")


def partial_path(output: Path) -> Path:
    """Path HandBrake writes to before the encode is complete."""
    return output.with_name(output.stem + ".partial" + output.suffix)


def parse_scan_size(output: str) -> tuple[int, int] | None:
    """Return (width, height) from HandBrake --scan output, or None."""
    match = _SIZE_RE.search(output)
    return (int(match.group(1)), int(match.group(2))) if match else None


def source_type(handbrake_bin: str, source: Path, log_path: Path) -> str | None:
    """Return the disc type of source (dvd, bluray, uhd), or None if the scan fails.

    The scan output is appended to log_path.
    """
    start = log_path.stat().st_size if log_path.exists() else 0
    utils.run_logged([handbrake_bin, "-i", str(source), "--scan"], log_path, low_priority=True)
    try:
        with log_path.open("rb") as f:
            f.seek(start)
            output = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    size = parse_scan_size(output)
    return video_type(*size) if size else None


def rate_limit_option(profile: VideoProfile) -> str | None:
    """Return the --encopts value that limits the bitrate, or None for no limit.

    Only NVENC, x264 and x265 are supported. Other encoders get no limit.
    """
    kbps = profile.max_bitrate
    if kbps <= 0:
        return None
    if profile.codec.startswith(_X26X):
        return f"vbv-maxrate={kbps}:vbv-bufsize={kbps * 2}"
    if profile.codec.startswith("nvenc"):
        return f"maxrate={kbps * 1000}:bufsize={kbps * 2000}"
    return None


def encode_args(source: Path, output: Path, settings: Settings, profile: VideoProfile) -> list[str]:
    args = [
        "-i", str(source),
        "-o", str(output),
        "-f", "av_mp4",
        "-e", profile.codec,
        "-q", profile.quality,
        "--encoder-preset", profile.preset,
        "--optimize", "--auto-anamorphic", "--modulus", "2",
        "--all-audio",
        "--mixdown", settings.audio_mixdown,
        "--aencoder", settings.audio_codec,
        "--aq", settings.audio_quality,
        "--subtitle", "none",
    ]
    limit = rate_limit_option(profile)
    if limit:
        args += ["--encopts", limit]
    return args


def encode(handbrake_bin: str, source: Path, output: Path, settings: Settings,
           profile: VideoProfile, log_path: Path) -> str | None:
    """Encode source to output. Return None on success, or the reason it failed.

    HandBrake writes to a .partial file first. output exists only after a
    complete encode, so a stopped encode never looks finished.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = partial_path(output)
    try:
        rc = utils.run_logged(
            [handbrake_bin, *encode_args(source, partial, settings, profile)],
            log_path, low_priority=True,
        )
        if rc != 0:
            return f"HandBrake exit code {rc}"
        if not partial.exists():
            return "HandBrake finished but wrote no file"
        if partial.stat().st_size <= MIN_OUTPUT_BYTES:
            return "HandBrake wrote an empty file"
        partial.replace(output)
        return None
    finally:
        partial.unlink(missing_ok=True)
