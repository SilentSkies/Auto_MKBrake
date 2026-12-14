"""Optical drive access through the Windows API."""
import ctypes
import subprocess


def volume_label(drive_letter: str) -> str | None:
    """Return the disc's volume label, or None if the drive has no readable disc.

    A disc without a label returns "".
    """
    label = ctypes.create_unicode_buffer(261)
    try:
        ok = ctypes.windll.kernel32.GetVolumeInformationW(  # type: ignore[attr-defined]
            ctypes.c_wchar_p(f"{drive_letter}\\"), label, len(label),
            None, None, None, None, 0,
        )
    except (AttributeError, OSError):
        return None
    return label.value if ok else None


def disc_present(drive_letter: str) -> bool:
    return volume_label(drive_letter) is not None


def eject(drive_letter: str) -> None:
    command = (
        "(New-Object -ComObject Shell.Application).NameSpace(17)"
        f".ParseName('{drive_letter}').InvokeVerb('Eject')"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass
