"""Command line interface for orchestrating voice cloning tasks."""
from __future__ import annotations

import argparse
from pathlib import Path

from .steps import TrainingConfig, VoiceCloner
from .utils import Paths, export_paths


class HelpFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


def build_parser() -> argparse.ArgumentParser:
    description = """Automate the Retrieval-based Voice Conversion (RVC) workflow.

The commands map directly to the Google Colab notebook cells provided in the
user request. Each subcommand exposes the relevant parameters so you can run
only the steps you need on your local machine."""

    parser = argparse.ArgumentParser(description=description, formatter_class=HelpFormatter)
    parser.add_argument(
        "--base-dir",
        type=Path,
        default=Path.cwd(),
        help="Root directory where the RVC repository will live",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("ui", help="Launch the graphical interface")

    # Cell 5: clone repositories
    clone_parser = subparsers.add_parser("clone", help="Clone RVC and T-GO repositories", formatter_class=HelpFormatter)
    clone_parser.add_argument("--update", action="store_true", help="Pull the latest changes when the repo already exists")

    # Cell 6: move project and install dependencies
    move_parser = subparsers.add_parser("import-project", help="Copy a project folder into the RVC directory")
    move_parser.add_argument("source", type=Path, help="Path to the source project folder")

    subparsers.add_parser("install", help="Download files and install Python dependencies")

    # Cell 8
    split_parser = subparsers.add_parser("split-audio", help="Split long recordings using silence detection")
    split_parser.add_argument("input", type=Path, help="Directory containing the raw audio files")
    split_parser.add_argument("output", type=Path, help="Directory where the chunks will be stored")
    split_parser.add_argument("--min-silence-len", type=int, default=600)
    split_parser.add_argument("--silence-thresh", type=int, default=-38)
    split_parser.add_argument("--keep-silence", type=int, default=300)
    split_parser.add_argument("--min-chunk-length", type=int, default=2500)

    # Cell 9
    preprocess_parser = subparsers.add_parser("preprocess", help="Convert audio to mono 44.1k WAV")
    preprocess_parser.add_argument("input", type=Path, help="Directory with raw audio files")
    preprocess_parser.add_argument("output", type=Path, help="Destination for converted files")
    preprocess_parser.add_argument("--sample-rate", type=int, default=44100)

    # Cell 11
    config_parser = subparsers.add_parser("set-dataset", help="Update the dataset path in the RVC config")
    config_parser.add_argument("dataset", type=Path, help="Directory with prepared training audio")

    # Cell 12
    train_parser = subparsers.add_parser("train", help="Start model training")
    train_parser.add_argument("--model-name", default="my_rvc_model")
    train_parser.add_argument("--dataset", type=Path, default=Path("RVC/dataset/44k"))
    train_parser.add_argument("--epochs", type=int, default=50)
    train_parser.add_argument("--save-every", type=int, default=5)
    train_parser.add_argument("--batch-size", type=int, default=8)
    train_parser.add_argument("--gpu", type=int, default=0)

    # Cell 13
    backup_parser = subparsers.add_parser("backup-weights", help="Copy trained weights to a safe location")
    backup_parser.add_argument("destination", type=Path, help="Destination directory for the weights")

    # Cell 15
    launch_parser = subparsers.add_parser("launch", help="Start the RVC WebUI for inference")
    launch_parser.add_argument("--share", action="store_true", help="Use Gradio share mode")

    # Cell 17
    archive_parser = subparsers.add_parser("archive", help="Zip the entire RVC project")
    archive_parser.add_argument("archive", type=Path, help="Path for the resulting zip archive")

    # Cell 18
    subparsers.add_parser("validate", help="Check Python environment and dependencies")

    # Cell 19
    cleanup_parser = subparsers.add_parser("cleanup", help="Remove temporary folders")
    cleanup_parser.add_argument("paths", type=Path, nargs="+", help="Folders to remove")

    # Cell 20
    describe_parser = subparsers.add_parser("describe-training", help="Preview a command for training a new dataset")
    describe_parser.add_argument("model", help="Name for the new model")
    describe_parser.add_argument("dataset", type=Path, help="Dataset directory for the new model")

    # Cell 21
    packages_parser = subparsers.add_parser("ensure-packages", help="Install optional advanced packages")
    packages_parser.add_argument(
        "packages",
        nargs="*",
        default=[
            "numpy",
            "scipy",
            "librosa",
            "pydub",
            "soundfile",
            "praat-parselmouth",
            "faiss-cpu",
            "numba",
        ],
        help="List of packages to ensure are installed",
    )

    # Cell 22
    verify_parser = subparsers.add_parser("verify", help="Check that important folders exist")
    verify_parser.add_argument("paths", type=Path, nargs="+", help="Paths to verify")

    # Cell 23
    custom_parser = subparsers.add_parser("custom", help="Run a custom training command")
    custom_parser.add_argument(
        "cmd",
        nargs=argparse.REMAINDER,
        metavar="COMMAND",
        help="Command to execute inside the RVC directory",
    )

    # Cell 24
    backup_project_parser = subparsers.add_parser("backup-project", help="Create a full backup of the RVC folder")
    backup_project_parser.add_argument("destination", type=Path, help="Destination directory for the backup")

    # Utility: export resolved paths
    export_parser = subparsers.add_parser("export-paths", help="Export resolved paths to JSON for inspection")
    export_parser.add_argument("output", type=Path, help="Destination JSON file")

    return parser


def dispatch(args: argparse.Namespace) -> None:
    if args.command == "ui":
        from .ui import launch_app

        launch_app(base_dir=args.base_dir)
        return

    cloner = VoiceCloner(args.base_dir)

    if args.command == "clone":
        cloner.clone_repositories(update_existing=args.update)
    elif args.command == "import-project":
        cloner.move_project_to_rvc(args.source)
    elif args.command == "install":
        cloner.download_and_install_dependencies()
    elif args.command == "split-audio":
        cloner.split_audio_on_silence(
            args.input,
            args.output,
            min_silence_len=args.min_silence_len,
            silence_thresh=args.silence_thresh,
            keep_silence=args.keep_silence,
            min_chunk_length_ms=args.min_chunk_length,
        )
    elif args.command == "preprocess":
        cloner.preprocess_audio(args.input, args.output, sample_rate=args.sample_rate)
    elif args.command == "set-dataset":
        cloner.update_dataset_path(args.dataset)
    elif args.command == "train":
        config = TrainingConfig(
            model_name=args.model_name,
            dataset_path=args.dataset,
            total_epochs=args.epochs,
            save_every_epoch=args.save_every,
            batch_size=args.batch_size,
            gpu=args.gpu,
        )
        cloner.train_model(config)
    elif args.command == "backup-weights":
        cloner.backup_weights(args.destination)
    elif args.command == "launch":
        cloner.launch_web_ui(share=args.share)
    elif args.command == "archive":
        cloner.archive_project(args.archive)
    elif args.command == "validate":
        cloner.validate_environment()
    elif args.command == "cleanup":
        cloner.cleanup(args.paths)
    elif args.command == "describe-training":
        cloner.describe_new_model_training(args.model, args.dataset)
    elif args.command == "ensure-packages":
        cloner.ensure_packages((pkg, None) for pkg in args.packages)
    elif args.command == "verify":
        cloner.verify_paths(args.paths)
    elif args.command == "custom":
        if not args.cmd:
            raise SystemExit("Provide a command to execute after 'custom'.")
        cloner.run_custom_training(args.cmd)
    elif args.command == "backup-project":
        cloner.backup_environment(args.destination)
    elif args.command == "export-paths":
        export_paths(cloner.paths, args.output)
    else:
        raise SystemExit(f"Unknown command {args.command}")


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    dispatch(args)


if __name__ == "__main__":
    main()
