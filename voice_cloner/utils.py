"""Utility helpers for the voice cloning CLI."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable, Mapping, Optional


@dataclass
class CommandResult:
    """Result of running a shell command."""

    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def raise_for_status(self, message: Optional[str] = None) -> "CommandResult":
        if not self.ok:
            raise RuntimeError(message or self.stderr or f"Command failed with code {self.returncode}")
        return self


class Shell:
    """Run shell commands with useful defaults."""

    def __init__(self, cwd: Optional[Path] = None, env: Optional[Mapping[str, str]] = None) -> None:
        self.cwd = Path(cwd) if cwd else None
        self.env = os.environ.copy()
        if env:
            self.env.update(env)

    def run(self, command: Iterable[str], *, check: bool = False) -> CommandResult:
        process = subprocess.run(
            list(command),
            cwd=str(self.cwd) if self.cwd else None,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = CommandResult(process.returncode, process.stdout, process.stderr)
        if check:
            result.raise_for_status()
        return result

    def run_logged(self, command: Iterable[str]) -> CommandResult:
        """Run a command and echo its output to stdout/stderr."""

        result = self.run(command, check=True)
        if result.stdout:
            print(result.stdout.rstrip())
        if result.stderr:
            print(result.stderr.rstrip())
        return result


@dataclass
class Paths:
    base_dir: Path = Path(".")
    rvc_dir: Path = Path("RVC")
    project_backup_dir: Path = Path.home() / "RVC_Environment_Backup"
    drive_weights_dir: Path = Path.home() / "RVC_Models_Backup"
    raw_dataset_dir: Path = Path("RVC/dataset/raw")
    split_dataset_dir: Path = Path("RVC/dataset/split")
    processed_dataset_dir: Path = Path("RVC/dataset/44k")
    logs_dir: Path = Path("RVC/logs")
    weights_dir: Path = Path("RVC/assets/weights")
    config_file: Path = Path("RVC/configs/config.json")

    def resolve(self, base_dir: Optional[Path] = None) -> "Paths":
        base_dir = Path(base_dir) if base_dir else self.base_dir
        return Paths(
            base_dir=base_dir,
            rvc_dir=(base_dir / self.rvc_dir).resolve(),
            project_backup_dir=self.project_backup_dir.expanduser().resolve(),
            drive_weights_dir=self.drive_weights_dir.expanduser().resolve(),
            raw_dataset_dir=(base_dir / self.raw_dataset_dir).resolve(),
            split_dataset_dir=(base_dir / self.split_dataset_dir).resolve(),
            processed_dataset_dir=(base_dir / self.processed_dataset_dir).resolve(),
            logs_dir=(base_dir / self.logs_dir).resolve(),
            weights_dir=(base_dir / self.weights_dir).resolve(),
            config_file=(base_dir / self.config_file).resolve(),
        )


def ensure_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def copytree(src: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def save_json(data: Mapping, path: Path) -> None:
    ensure_directory(path.parent)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=4, ensure_ascii=False)


def load_json(path: Path) -> Mapping:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def export_paths(paths: Paths, dest: Path) -> None:
    ensure_directory(dest.parent)
    with dest.open("w", encoding="utf-8") as fh:
        json.dump(asdict(paths), fh, indent=4, default=str)
