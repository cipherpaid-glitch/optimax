"""Data models shared by detection, optimizer and UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .util import format_ago, human_size


@dataclass
class Game:
    id: str
    launcher: str  # steam | lutris | heroic | bottles | desktop
    launcher_label: str
    name: str
    app_id: str
    install_path: str = ""
    install_size: int = 0
    last_played: int = 0
    cover: str = ""
    icon_path: str = ""
    launch_options: str = ""
    config_path: str = ""
    runner: str = ""
    slug: str = ""
    description: str = ""
    installed: bool = True
    launchable: bool = True
    launch_cmd: list[str] = field(default_factory=list)
    source_detail: str = ""
    # For Heroic and other launchers where cover art is a remote URL.
    cover_remote: str = ""
    # Desktop-entry specific fields.
    desktop_exec: str = ""
    desktop_path: str = ""

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "launcher": self.launcher,
            "launcher_label": self.launcher_label,
            "name": self.name,
            "app_id": self.app_id,
            "install_path": self.install_path,
            "install_size": int(self.install_size or 0),
            "install_size_text": human_size(self.install_size),
            "last_played": int(self.last_played or 0),
            "last_played_text": format_ago(self.last_played),
            "cover": self.cover,
            "cover_remote": self.cover_remote,
            "icon_path": self.icon_path,
            "launch_options": self.launch_options,
            "config_path": self.config_path,
            "runner": self.runner,
            "slug": self.slug,
            "description": self.description,
            "installed": bool(self.installed),
            "launchable": bool(self.launchable),
            "launch_cmd": list(self.launch_cmd),
            "source_detail": self.source_detail,
            "desktop_exec": self.desktop_exec,
            "desktop_path": self.desktop_path,
        }


def file_uri(path: str | Path | None) -> str:
    if not path:
        return ""
    try:
        return Path(path).expanduser().resolve().as_uri()
    except (OSError, ValueError):
        return ""
