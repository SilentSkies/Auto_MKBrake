[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

# Auto_MKBrake

**Auto_MKBrake** accelerates DVD and Blu-ray archiving by combining `MakeMKV` and `HandBrakeCLI` into a concurrent workflow. This allows you to rip a new disc while the previous one encodes in the background, maximising hardware throughput.

## Key Features

* **Concurrent Workflow:** Rips and encodes in parallel. The drive ejects immediately after ripping so you can insert the next disc without waiting for the encoder.
* **Optimised Defaults:** Separate quality settings for DVD, Blu-ray and 4K Blu-ray. Uses `nvenc_h265` (.mp4), 10-bit for 4K to keep HDR10, and 7.1 AAC audio. Settings are adjustable in `config.toml`.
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
* `raw_directory`: Temp storage for raw rips (SSD recommended; ~60GB per Blu-ray, ~100GB per 4K Blu-ray).
* `encoded_directory`: Final destination.
* `makemkv_path` / `handbrake_path`: Set to `''` for auto-detection or paste the full `.exe` path.
* `encoder_worker_threads`: Number of encodes that run at the same time.
* `eject_on_completion`: Eject the disc after ripping.
* `keep_raw_files`: Keep raw MKVs after a successful encode.

### 2. Video Settings
[HandBrake CLI Reference](https://handbrake.fr/docs/en/1.9.0/cli/command-line-reference.html)

Each raw file is encoded with the settings for its resolution. If its resolution can't be read, the encode fails and the raw file is kept.

| Table | Used for | Codec | RF | Max bitrate |
| :--- | :--- | :--- | :--- | :--- |
| `[dvd]` | Up to 720×576 | `nvenc_h265` | `22` | 10 Mbps |
| `[bluray]` | Up to 1920×1080 | `nvenc_h265` | `25` | 40 Mbps |
| `[uhd]` | Larger (4K Blu-ray) | `nvenc_h265_10bit` | `26` | 100 Mbps |

Each table has these keys:

| Key | Options | Description |
| :--- | :--- | :--- |
| **`codec`** | `nvenc_h265` | Nvidia GPU. Fast, high efficiency. |
| | `nvenc_h265_10bit` | Nvidia GPU, 10-bit. Keeps HDR10 from 4K Blu-rays. |
| | `nvenc_h264` | Nvidia GPU. Highly compatible. |
| | `x265` / `x265_10bit` | CPU only. Slowest, smallest files. |
| | `x264` | CPU only. Standard compatibility. |
| | `vce_h265` | AMD Radeon GPU. |
| | `qsv_h265` | Intel QuickSync. |
| **`quality`** | `18` - `32` | **RF value.** Lower = higher quality and larger files. The scale varies by codec. |
| **`preset`** | `p1` - `p7` | **(NVENC)** `p7` (slowest, best) to `p1` (fastest). |
| | `slow` / `medium` / `fast` | **(CPU)** When you change `codec`, set a preset for that codec. |
| **`max_bitrate`** | kbps | Upper limit on the video bitrate, for NVENC, x264 and x265. Other codecs ignore it. `0` uses the encoder's default. NVENC's default is about 10 Mbps for 1080p and 21 Mbps for 4K, so with `0` an RF below about 23 (1080p) or 24 (4K) makes no difference. |

**How the defaults were chosen:** each RF was tested on a 40-second Blu-ray-like clip, a DVD-like clip and a 5-second 4K clip from Tears of Steel, on an NVIDIA GTX 1080 with HandBrake 1.11.2. Sizes are video only, for a 2-hour film. VMAF compares each encode with its raw file; 100 means no difference.

| Type | RF | Size | VMAF | Next step up |
| :--- | :--- | :--- | :--- | :--- |
| DVD | 22 | 1.8 GB | 97.1 | RF 20: 2.3 GB, 97.8 |
| Blu-ray | 25 | 5.5 GB | 97.1 | RF 23: 7.3 GB, 97.7 |
| 4K | 26 | 13.4 GB | 98.6 (4K model) | RF 24: 18.7 GB, 99.0 |

Grainy film needs more data at the same RF than this clean digital footage. Other GPUs can give different sizes. Dolby Vision is not tested.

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
