"""Folder and file names for raw and encoded output.

Each disc gets one folder name, used under both the raw and encoded folders:
  raw_directory/<name>/title_t00.mkv  ->  encoded_directory/<name>/title_t00.mp4
"""
from pathlib import Path

import utils

DEFAULT_LABEL = "DISC"


def disc_folder_name(label: str, raw_root: Path, encoded_root: Path) -> str:
    """Return a folder name for the disc that is not used in either root.

    Discs with the same label get LABEL, LABEL_2, LABEL_3 and so on.
    """
    base = utils.sanitize_filename(label) or DEFAULT_LABEL
    name, n = base, 1
    while (raw_root / name).exists() or (encoded_root / name).exists():
        n += 1
        name = f"{base}_{n}"
    return name


def encoded_path(raw_file: Path, raw_root: Path, encoded_root: Path) -> Path:
    return encoded_root / raw_file.parent.relative_to(raw_root) / (raw_file.stem + ".mp4")


def find_unencoded(raw_root: Path, encoded_root: Path) -> list[tuple[Path, Path]]:
    """Return (raw .mkv, encoded .mp4) pairs where the .mp4 does not exist."""
    if not raw_root.is_dir():
        return []
    pending = []
    for folder in sorted(p for p in raw_root.iterdir() if p.is_dir()):
        for mkv in sorted(folder.glob("*.mkv")):
            mp4 = encoded_path(mkv, raw_root, encoded_root)
            if not mp4.exists():
                pending.append((mkv, mp4))
    return pending
