"""Settings. Defaults are below; config.toml overrides them."""
import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("config.toml")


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

    # Video
    video_codec: str = "nvenc_h265"
    video_quality: str = "23"
    video_codec_preset: str = "p5"

    # Audio
    audio_codec: str = "av_aac"
    audio_quality: str = "0.6"
    audio_mixdown: str = "7point1"


class ConfigError(Exception):
    pass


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
        if key not in types:
            raise ConfigError(f"{path.name}: unknown setting '{key}'")
        expected = types[key]
        if expected is Path:
            if not isinstance(value, str):
                raise ConfigError(f"{path.name}: '{key}' must be a string")
            value = Path(value)
        # bool is a subclass of int, so check it separately.
        elif expected is int and (isinstance(value, bool) or not isinstance(value, int)):
            raise ConfigError(f"{path.name}: '{key}' must be a whole number")
        elif expected is str and isinstance(value, (int, float)) and not isinstance(value, bool):
            # Allow video_quality = 23 as well as "23".
            value = str(value)
        elif expected is not int and not isinstance(value, expected):
            raise ConfigError(f"{path.name}: '{key}' must be a {expected.__name__}")
        overrides[key] = value

    return replace(defaults, **overrides)
