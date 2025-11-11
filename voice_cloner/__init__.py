"""Voice cloning automation toolkit."""

from __future__ import annotations

from pathlib import Path

from .cli import main

__all__ = ["main", "launch_app"]


def launch_app(*, base_dir: str | Path | None = None) -> None:
    from .ui import launch_app as _launch_app

    _launch_app(base_dir=Path(base_dir) if base_dir is not None else None)
