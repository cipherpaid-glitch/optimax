"""Filesystem locations used by Optimax.

Everything is resolved lazily so tests can redirect the app's own data directory
with ``OPTIMAX_DATA_DIR`` without touching real user configuration.
"""

from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    return Path.home()


def data_dir() -> Path:
    override = os.environ.get("OPTIMAX_DATA_DIR")
    if override:
        return Path(override).expanduser()
    return home() / ".local" / "share" / "optimax"


def backups_dir() -> Path:
    return data_dir() / "backups"


def state_path() -> Path:
    return data_dir() / "state.json"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def mangohud_log_dir() -> Path:
    return data_dir() / "mangohud"


def shader_backups_index() -> Path:
    return data_dir() / "shader_cache_backups.json"


def shader_backups_dir() -> Path:
    return data_dir() / "shader-cache-backups"


def steam_roots() -> list[Path]:
    """Common native and Flatpak Steam root candidates, existing ones only."""
    candidates = [
        home() / ".local" / "share" / "Steam",
        home() / ".steam" / "steam",
        home() / ".steam" / "root",
        home() / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
        home() / ".var" / "app" / "com.valvesoftware.Steam" / "data" / "Steam",
    ]
    out: list[Path] = []
    seen: set[str] = set()
    for c in candidates:
        try:
            if c.exists():
                real = str(c.resolve())
                if real not in seen:
                    seen.add(real)
                    out.append(c)
        except OSError:
            continue
    return out


def lutris_data_roots() -> list[Path]:
    return [
        home() / ".local" / "share" / "lutris",
        home() / ".var" / "app" / "net.lutris.Lutris" / "data" / "lutris",
    ]


def lutris_config_roots() -> list[Path]:
    return [
        home() / ".config" / "lutris",
        home() / ".var" / "app" / "net.lutris.Lutris" / "config" / "lutris",
    ]


def heroic_config_roots() -> list[Path]:
    return [
        home() / ".config" / "heroic",
        home() / ".var" / "app" / "com.heroicgameslauncher.hgl" / "config" / "heroic",
    ]


def bottles_roots() -> list[Path]:
    return [
        home() / ".local" / "share" / "bottles",
        home() / ".var" / "app" / "com.usebottles.bottles" / "data" / "bottles",
    ]


def applications_dirs() -> list[Path]:
    dirs = [home() / ".local" / "share" / "applications"]
    xdg = os.environ.get("XDG_DATA_DIRS", "")
    for d in xdg.split(":"):
        if d and d.strip():
            p = Path(d) / "applications"
            if p.exists():
                dirs.append(p)
    return [d for d in dirs if d.exists()]
