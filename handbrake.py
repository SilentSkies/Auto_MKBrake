"""HandBrakeCLI: encode one file."""
from pathlib import Path

import utils
from config import Settings

# Outputs at or below this size count as failed encodes.
MIN_OUTPUT_BYTES = 1024


def partial_path(output: Path) -> Path:
    """Path HandBrake writes to before the encode is complete."""
    return output.with_name(output.stem + ".partial" + output.suffix)


def encode_args(source: Path, output: Path, settings: Settings) -> list[str]:
    return [
        "-i", str(source),
        "-o", str(output),
        "-f", "av_mp4",
        "-e", settings.video_codec,
        "-q", settings.video_quality,
        "--encoder-preset", settings.video_codec_preset,
        "--optimize", "--auto-anamorphic", "--modulus", "2",
        "--all-audio",
        "--mixdown", settings.audio_mixdown,
        "--aencoder", settings.audio_codec,
        "--aq", settings.audio_quality,
        "--subtitle", "none",
    ]


def encode(handbrake_bin: str, source: Path, output: Path, settings: Settings,
           log_path: Path) -> str | None:
    """Encode source to output. Return None on success, or the reason it failed.

    HandBrake writes to a .partial file first. output exists only after a
    complete encode, so a stopped encode never looks finished.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = partial_path(output)
    try:
        rc = utils.run_logged(
            [handbrake_bin, *encode_args(source, partial, settings)],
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
