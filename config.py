"""Settings. Defaults are below; config.toml overrides them."""
import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("config.toml")

DISC_TYPES = ("dvd", "bluray", "uhd")

# Settings from earlier versions, and the key that replaced each in the disc type tables.
_REPLACED = {"video_codec": "codec", "video_quality": "quality", "video_codec_preset": "preset"}


@dataclass(frozen=True)
class VideoProfile:
    """Video settings for one disc type."""
    codec: str
    quality: str        # RF value. Lower is higher quality and larger files.
    preset: str
    max_bitrate: int    # kbps. 0 = encoder default: NVENC caps at about 10 Mbps (1080p), 21 Mbps (4K).


@dataclass(frozen=True)
class Settings:
    # Drive and folders
    drive_letter: str = "D:"
    raw_directory: Path = Path(r"C:\Raw")
    encoded_directory: Path = Path(r"G:\Encoded")

    # Titles shorter than this many seconds are hidden.
    min_title_length: int = 480

    # Executables. An empty string means search PATH.
    makemkv_path: str = r"C:\Program Files (x86)\MakeMKV\makemkvcon64.exe"
    handbrake_path: str = r"C:\Program Files\HandBrake\HandBrakeCLI.exe"

    # Workers
    encoder_worker_threads: int = 4
    eject_on_completion: bool = True
    keep_raw_files: bool = False

    # Video, by source resolution. See video_type(). 4K uses the 10-bit encoder to keep HDR10.
    dvd: VideoProfile = VideoProfile("nvenc_h265", "22", "p5", 10000)
    bluray: VideoProfile = VideoProfile("nvenc_h265", "25", "p5", 40000)
    uhd: VideoProfile = VideoProfile("nvenc_h265_10bit", "26", "p5", 100000)

    # Audio
    audio_codec: str = "av_aac"
    audio_quality: str = "0.6"
    audio_mixdown: str = "7point1"

    def profile(self, disc_type: str) -> VideoProfile:
        return getattr(self, disc_type)


def video_type(width: int, height: int) -> str:
    """Return the disc type for a source resolution: dvd, bluray or uhd."""
    if width > 1920 or height > 1080:
        return "uhd"
    if width > 720 or height > 576:
        return "bluray"
    return "dvd"


class ConfigError(Exception):
    pass


def _convert(where: str, key: str, value, expected):
    """Check value against the expected type. Return it converted."""
    if expected is Path:
        if not isinstance(value, str):
            raise ConfigError(f"{where}: '{key}' must be a string")
        return Path(value)
    # bool is a subclass of int, so check it separately.
    if expected is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(f"{where}: '{key}' must be a whole number")
        return value
    if expected is str and isinstance(value, (int, float)) and not isinstance(value, bool):
        # Allow quality = 23 as well as "23".
        return str(value)
    if not isinstance(value, expected):
        raise ConfigError(f"{where}: '{key}' must be a {expected.__name__}")
    return value


def _load_profile(where: str, default: VideoProfile, data) -> VideoProfile:
    if not isinstance(data, dict):
        raise ConfigError(f"{where} must be a table")
    types = {f.name: f.type for f in fields(VideoProfile)}
    overrides = {}
    for key, value in data.items():
        if key not in types:
            raise ConfigError(f"{where}: unknown setting '{key}'")
        overrides[key] = _convert(where, key, value, types[key])
    return replace(default, **overrides)


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    """Return the defaults, overridden by the TOML file at path if it exists."""
    defaults = Settings()
    if not path.exists():
        return defaults

    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path.name}: {e}") from e

    types = {f.name: f.type for f in fields(Settings)}
    overrides = {}
    for key, value in data.items():
        if key in DISC_TYPES:
            overrides[key] = _load_profile(f"{path.name} [{key}]", getattr(defaults, key), value)
        elif key in types:
            overrides[key] = _convert(path.name, key, value, types[key])
        elif key in _REPLACED:
            raise ConfigError(f"{path.name}: '{key}' was replaced by '{_REPLACED[key]}' in the "
                              "[dvd], [bluray] and [uhd] tables. See config.example.toml")
        else:
            raise ConfigError(f"{path.name}: unknown setting '{key}'")

    return replace(defaults, **overrides)
