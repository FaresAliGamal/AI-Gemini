# Voice Cloning Automation Toolkit

This repository provides both a command line interface **and** a touch-friendly
graphical app that mirror the Google Colab notebook shared in the request. It
automates the complete Retrieval-based Voice Conversion (RVC) workflow:
cloning the original projects, preparing datasets, training, exporting weights,
launching the WebUI, and maintaining backups.

The tool does **not** fake any step.  Every subcommand executes the same Python
logic that the Colab notebook uses, so you can run the full training pipeline on
your local machine or a remote server without manual copy & paste of the notebook
cells.

## Prerequisites

* Python 3.9+
* `ffmpeg` installed and available on the system path (required by `pydub`)
* GPU drivers and CUDA (optional, but recommended for faster training)
* [Kivy](https://kivy.org) (only required for the graphical interface or APK builds)

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Quick start

```bash
python -m voice_cloner clone                # Cell 5: clone repositories and run T-GO.sh
python -m voice_cloner install              # Cell 6: download files & install dependencies
python -m voice_cloner split-audio RVC/dataset/raw RVC/dataset/split
python -m voice_cloner preprocess RVC/dataset/raw RVC/dataset/44k
python -m voice_cloner set-dataset RVC/dataset/44k
python -m voice_cloner train --model-name my_rvc_model
python -m voice_cloner launch --share      # Optional: launch the WebUI after training
```

Each command prints detailed logs and mirrors the behaviour of the original
notebook cells. Run `python -m voice_cloner --help` to see all available
commands and their options.

## Graphical interface

You can launch an interactive UI that exposes the very same workflow steps but
with forms, toggles, and live logs.

```bash
python -m voice_cloner ui          # Launch the desktop UI
python main.py                     # Equivalent entry point (used for APK builds)
```

Features of the graphical client:

* Configure every notebook cell (clone, install, preprocess, train, backup…)
  from a single scrollable dashboard.
* Update the RVC workspace path and re-use saved defaults instantly.
* View live logs while long-running commands execute in the background.
* Re-run any step with the same parameters or tweak them before launching.

> **Tip:** The UI is implemented with [Kivy](https://kivy.org). On desktop
> Linux/macOS/Windows you can install the dependencies listed in
> `requirements.txt` and launch it immediately.

## Command overview

| Command | Notebook cell | Purpose |
| ------- | ------------- | ------- |
| `clone` | 5 | Clone the official RVC repo plus the T-GO helper repo and run its setup script. |
| `import-project` | 6 | Copy a prepared project folder (with checkpoints) into the RVC directory. |
| `install` | 6 | Execute `download_files.py` and install Python dependencies used in the notebook. |
| `split-audio` | 8 | Split recordings into shorter segments based on silence detection. |
| `preprocess` | 9 | Convert audio to mono WAV with a 44.1 kHz sample rate. |
| `set-dataset` | 11 | Update `configs/config.json` with the dataset path. |
| `train` | 12 | Launch RVC training with configurable hyperparameters. |
| `backup-weights` | 13 | Copy trained weights into a safe backup directory. |
| `launch` | 15 | Start the RVC inference WebUI. |
| `archive` | 17 | Zip the entire RVC project for download. |
| `validate` | 18 | Verify the Python environment and install missing libraries. |
| `cleanup` | 19 | Remove temporary folders to free disk space. |
| `describe-training` | 20 | Print a ready-to-run command for training on another dataset. |
| `ensure-packages` | 21 | Install optional advanced packages. |
| `verify` | 22 | Confirm that critical directories and files exist. |
| `custom` | 23 | Execute a custom training command inside the RVC directory. |
| `backup-project` | 24 | Create a complete backup of the RVC folder. |
| `export-paths` | — | Export resolved filesystem paths to JSON for debugging or scripting. |

## Build an Android APK

The Kivy UI is ready for mobile packaging. The repository includes a
`buildozer.spec` and an Android-friendly entry point (`main.py`). Follow these
steps on Linux (recommended) to generate an installable APK:

1. Install OS-level prerequisites:
   ```bash
   sudo apt update
   sudo apt install openjdk-17-jdk python3-venv python3-pip unzip git
   pip install --upgrade pip
   pip install buildozer Cython==0.29.36
   ```
2. (Optional) Build inside a clean virtual environment: `python -m venv venv && source venv/bin/activate`.
3. From the repository root run `buildozer android debug`. The first build
   downloads the Android SDK/NDK and may take a while.
4. When the build finishes, the debug APK will be available under
   `bin/VoiceClonerCompanion-0.1.0-armeabi-v7a-debug.apk` (and variants for
   other ABIs).
5. Install the APK on a device with `adb install bin/VoiceClonerCompanion-0.1.0-armeabi-v7a-debug.apk`
   or let Buildozer deploy automatically via `buildozer android deploy run`.

> **Note:** Android cannot directly run heavy shell tooling such as `git` or
> `pip` unless those binaries are available on the device (for example through
> Termux). The packaged UI focuses on guiding and monitoring the workflow while
> the actual training typically happens on a workstation or server that shares
> the same project directory (e.g., through cloud storage or SSHFS).

## Advanced usage

* Use `--base-dir` to run the toolkit against a different workspace:
  ```bash
  python -m voice_cloner --base-dir /data/rvc clone
  ```
* To run a fully custom training command:
  ```bash
  python -m voice_cloner custom python train.py -m custom_model -d dataset/44k --epochs 100
  ```
* Export the resolved directories to JSON:
  ```bash
  python -m voice_cloner export-paths paths.json
  ```

## Troubleshooting

* Ensure `ffmpeg` is installed; otherwise `pydub` cannot process audio files.
* The `install` command relies on `pip` being available in the active Python
  environment. If you are inside a virtual environment the command uses that
  interpreter.
* The toolkit does not mount Google Drive because it targets local execution.
  Instead, use `import-project`, `backup-weights`, and `backup-project` to move
  files between locations.

## License

The toolkit wraps the original open-source RVC repositories. Consult their
respective licenses in the cloned directories.
