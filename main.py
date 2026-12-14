"""Auto_MKBrake: rip discs with MakeMKV and encode them with HandBrake."""
import argparse
import sys
import time
from pathlib import Path

import drive
import makemkv
import paths
import utils
from config import CONFIG_PATH, DISC_TYPES, ConfigError, Settings, load_settings
from utils import log
from workers import EncodeJob, EncoderPool

POLL_SECONDS = 2
GPU_CODEC_PREFIXES = ("nvenc", "vce", "qsv", "mf_")


def parse_selection(selection: str, valid_ids: list[int]) -> list[int]:
    """Parse input such as "all", "0,2" or "1-4". Return valid IDs in order."""
    s = selection.lower().replace(" ", "")
    if s == "all":
        return sorted(valid_ids)
    chosen: set[int] = set()
    for part in filter(None, s.split(",")):
        if "-" in part:
            try:
                start, end = sorted(map(int, part.split("-", 1)))
            except ValueError:
                continue
            chosen.update(i for i in valid_ids if start <= i <= end)
        elif part.isdigit():
            chosen.add(int(part))
    return sorted(chosen.intersection(valid_ids))


def format_length(seconds: int) -> str:
    if seconds % 60 == 0:
        return f"{seconds // 60} minutes"
    return f"{seconds} seconds"


def show_titles(label: str, titles: list[makemkv.Title], min_length: int) -> None:
    line = "=" * 40
    print(f"\n{line}\n DISC: {label or '(no label)'}\n{line}")
    print(f" {'Title':<5} | {'Length':<10} | {'Size':<10}")
    print(f" {'-' * 5} + {'-' * 10} + {'-' * 10}")
    for t in titles:
        print(f" {t.id:<5} | {t.duration:<10} | {t.size:<10}")
    print(line)
    print(f"Titles shorter than {format_length(min_length)} are hidden.\n")
    print("A long title in the first or last position may have the total length of all")
    print("the other titles. Discs add it to hinder copying, and it can't be filtered out")
    print("automatically. Don't rip it.")


def wait_for_disc(drive_letter: str) -> None:
    while not drive.disc_present(drive_letter):
        time.sleep(POLL_SECONDS)


def wait_for_removal(drive_letter: str) -> None:
    while drive.disc_present(drive_letter):
        time.sleep(POLL_SECONDS)


def process_disc(settings: Settings, makemkv_bin: str, pool: EncoderPool) -> None:
    """Scan the disc, ask which titles to rip, rip them and queue the encodes."""
    label = drive.volume_label(settings.drive_letter)
    if label is None:
        return
    log.info("Disc found: %s", label or "(no label)")

    titles = [t for t in makemkv.scan(makemkv_bin, settings.drive_letter)
              if t.seconds >= settings.min_title_length]
    if not titles:
        log.warning("No titles of %s or longer.", format_length(settings.min_title_length))
        drive.eject(settings.drive_letter)
        return

    show_titles(label, titles, settings.min_title_length)
    answer = input("\nEnter the titles to rip (e.g. 0,1 or 1-4 or all): ")
    ids = parse_selection(answer, [t.id for t in titles])
    if not ids:
        log.info("Nothing selected.")
        drive.eject(settings.drive_letter)
        return

    raw_root, encoded_root = settings.raw_directory, settings.encoded_directory
    folder = paths.disc_folder_name(label, raw_root, encoded_root)
    raw_dir = raw_root / folder
    for title in (t for t in titles if t.id in ids):
        description = f"{folder} title {title.id} ({title.duration}, {title.size})"
        log.info("Ripping: %s", description)
        try:
            mkv = makemkv.rip(makemkv_bin, settings.drive_letter, title, raw_dir,
                              raw_dir / f"makemkv_t{title.id:02d}.log")
        except (makemkv.MakeMKVError, OSError) as e:
            log.error("Rip failed: %s: %s", description, e)
            continue
        log.info("Ripped: %s", description)
        pool.submit(EncodeJob(
            source=mkv,
            output=paths.encoded_path(mkv, raw_root, encoded_root),
            description=description,
            log_path=raw_dir / f"handbrake_{mkv.stem}.log",
        ))

    if settings.eject_on_completion:
        log.info("Ripping complete. Ejecting.")
        drive.eject(settings.drive_letter)


def stop_pool(pool: EncoderPool) -> None:
    log.info("Stopping. Press Ctrl+C again to quit without waiting for encodes.")
    try:
        dropped = pool.stop()
    except KeyboardInterrupt:
        log.info("Quit without waiting. Raw files of unfinished encodes are kept.")
    else:
        if dropped:
            log.info("%d encodes were not started. Their raw files are kept.", len(dropped))
    log.info("To encode raw files that have no encoded file, run: python main.py --reprocess")


def rip_discs(settings: Settings) -> int:
    try:
        makemkv_bin = utils.resolve_binary(settings.makemkv_path, "makemkvcon64")
        handbrake_bin = utils.resolve_binary(settings.handbrake_path, "HandBrakeCLI")
        log.info("Checking the MakeMKV licence.")
        makemkv.verify_licence(makemkv_bin)
    except (FileNotFoundError, makemkv.MakeMKVError) as e:
        log.error("Setup error: %s", e)
        return 1

    pool = EncoderPool(handbrake_bin, settings)
    pool.start()
    log.info("Waiting for a disc in %s. Press Ctrl+C to stop.", settings.drive_letter)
    try:
        while True:
            wait_for_disc(settings.drive_letter)
            try:
                process_disc(settings, makemkv_bin, pool)
            except makemkv.MakeMKVError as e:
                log.error("%s", e)
                drive.eject(settings.drive_letter)
            except EOFError:
                # input() raises this when stdin is closed. Stop.
                raise
            except Exception:
                log.exception("Disc processing error")
                drive.eject(settings.drive_letter)
            wait_for_removal(settings.drive_letter)
            log.info("Waiting for a disc in %s.", settings.drive_letter)
    except (KeyboardInterrupt, EOFError):
        stop_pool(pool)
    return 0


def reprocess(settings: Settings) -> int:
    """Encode every raw file that has no encoded file."""
    try:
        handbrake_bin = utils.resolve_binary(settings.handbrake_path, "HandBrakeCLI")
    except FileNotFoundError as e:
        log.error("Setup error: %s", e)
        return 1

    cpu = sorted({p.codec for p in map(settings.profile, DISC_TYPES)
                  if not p.codec.startswith(GPU_CODEC_PREFIXES)})
    if cpu:
        log.warning("These codecs encode on the CPU: %s. "
                    "Starting in 5 seconds. Press Ctrl+C to cancel.", ", ".join(cpu))
        try:
            time.sleep(5)
        except KeyboardInterrupt:
            return 0

    pending = paths.find_unencoded(settings.raw_directory, settings.encoded_directory)
    if not pending:
        log.info("No raw files to encode.")
        return 0

    pool = EncoderPool(handbrake_bin, settings)
    for mkv, mp4 in pending:
        log.info("Queued: %s", mkv.relative_to(settings.raw_directory))
        pool.submit(EncodeJob(
            source=mkv,
            output=mp4,
            description=str(mkv.relative_to(settings.raw_directory)),
            log_path=mkv.parent / f"handbrake_{mkv.stem}.log",
        ))
    pool.start()
    try:
        pool.wait()
    except KeyboardInterrupt:
        stop_pool(pool)
        return 0
    pool.stop()
    log.info("Reprocessing complete.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reprocess", action="store_true",
                        help="encode raw files that have no encoded file, then exit")
    parser.add_argument("--config", type=Path,
                        help="settings file (default: config.toml next to main.py)")
    args = parser.parse_args(argv)

    utils.setup_logging()
    if args.config is not None and not args.config.is_file():
        log.error("Settings file not found: %s", args.config)
        return 1
    try:
        settings = load_settings(args.config or CONFIG_PATH)
    except ConfigError as e:
        log.error("Settings error: %s", e)
        return 1
    try:
        utils.setup_logging(settings.raw_directory / "auto_mkbrake.log")
    except OSError as e:
        log.error("Cannot write to raw_directory %s: %s", settings.raw_directory, e)
        return 1

    return reprocess(settings) if args.reprocess else rip_discs(settings)


if __name__ == "__main__":
    sys.exit(main())
