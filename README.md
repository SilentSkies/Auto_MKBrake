[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

# Auto_MKBrake

**Auto_MKBrake** accelerates DVD and Blu-ray archiving by combining `MakeMKV` and `HandBrakeCLI` into a concurrent workflow. This allows you to rip a new disc while the previous one encodes in the background, maximising hardware throughput.

## Key Features

* **Concurrent Workflow:** Rips and encodes in parallel. The drive ejects immediately after ripping so you can insert the next disc without waiting for the encoder.
* **Optimised Defaults:** Configured for `nvenc_h265` (.mp4) and 7.1 AAC audio for high compatibility and speed. Settings are adjustable in `config.toml`.
* **Smart Priority:** Runs encoding at "Below Normal" priority to prevent resource starvation during disc reads.
* **Resiliency & Cleanup:** Logs errors instead of crashing and deletes raw MKVs only after successful encoding verification.
* **Reprocessing:** `python main.py --reprocess` encodes raw files that were missed or failed.

## Prerequisites

1.  **Python 3.11+**
2.  **MakeMKV:** Installed with a [valid or beta license](https://cable.ayra.ch/makemkv/).
3.  **HandBrakeCLI:** [Download the Command Line Version](https://handbrake.fr/downloads.php).

## Warning

This tool utilises **100%** of available CPU/GPU resources to minimise processing time.

## Installation

1.  Clone this repository or download the files.

## Configuration

Copy `config.example.toml` to `config.toml` and change the settings you need. Settings left out of `config.toml` use the defaults in `config.py`. Git ignores `config.toml`, so pulling updates keeps your settings.

To use a settings file in another location, run `python main.py --config <path>`.

### 1. Paths & Binaries
* `drive_letter`: Optical drive (e.g., `D:`).
* `min_title_length`: Seconds threshold to filter junk titles (menus/warnings).
* `raw_directory`: Temp storage for raw rips (SSD recommended; ~60GB/disc).
* `encoded_directory`: Final destination.
* `makemkv_path` / `handbrake_path`: Set to `''` for auto-detection or paste the full `.exe` path.
* `encoder_worker_threads`: Number of encodes that run at the same time.
* `eject_on_completion`: Eject the disc after ripping.
* `keep_raw_files`: Keep raw MKVs after a successful encode.

### 2. Video Settings
[HandBrake CLI Reference](https://handbrake.fr/docs/en/1.9.0/cli/command-line-reference.html)

Adjust `video_codec` and `video_quality` to balance speed vs. size.

| Setting | Options | Default | Description |
| :--- | :--- | :--- | :--- |
| **`video_codec`** | `nvenc_h265` | **Yes** | Nvidia GPU. Fast, high efficiency. |
| | `nvenc_h264` | | Nvidia GPU. Highly compatible. |
| | `x265` | | CPU Only. Slowest, smallest files. |
| | `x264` | | CPU Only. Standard compatibility. |
| | `vce_h265` | | AMD Radeon GPU. |
| | `qsv_h265` | | Intel QuickSync. |
| **`video_quality`** | `20` - `28` | `23` | **RF/CQ Value.** Lower = Higher quality (larger file). <br>**Note:** Scale varies by codec: <br>• **x264:** `20`-`23` <br>• **x265:** `24`-`28` <br>• **NVENC:** `20`-`25` |
| **`video_codec_preset`** | `p1` - `p7` | `p5` | **(NVENC)** `p7` (Slowest/Best) to `p1` (Fastest). |
| | `slow` / `fast` | | **(CPU)** `slow`, `medium`, or `fast`. <br>**Note:** When you change `video_codec`, set a preset for that codec. |

### 3. Audio Settings

| Setting | Options | Description |
| :--- | :--- | :--- |
| **`audio_codec`** | `av_aac` | **(Default)** AAC Compression. High compatibility. |
| | `copy` | Passthrough (TrueHD/DTS-HD). Lossless, largest size. |
| | `ac3` | Dolby Digital. Legacy amplifier support. |
| **`audio_mixdown`** | `7point1` | **(Default)** Preserves/Upmixes to 7.1. Safe for all sources. |
| | `5point1` | Standard Surround. |
| | `stereo` | 2.0 Channels. |

## Usage

1.  Run `python main.py` in the project folder.
2.  **Workflow:**
    * Insert disc; script scans and lists valid titles.
    * Enter the **Title** numbers to rip (e.g., `0` for movie, `0,1` or `1-4` for episodes, `all`). These are MakeMKV's title numbers, so they can skip numbers.
    * Script rips to `Raw`, ejects disc, and immediately queues background encoding.
    * Insert next disc immediately.
3.  Press Ctrl+C to stop. Encodes in progress stop, and queued encodes are not started. Their raw files are kept.

### Output Folders
Each disc's files are saved in a folder named after the disc's volume label, in both `Raw` and `Encoded`. If a folder with that name already exists, a number is added: `LABEL_2`, `LABEL_3`. A disc without a label uses `DISC`.

HandBrake writes to `<name>.partial.mp4` and renames it to `<name>.mp4` when the encode is complete.

### Failed Encodes
Run `python main.py --reprocess`. It encodes each MKV in `Raw` that has no `.mp4` in the matching `Encoded` folder, then exits. Don't run it while `python main.py` is running: it would also encode files that are still being ripped or encoded.

## Project Structure

* `main.py`: Entry point; disc loop, title selection and `--reprocess`.
* `config.py`: Settings and their defaults. Loads `config.toml`.
* `makemkv.py`: MakeMKV licence check, disc scan and rip.
* `handbrake.py`: HandBrake encode.
* `workers.py`: Background encoder threads.
* `drive.py`: Optical drive label, disc detection and eject.
* `paths.py`: Folder and file names for raw and encoded output.
* `utils.py`: Logging and process utilities.

## Tests

Run `python -m unittest` in the project folder. The tests don't need a disc, MakeMKV or HandBrake.

## Logs

* `Raw\auto_mkbrake.log`: Everything shown in the console.
* `Raw\<disc>\makemkv_tNN.log`: MakeMKV output for each title.
* `Raw\<disc>\handbrake_<name>.log`: HandBrake output for each file.

## Troubleshooting

* **Missing executable:** Verify paths in `config.toml`.
* **Rip Fails:** Check disc condition and the MakeMKV logs in `Raw\<disc>` for read errors.
* **Missing Audio:** Update GPU drivers or switch to `av_aac` (software) mode.
