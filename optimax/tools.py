"""Detection of external gaming and desktop tools (read-only)."""

from __future__ import annotations

import os
from typing import Any

from .util import which

# key -> metadata. The key is the executable looked up on PATH unless a custom
# resolver is used below.
TOOL_DEFS: dict[str, dict[str, str]] = {
    "gamemoderun": {
        "label": "GameMode",
        "purpose": "Switches CPU governor to performance and lowers latency while a game runs.",
        "package": "gamemode lib32-gamemode",
        "hint": "sudo pacman -S --needed gamemode lib32-gamemode",
        "env": "GAMEMODERUN",
    },
    "mangohud": {
        "label": "MangoHud",
        "purpose": "In-game FPS / frame-time overlay and logging for the live monitor.",
        "package": "mangohud lib32-mangohud",
        "hint": "sudo pacman -S --needed mangohud lib32-mangohud",
        "env": "MANGOHUD",
    },
    "gamescope": {
        "label": "Gamescope",
        "purpose": "Micro-compositor for resolution scaling, FPS limits and HDR/VRR control.",
        "package": "gamescope",
        "hint": "sudo pacman -S --needed gamescope",
        "env": "GAMESCOPE",
    },
    "steam": {
        "label": "Steam",
        "purpose": "Steam launcher for starting Steam games.",
        "package": "steam",
        "hint": "Install Steam from CachyOS packages or Flatpak.",
    },
    "lutris": {
        "label": "Lutris",
        "purpose": "Launcher for Lutris-managed games.",
        "package": "lutris",
        "hint": "sudo pacman -S --needed lutris",
    },
    "heroic": {
        "label": "Heroic",
        "purpose": "Heroic Games Launcher for Epic / GOG / Amazon titles.",
        "package": "heroic-games-launcher-bin",
        "hint": "Install Heroic from the AUR or Flatpak.",
    },
    "bottles": {
        "label": "Bottles",
        "purpose": "Flatpak-based Windows prefix manager.",
        "package": "bottles",
        "hint": "flatpak install flathub com.usebottles.bottles",
    },
    "kscreen-doctor": {
        "label": "KScreen Doctor",
        "purpose": "Reads display mode, VRR and HDR capability from KDE.",
        "package": "libkscreen",
        "hint": "sudo pacman -S --needed libkscreen",
    },
    "qdbus6": {
        "label": "Qt D-Bus tool",
        "purpose": "Controls KWin effects and the KDE screen locker.",
        "package": "qt6-tools",
        "hint": "sudo pacman -S --needed qt6-tools",
    },
    "pkexec": {
        "label": "pkexec (polkit)",
        "purpose": "Asks for administrator approval before changing the CPU governor.",
        "package": "polkit",
        "hint": "sudo pacman -S --needed polkit",
    },
    "systemd-inhibit": {
        "label": "systemd-inhibit",
        "purpose": "Blocks idle suspend and lid-close sleep during gaming sessions.",
        "package": "systemd",
        "hint": "Provided by systemd.",
    },
    "nvidia-smi": {
        "label": "nvidia-smi",
        "purpose": "NVIDIA GPU usage and temperature telemetry.",
        "package": "nvidia-utils",
        "hint": "sudo pacman -S --needed nvidia-utils",
    },
}

_COMBINED_HINT = (
    "sudo pacman -S --needed gamemode lib32-gamemode mangohud lib32-mangohud gamescope"
)


def tool_path(key: str) -> str | None:
    if key == "heroic":
        for name in ("heroic", "heroic-games-launcher", "heroic-games-launcher-bin"):
            found = which(name)
            if found:
                return found
        return None
    found = which(key)
    if found:
        return found
    # Flatpak exports are sometimes only visible to the session, not to us.
    if key in ("steam", "lutris", "heroic"):
        for base in (
            os.path.expanduser("~/.local/share/flatpak/exports/bin"),
            "/var/lib/flatpak/exports/bin",
        ):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                low = entry.lower()
                if key == "steam" and low.endswith("steam"):
                    return os.path.join(base, entry)
                if key == "heroic" and "heroic" in low:
                    return os.path.join(base, entry)
                if key == "lutris" and low.endswith("lutris"):
                    return os.path.join(base, entry)
    return None


def tool_status() -> dict[str, dict[str, Any]]:
    """Return availability metadata for every known tool."""
    out: dict[str, dict[str, Any]] = {}
    for key, meta in TOOL_DEFS.items():
        path = tool_path(key)
        out[key] = {
            "key": key,
            "available": bool(path),
            "path": path or "",
            "label": meta["label"],
            "purpose": meta["purpose"],
            "package": meta["package"],
            "hint": meta["hint"],
        }
    return out


def missing_gaming_tools(status: dict[str, dict[str, Any]] | None = None) -> list[str]:
    status = status or tool_status()
    return [k for k in ("gamemoderun", "mangohud", "gamescope") if not status[k]["available"]]


def combined_install_hint() -> str:
    return _COMBINED_HINT
