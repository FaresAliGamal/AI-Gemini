"""Workflow steps that mirror the Colab notebook cells."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional

from .utils import Paths, Shell, ensure_directory, copytree, load_json, save_json


@dataclass
class TrainingConfig:
    model_name: str = "my_rvc_model"
    dataset_path: Path = Path("RVC/dataset/44k")
    save_every_epoch: int = 5
    total_epochs: int = 50
    batch_size: int = 8
    gpu: int = 0

    def to_command(self) -> List[str]:
        return [
            "python",
            "train.py",
            "-m",
            self.model_name,
            "-d",
            str(self.dataset_path),
            "--epochs",
            str(self.total_epochs),
            "--save_every_epoch",
            str(self.save_every_epoch),
            "--batch_size",
            str(self.batch_size),
            "--gpus",
            str(self.gpu),
        ]


class VoiceCloner:
    def __init__(self, base_dir: Path | str = Path(".")) -> None:
        self.paths = Paths().resolve(base_dir)
        self.shell = Shell(self.paths.rvc_dir)

    # --- Cell 5: clone repositories and run setup script ---
    def clone_repositories(self, *, update_existing: bool = False) -> None:
        base_shell = Shell(self.paths.base_dir)
        repo_targets = [
            ("https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI", self.paths.rvc_dir),
            ("https://github.com/T-GOO/T-GO", self.paths.base_dir / "T-GO"),
        ]
        for url, target in repo_targets:
            if target.exists():
                if update_existing:
                    print(f"🔄 Updating existing repository {target}...")
                    base_shell.run_logged(["git", "-C", str(target), "pull"])
                else:
                    print(f"✅ Repository already present: {target}")
            else:
                print(f"⬇️ Cloning {url} into {target}...")
                target.parent.mkdir(parents=True, exist_ok=True)
                base_shell.run_logged(["git", "clone", url, str(target)])

        tgo_script = self.paths.base_dir / "T-GO" / "T-GO.sh"
        if tgo_script.exists():
            print("▶️ Running T-GO setup script...")
            Shell(tgo_script.parent).run_logged(["bash", str(tgo_script)])
        else:
            print("ℹ️ T-GO setup script not found; skipping.")

    # --- Cell 6: move project from drive and install dependencies ---
    def move_project_to_rvc(self, source_folder: Path) -> None:
        source_folder = Path(source_folder)
        if not source_folder.exists():
            raise FileNotFoundError(f"Source folder does not exist: {source_folder}")

        dest_path = self.paths.rvc_dir / source_folder.name
        print(f"📦 Copying project from {source_folder} to {dest_path}...")
        copytree(source_folder, dest_path)

        print("📁 Listing .pth files in the copied project:")
        for path in dest_path.rglob("*.pth"):
            print(f" - {path}")

    def download_and_install_dependencies(self) -> None:
        print("⬇️ Running download_files.py...")
        self.shell.run_logged(["python", "download_files.py"])

        print("⬇️ Installing RVC requirements...")
        self.shell.run_logged(["pip", "install", "-r", "requirements.txt"])

        extra_packages = [
            "mega.py",
            "gdown==5.1.0",
            "pytube",
            "pydub",
            "gradio==3.42.0",
        ]
        for package in extra_packages:
            print(f"⬇️ Installing {package}...")
            self.shell.run_logged(["pip", "install", package])

    # --- Cell 8: split audio on silence ---
    def split_audio_on_silence(
        self,
        input_folder: Path | str,
        output_folder: Path | str,
        *,
        min_silence_len: int = 600,
        silence_thresh: int = -38,
        keep_silence: int = 300,
        min_chunk_length_ms: int = 2500,
    ) -> None:
        input_folder = Path(input_folder)
        output_folder = Path(output_folder)
        ensure_directory(output_folder)

        if not input_folder.exists():
            raise FileNotFoundError(f"Input folder not found: {input_folder}")

        try:
            from pydub import AudioSegment
            from pydub.silence import split_on_silence
        except ImportError as exc:
            raise RuntimeError(
                "pydub is required for splitting audio. Install it with 'pip install pydub'."
            ) from exc

        print(f"🔍 Scanning {input_folder} for audio files...")
        audio_extensions = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
        for file_path in input_folder.iterdir():
            if file_path.suffix.lower() not in audio_extensions:
                continue
            print(f"📂 Processing file: {file_path}")
            audio = AudioSegment.from_file(file_path)
            chunks = split_on_silence(
                audio,
                min_silence_len=min_silence_len,
                silence_thresh=silence_thresh,
                keep_silence=keep_silence,
            )

            valid_chunks = 0
            file_output_dir = output_folder / file_path.stem
            ensure_directory(file_output_dir)
            for i, chunk in enumerate(chunks, start=1):
                if len(chunk) < min_chunk_length_ms:
                    print(f"⚠️ Skipping short chunk ({len(chunk)} ms)")
                    continue
                chunk_name = file_output_dir / f"chunk_{i}.wav"
                chunk.export(chunk_name, format="wav")
                valid_chunks += 1
                print(f"✅ Saved chunk: {chunk_name} ({len(chunk)} ms)")
            print(f"✨ Saved {valid_chunks} valid chunk(s) for {file_path.name}.")

    # --- Cell 9: preprocess audio to 44k mono ---
    def preprocess_audio(
        self,
        input_folder: Path | str,
        output_folder: Path | str,
        *,
        sample_rate: int = 44100,
    ) -> None:
        input_folder = Path(input_folder)
        output_folder = Path(output_folder)
        ensure_directory(output_folder)

        if not input_folder.exists():
            raise FileNotFoundError(f"Input folder not found: {input_folder}")

        try:
            from pydub import AudioSegment
        except ImportError as exc:
            raise RuntimeError(
                "pydub is required for preprocessing audio. Install it with 'pip install pydub'."
            ) from exc

        audio_extensions = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
        for file_name in os.listdir(input_folder):
            if Path(file_name).suffix.lower() not in audio_extensions:
                continue
            input_path = input_folder / file_name
            output_path = output_folder / (Path(file_name).stem + ".wav")
            print(f"🎚️ Converting {input_path} → {output_path}")
            audio = AudioSegment.from_file(input_path)
            audio = audio.set_channels(1).set_frame_rate(sample_rate)
            audio.export(output_path, format="wav")
            print(f"✅ Saved processed file: {output_path}")
        print("✨ Finished preprocessing audio files.")

    # --- Cell 11: update dataset path in config ---
    def update_dataset_path(self, dataset_path: Path | str) -> None:
        dataset_path = Path(dataset_path)
        if not dataset_path.exists():
            raise FileNotFoundError(f"Dataset folder not found: {dataset_path}")

        print(f"✅ Dataset folder found: {dataset_path}")
        print("📂 Files:")
        for file in dataset_path.iterdir():
            print(f" - {file.name}")

        config = load_json(self.paths.config_file)
        config["dataset_path"] = str(dataset_path)
        save_json(config, self.paths.config_file)
        print(f"✅ Updated config file: {self.paths.config_file}")

    # --- Cell 12: train model ---
    def train_model(self, config: TrainingConfig) -> None:
        if not config.dataset_path.exists():
            raise FileNotFoundError(f"Dataset path not found: {config.dataset_path}")

        command = config.to_command()
        print("🚀 Launching training with command:")
        print(" ".join(command))
        self.shell.run_logged(command)

    # --- Cell 13: backup weights ---
    def backup_weights(self, destination: Path | str) -> None:
        destination = Path(destination)
        ensure_directory(destination)

        if not self.paths.weights_dir.exists():
            raise FileNotFoundError("Weights directory not found. Train a model first.")

        for file_path in self.paths.weights_dir.iterdir():
            if file_path.is_file():
                shutil.copy2(file_path, destination / file_path.name)
                print(f"✅ Copied {file_path.name} → {destination}")
        print("✨ Weights backup completed.")

    # --- Cell 15: launch infer-web ---
    def launch_web_ui(self, *, share: bool = False) -> None:
        command = ["python", "infer-web.py", "--pycmd", "python"]
        if share:
            command.append("--share")
        print("🚀 Starting RVC WebUI...")
        self.shell.run_logged(command)

    # --- Cell 17: zip project ---
    def archive_project(self, archive_path: Path | str) -> Path:
        archive_path = Path(archive_path)
        base_name = archive_path.with_suffix("")
        print(f"📦 Creating archive {archive_path}...")
        shutil.make_archive(str(base_name), "zip", root_dir=self.paths.rvc_dir)
        return archive_path

    # --- Cell 18: environment validation ---
    def validate_environment(self) -> None:
        import importlib
        import sys

        print(f"🔍 Python version: {sys.version}")
        required_libs = ["torch", "numpy", "soundfile", "librosa", "pydub"]
        for lib in required_libs:
            try:
                importlib.import_module(lib)
                print(f"✅ {lib} is installed")
            except ImportError:
                print(f"❌ {lib} is missing; installing...")
                self.shell.run_logged(["pip", "install", lib])

        try:
            import torch

            if torch.cuda.is_available():
                print(f"✅ GPU detected: {torch.cuda.get_device_name(0)}")
            else:
                print("⚠️ No GPU detected. Training will use CPU.")
        except Exception as exc:
            print(f"⚠️ Could not query GPU information: {exc}")

    # --- Cell 19: cleanup ---
    def cleanup(self, folders: Iterable[Path | str]) -> None:
        for folder in folders:
            folder_path = Path(folder)
            if folder_path.exists():
                print(f"🧹 Removing {folder_path}...")
                shutil.rmtree(folder_path)
            else:
                print(f"ℹ️ Folder not found (skipping): {folder_path}")

    # --- Cell 20: print new model training command ---
    def describe_new_model_training(self, model_name: str, dataset_path: Path | str) -> TrainingConfig:
        dataset_path = Path(dataset_path)
        if not dataset_path.exists():
            raise FileNotFoundError(f"Dataset not found: {dataset_path}")

        print(f"✅ Preparing to train new model '{model_name}' using {dataset_path}")
        config = TrainingConfig(
            model_name=model_name,
            dataset_path=dataset_path,
            total_epochs=30,
            save_every_epoch=5,
            batch_size=6,
        )
        print("🚀 Suggested command:")
        print(" ".join(config.to_command()))
        return config

    # --- Cell 21: install extra packages ---
    def ensure_packages(self, packages: Iterable[tuple[str, Optional[str]]]) -> None:
        import importlib

        for package, import_name in packages:
            import_name = import_name or package
            try:
                importlib.import_module(import_name)
                print(f"✅ {package} already installed")
            except ImportError:
                print(f"⬇️ Installing {package}...")
                self.shell.run_logged(["pip", "install", package])

    # --- Cell 22: verify key folders ---
    def verify_paths(self, paths: Iterable[Path | str]) -> None:
        for path in paths:
            path = Path(path)
            if path.exists():
                item_count = len(list(path.iterdir())) if path.is_dir() else 1
                print(f"✅ {path} exists ({item_count} item(s))")
            else:
                print(f"❌ {path} is missing")

    # --- Cell 23: run custom command ---
    def run_custom_training(self, command: List[str]) -> None:
        print("🚀 Running custom training command:")
        print(" ".join(command))
        self.shell.run_logged(command)

    # --- Cell 24: backup environment ---
    def backup_environment(self, destination: Path | str) -> None:
        destination = Path(destination)
        ensure_directory(destination)
        dest = destination / self.paths.rvc_dir.name
        print(f"💾 Backing up RVC folder to {dest}...")
        copytree(self.paths.rvc_dir, dest)
        print("✨ Backup completed.")
