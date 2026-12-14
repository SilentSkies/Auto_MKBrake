import logging
import re
import shutil
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("auto_mkbrake")

_INVALID_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._ \-]")

# Windows BELOW_NORMAL_PRIORITY_CLASS.
_BELOW_NORMAL_PRIORITY = 0x00004000


def setup_logging(log_file: Path | None = None) -> None:
    """Log to the console and, if given, to log_file."""
    formatter = logging.Formatter("[%(asctime)s] %(message)s", datefmt="%H:%M:%S")
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        )
        handlers.append(file_handler)
    handlers[0].setFormatter(formatter)

    log.handlers.clear()
    for handler in handlers:
        log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def sanitize_filename(name: str) -> str:
    return _INVALID_FILENAME_CHARS.sub("_", name)


def resolve_binary(configured_path: str, binary_name: str) -> str:
    """Return configured_path if it exists, otherwise search PATH."""
    if configured_path and Path(configured_path).exists():
        return configured_path
    found = shutil.which(binary_name)
    if found:
        return found
    raise FileNotFoundError(f"Missing executable: {binary_name}")


def run_logged(cmd: list[str], log_path: Path, low_priority: bool = False) -> int:
    """Run cmd, append its output to log_path and return the exit code."""
    flags = _BELOW_NORMAL_PRIORITY if low_priority and sys.platform == "win32" else 0
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log_file:
        try:
            return subprocess.run(
                cmd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                check=False,
                creationflags=flags,
            ).returncode
        except OSError as e:
            log_file.write(f"\nCould not start {cmd[0]}: {e}\n".encode())
            return 1
