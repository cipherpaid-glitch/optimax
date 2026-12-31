"""Per-game optimization: presets, launch wrappers, preview/apply with backups.

Flow:
  1. ``create_preview(...)`` computes the exact change (before/after text, files
     touched, wrapper tokens, skipped tools, tweaks) and returns a one-time token.
  2. The UI shows that preview and asks for confirmation.
  3. ``apply_preview(token, ...)`` verifies the target file has not changed since
     the preview, backs it up under the app data dir and writes it atomically.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shlex
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import paths, tools
from .models import Game
from .util import (
    VdfParseError,
    backup_file,
    load_json,
    save_json,
    sha256_text,
    vdf_get,
    vdf_get_str,
    vdf_parse,
    vdf_serialize,
    vdf_set_str,
    write_text_atomic,
)

PRESET_ORDER = ["competitive", "balanced", "cinematic"]

PRESET_DEFS: dict[str, dict[str, Any]] = {
    "competitive": {
        "id": "competitive",
        "name": "Competitive",
        "tagline": "Maximum FPS, minimum latency",
        "description": "Runs the game fullscreen through GameMode + MangoHud with the performance CPU governor, KDE visual effects unloaded and screen lock/sleep blocked.",
        "bullets": [
            "GameMode + MangoHud wrapper (when installed)",
            "gamescope fullscreen at native resolution, Adaptive Sync only if the display supports VRR",
            "Performance CPU governor via pkexec while the preset is active",
            "Unload KDE visual effects (reloaded afterwards)",
            "Block screen lock, idle suspend and lid-switch sleep",
        ],
        "use_gamemode": True,
        "use_mangohud": True,
        "use_gamescope": True,
        "vrr": "auto",
        "hdr": False,
        "tweaks": ["cpu_governor", "kde_effects", "inhibit"],
    },
    "balanced": {
        "id": "balanced",
        "name": "Balanced",
        "tagline": "Smooth and quiet everyday play",
        "description": "Adds GameMode + MangoHud and fullscreen gamescope without changing the CPU governor or KDE effects, and keeps the screen awake while playing.",
        "bullets": [
            "GameMode + MangoHud wrapper (when installed)",
            "gamescope fullscreen at native resolution (no forced VRR/HDR)",
            "Keeps your current CPU governor and KDE effects",
            "Block screen lock, idle suspend and lid-switch sleep",
        ],
        "use_gamemode": True,
        "use_mangohud": True,
        "use_gamescope": True,
        "vrr": False,
        "hdr": False,
        "tweaks": ["inhibit"],
    },
    "cinematic": {
        "id": "cinematic",
        "name": "Cinematic",
        "tagline": "Best visuals on capable displays",
        "description": "GameMode + MangoHud + fullscreen gamescope with Adaptive Sync and HDR requested only when the display and KDE session actually support them.",
        "bullets": [
            "GameMode + MangoHud wrapper (when installed)",
            "gamescope fullscreen at native resolution and highest refresh",
            "Adaptive Sync / VRR and HDR only if the display is capable (and HDR enabled in KDE)",
            "Keeps your current CPU governor and KDE effects",
            "Block screen lock, idle suspend and lid-switch sleep",
        ],
        "use_gamemode": True,
        "use_mangohud": True,
        "use_gamescope": True,
        "vrr": "auto",
        "hdr": "auto",
        "tweaks": ["inhibit"],
    },
}

TWEAK_TITLES = {
    "cpu_governor": "Performance CPU governor",
    "kde_effects": "Unload KDE visual effects",
    "inhibit": "Prevent screen lock & sleep",
}

_PREVIEW_TTL = 15 * 60  # seconds


def preset_name(preset_id: str) -> str:
    if preset_id in PRESET_DEFS:
        return PRESET_DEFS[preset_id]["name"]
    if preset_id == "original":
        return "Original (reverted)"
    return ""


def _is_steam_running() -> bool:
    try:
        import psutil  # type: ignore

        for p in psutil.process_iter(["name"]):
            name = (p.info.get("name") or "").lower()
            if name in ("steam", "steamwebhelper"):
                return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# Wrapper / options builder
# ---------------------------------------------------------------------------

def _mangohud_config() -> str:
    out_dir = str(paths.mangohud_log_dir())
    return f"read_cfg,output_folder={out_dir},autostart_log=1,log_interval=1000"


def _mangohud_env(prefix: str = "") -> str:
    cfg = _mangohud_config()
    value = (prefix + cfg) if prefix else cfg
    if any(ch.isspace() for ch in value) or '"' in value:
        value = '"' + value.replace('"', '\\"') + '"'
    return f"MANGOHUD_CONFIG={value}"


def _skipped_entry(key: str) -> dict[str, str]:
    meta = tools.TOOL_DEFS[key]
    return {"tool": key, "label": meta["label"], "hint": meta["hint"], "purpose": meta["purpose"]}


def compute_plan_options(
    preset_id: str,
    tools_status: dict[str, dict[str, Any]],
    display: dict[str, Any],
    extra_opts: str = "",
) -> dict[str, Any]:
    """Resolve which wrapper components and gamescope flags apply for a preset."""
    preset = PRESET_DEFS[preset_id]
    used: list[str] = []
    skipped: list[dict[str, str]] = []
    notes: list[str] = []
    warnings: list[str] = []

    want_gamemode = bool(preset["use_gamemode"])
    want_mangohud = bool(preset["use_mangohud"])
    want_gamescope = bool(preset["use_gamescope"])

    gamemode = want_gamemode and tools_status.get("gamemoderun", {}).get("available", False)
    mangohud = want_mangohud and tools_status.get("mangohud", {}).get("available", False)
    gamescope = want_gamescope and tools_status.get("gamescope", {}).get("available", False)
    if want_gamemode and not gamemode:
        skipped.append(_skipped_entry("gamemoderun"))
    if want_mangohud and not mangohud:
        skipped.append(_skipped_entry("mangohud"))
    if want_gamescope and not gamescope:
        skipped.append(_skipped_entry("gamescope"))

    # gamescope options resolved from the real display
    gs_opts: list[str] = []
    gs_requested_vrr = False
    gs_requested_hdr = False
    gs_hdr_supported = False
    if gamescope:
        width = int(display.get("width") or 0)
        height = int(display.get("height") or 0)
        refresh = float(display.get("refresh_hz") or 0.0)
        if width > 0 and height > 0 and refresh > 0:
            gs_opts += ["-W", str(width), "-H", str(height), "-r", str(int(round(refresh)))]
        elif display.get("available"):
            notes.append("Display mode is unknown; gamescope runs fullscreen at the game's default resolution.")
        else:
            notes.append("Display information is unavailable; gamescope runs fullscreen without an explicit resolution.")
        gs_opts.append("-f")

        if preset.get("vrr") == "auto":
            if display.get("vrr_capable"):
                gs_opts.append("--adaptive-sync")
                gs_requested_vrr = True
                if not display.get("vrr_enabled"):
                    notes.append("Display supports VRR but Adaptive Sync is currently off in KDE; --adaptive-sync is added and will take effect once VRR is enabled.")
            else:
                notes.append("VRR is not supported by this display; Adaptive Sync flag is omitted.")
        if preset.get("hdr") == "auto":
            if display.get("hdr_capable"):
                gs_hdr_supported = True
                if display.get("hdr_enabled"):
                    gs_opts.append("--hdr-enabled")
                    gs_requested_hdr = True
                else:
                    notes.append("Display supports HDR but HDR is disabled in KDE; --hdr-enabled is omitted.")
            else:
                notes.append("HDR is not supported by this display; HDR flag is omitted.")

    extra = " ".join((extra_opts or "").split())
    if extra:
        if gamescope:
            try:
                gs_opts += shlex.split(extra)
            except ValueError:
                gs_opts += extra.split()
            notes.append(f"Extra gamescope options: {extra}")
        else:
            notes.append("Extra gamescope options were ignored because gamescope is not available.")

    # Build textual wrapper (Steam / desktop style)
    tokens: list[str] = []
    env_prefix = _mangohud_env() if mangohud else ""
    if gamemode:
        tokens.append("gamemoderun")
        used.append("gamemode")
    if gamescope:
        tokens.append("gamescope")
        tokens += gs_opts
        tokens.append("--")
        used.append("gamescope")
    if mangohud:
        tokens.append("mangohud")
        used.append("mangohud")

    prefix = " ".join(shlex.quote(t) if (t and any(c in t for c in " \t\"'")) else t for t in tokens)
    if env_prefix:
        prefix = f"{env_prefix} {prefix}".strip()
    command = f"{prefix} %command%" if prefix else "%command%"
    # "env_prefix" is only meaningful when something follows it; with no wrapper
    # components there is nothing to instrument.
    has_wrapper = bool(tokens)

    return {
        "preset_id": preset_id,
        "preset_name": preset["name"],
        "used": used,
        "skipped": skipped,
        "notes": notes,
        "warnings": warnings,
        "gamemode": gamemode,
        "mangohud": mangohud,
        "gamescope": gamescope,
        "gamescope_opts": gs_opts,
        "gamescope_opts_text": " ".join(gs_opts),
        "vrr_requested": gs_requested_vrr,
        "hdr_requested": gs_requested_hdr,
        "hdr_supported": gs_hdr_supported,
        "prefix": prefix,
        "steam_command": command if has_wrapper else "",
        "has_wrapper": has_wrapper,
        "mangohud_env": env_prefix,
        "tweaks": list(preset.get("tweaks") or []),
    }


# ---------------------------------------------------------------------------
# Launcher-specific target builders
# ---------------------------------------------------------------------------

_STEAM_STORE_KEYS = ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps")


def _desktop_parse_exec(text: str) -> dict[str, Any]:
    """Return info about the [Desktop Entry] Exec line in a .desktop file."""
    lines = text.splitlines(keepends=True)
    section = ""
    exec_index = -1
    original_index = -1
    original_exec = ""
    exec_value = ""
    for i, raw in enumerate(lines):
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            continue
        if section != "[Desktop Entry]" or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        if key == "Exec" and exec_index < 0:
            exec_index = i
            exec_value = value.strip()
        elif key == "X-Optimax-OriginalExec":
            original_index = i
            original_exec = value.strip()
    return {
        "lines": lines,
        "exec_index": exec_index,
        "exec": exec_value,
        "original_index": original_index,
        "original_exec": original_exec,
        "base_exec": original_exec or exec_value,
    }


def _desktop_with_exec(text: str, new_exec: str | None, original_exec: str | None, preset_id: str) -> str:
    """Rewrite the Exec= line and bookkeeping keys of a .desktop file."""
    lines = text.splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    # Split into sections so we only touch [Desktop Entry].
    out: list[str] = []
    section = ""
    inserted = False
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section == "[Desktop Entry]" and not inserted:
                out.extend(_desktop_extra_keys(original_exec, preset_id, newline))
                inserted = True
            section = stripped
            out.append(raw)
            continue
        if section == "[Desktop Entry]" and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key == "Exec":
                if new_exec is not None:
                    out.append(f"Exec={new_exec}{newline}")
                # Exec removed when new_exec is None (should not happen)
                continue
            if key in ("X-Optimax-OriginalExec", "X-Optimax-Preset"):
                continue
        out.append(raw)
    if section == "[Desktop Entry]" and not inserted:
        out.extend(_desktop_extra_keys(original_exec, preset_id, newline))
    elif not any(l.strip() == "[Desktop Entry]" for l in lines):
        # No desktop entry section: leave content as-is
        return text
    return "".join(out)


def _desktop_extra_keys(original_exec: str | None, preset_id: str, newline: str) -> list[str]:
    keys: list[str] = []
    if original_exec:
        keys.append(f"X-Optimax-OriginalExec={original_exec}{newline}")
    if preset_id and preset_id != "original":
        keys.append(f"X-Optimax-Preset={preset_id}{newline}")
    return keys


def _heroic_parse(path: Path, app_name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = load_json(path, None)
    doc = raw if isinstance(raw, dict) else {}
    inner = doc.get(app_name)
    settings = dict(inner) if isinstance(inner, dict) else {}
    return doc, settings


def _heroic_merge(doc: dict[str, Any], app_name: str, settings: dict[str, Any]) -> str:
    out = copy.deepcopy(doc)
    out[app_name] = settings
    out.setdefault("version", "v0")
    out.setdefault("explicit", True)
    return json.dumps(out, indent=2, ensure_ascii=False) + "\n"


def _lutris_load(path: Path) -> tuple[dict[str, Any], str | None]:
    try:
        import yaml  # type: ignore
    except Exception as exc:  # pragma: no cover
        return {}, f"PyYAML is unavailable: {exc}"
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return {}, f"Cannot read Lutris config: {exc}"
    try:
        data = yaml.safe_load(raw)
    except Exception as exc:
        return {}, f"Lutris config is not valid YAML: {exc}"
    # Lutris game configs are normally a mapping at the root. Some files carry
    # a top-level "game" key wrapping the mapping.
    if isinstance(data, dict) and isinstance(data.get("game"), dict) and "system" not in data:
        data = data["game"]
    if not isinstance(data, dict):
        return {}, "Lutris config has an unexpected structure."
    return data, None


def _lutris_dump(data: dict[str, Any]) -> str:
    import yaml  # type: ignore

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False)


@dataclass
class Plan:
    supported: bool = False
    reason: str = ""
    mode: str = "none"  # steam | heroic | lutris | desktop | none
    target_path: str = ""
    target_label: str = ""
    before: str = ""
    after: str = ""
    changed: bool = False
    file_before: str | None = None
    file_after: str | None = None
    before_sha: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)
    used: list[str] = field(default_factory=list)
    original_record: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)


def _file_sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _build_steam_plan(
    game: Game, preset_id: str, opts: dict[str, Any], original_launch: str | None
) -> Plan:
    plan = Plan(mode="steam", used=list(opts["used"]), skipped=list(opts["skipped"]),
                notes=list(opts["notes"]), warnings=list(opts["warnings"]), options=opts)
    cfg = Path(game.config_path) if game.config_path else None
    if cfg is None or not cfg.is_file() or cfg.name != "localconfig.vdf":
        plan.reason = "Steam localconfig.vdf was not found for this game; launch options cannot be edited."
        return plan
    try:
        text = cfg.read_text(encoding="utf-8", errors="replace")
        tree = vdf_parse(text)
    except (OSError, VdfParseError) as exc:
        plan.reason = f"Could not parse {cfg.name}: {exc}"
        return plan
    apps = vdf_get(tree, *_STEAM_STORE_KEYS)
    app_node = None
    if apps is not None and apps.kind == "object":
        for raw_key, child in apps.entries:
            if raw_key == game.app_id:
                app_node = child
                break
    current = vdf_get_str(app_node, "LaunchOptions", default="") if app_node is not None else ""
    plan.supported = True
    plan.target_path = str(cfg)
    plan.target_label = "Steam launch options (localconfig.vdf)"
    plan.before = current
    plan.original_record = {"launch_options": current}

    if preset_id == "original":
        new_value = original_launch if original_launch is not None else current
    else:
        new_value = opts["steam_command"] if opts["has_wrapper"] else current
        if not opts["has_wrapper"]:
            plan.notes.append("No wrapper tools are installed, so launch options are left unchanged; only the preset and session tweaks are recorded.")
    plan.after = new_value
    plan.changed = new_value != current
    if not plan.changed:
        plan.file_after = None
        if _is_steam_running():
            plan.warnings.append("Steam is running. Close Steam before changing launch options so it cannot overwrite localconfig.vdf on exit.")
        return plan
    try:
        vdf_set_str(tree, (*_STEAM_STORE_KEYS, game.app_id, "LaunchOptions"), new_value)
        new_text = vdf_serialize(tree)
        # Sanity check: the serialized file must parse back to the same value.
        check = vdf_parse(new_text)
        got = vdf_get_str(vdf_get(check, *_STEAM_STORE_KEYS, game.app_id), "LaunchOptions", default="")
        if got != new_value:
            plan.supported = False
            plan.reason = "Internal verification of the Steam config edit failed; nothing will be written."
            return plan
    except (VdfParseError, ValueError) as exc:
        plan.supported = False
        plan.reason = f"Could not update Steam config: {exc}"
        return plan
    plan.file_before = text
    plan.file_after = new_text
    plan.before_sha = sha256_text(text)
    if _is_steam_running():
        plan.warnings.append("Steam is running. It can overwrite localconfig.vdf when it exits — restart Steam or apply while Steam is closed for the change to stick.")
    return plan


def _build_desktop_plan(
    game: Game, preset_id: str, opts: dict[str, Any], original_exec: str | None
) -> Plan:
    plan = Plan(mode="desktop", used=list(opts["used"]), skipped=list(opts["skipped"]),
                notes=list(opts["notes"]), warnings=list(opts["warnings"]), options=opts)
    raw_path = game.desktop_path or game.config_path
    path = Path(raw_path) if raw_path else None
    if path is None or not path.is_file():
        plan.reason = "Desktop entry file was not found."
        return plan
    if not str(path.resolve()).startswith(str((paths.home() / ".local" / "share" / "applications").resolve())) and not os.access(path, os.W_OK):
        plan.reason = "This desktop entry is a system file and is not writable; only user entries under ~/.local/share/applications can be edited."
        return plan
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        plan.reason = f"Cannot read desktop entry: {exc}"
        return plan
    parsed = _desktop_parse_exec(text)
    if parsed["exec_index"] < 0:
        plan.reason = "Desktop entry has no Exec= line."
        return plan
    base_exec = parsed["base_exec"]
    plan.supported = True
    plan.target_path = str(path)
    plan.target_label = "Desktop entry Exec line"
    plan.before = parsed["exec"]
    plan.original_record = {"exec": base_exec}

    if preset_id == "original":
        new_exec = original_exec if original_exec is not None else base_exec
        new_text = _desktop_with_exec(text, new_exec, None, "original")
        plan.after = new_exec
    else:
        if opts["has_wrapper"]:
            # Launch through `env` so MANGOHUD_CONFIG applies to the wrapper chain.
            trimmed = base_exec.strip()
            if opts["mangohud"]:
                wrapper = f"env {opts['prefix']} {trimmed}"
            else:
                wrapper = f"{opts['prefix']} {trimmed}"
            wrapper = re.sub(r"\s+", " ", wrapper).strip()
            if "MANGOHUD_CONFIG=" in trimmed and "%command%" in trimmed:
                plan.notes.append("The original Exec already contained a MangoHud/Steam wrapper; it is kept as the inner command.")
            new_exec = wrapper
        else:
            new_exec = parsed["exec"]
            plan.notes.append("No wrapper tools are installed, so the Exec line is left unchanged; only the preset and session tweaks are recorded.")
        new_text = _desktop_with_exec(text, new_exec, base_exec, preset_id)
        plan.after = new_exec
    plan.changed = new_text != text
    plan.file_before = text
    plan.file_after = new_text
    plan.before_sha = sha256_text(text)
    if not plan.changed and preset_id != "original":
        plan.file_after = None
    return plan


def _build_heroic_plan(
    game: Game, preset_id: str, opts: dict[str, Any], original_settings: dict[str, Any] | None
) -> Plan:
    plan = Plan(mode="heroic", used=list(opts["used"]), skipped=list(opts["skipped"]),
                notes=list(opts["notes"]), warnings=list(opts["warnings"]), options=opts)
    if not game.config_path:
        plan.reason = "Heroic game config path is unknown."
        return plan
    path = Path(game.config_path)
    app_name = game.app_id
    if not app_name:
        plan.reason = "Heroic app name is unknown."
        return plan
    file_existed = path.exists()
    try:
        text_before = path.read_text(encoding="utf-8") if file_existed else None
    except OSError as exc:
        plan.reason = f"Cannot read Heroic config: {exc}"
        return plan
    doc, settings = _heroic_parse(path, app_name) if file_existed else ({}, {})
    current = dict(settings)
    plan.supported = True
    plan.target_path = str(path)
    plan.target_label = f"Heroic GamesConfig/{app_name}.json"
    plan.original_record = {"settings": original_settings if original_settings is not None else current}

    if preset_id == "original" and original_settings is None:
        # Nothing recorded to revert to: never rewrite the file in this case.
        plan.before = json.dumps(current, indent=2, sort_keys=True) if current else "{}"
        plan.after = plan.before
        plan.changed = False
        plan.file_after = None
        plan.before_sha = _file_sha(path) if file_existed else None
        return plan
    if preset_id == "original":
        target_settings = dict(original_settings or {})
    else:
        target_settings = dict(current)
        if opts["gamemode"]:
            target_settings["useGameMode"] = True
        if opts["mangohud"]:
            target_settings["showMangohud"] = True
            target_settings["showFps"] = True
        if opts["gamescope"]:
            gs = target_settings.get("gamescope") if isinstance(target_settings.get("gamescope"), dict) else {}
            gs = dict(gs)
            gs.update({
                "enableUpscaling": False,
                "windowType": "fullscreen",
                "enableAdaptiveSync": bool(opts["vrr_requested"]),
                "enableHDR": bool(opts["hdr_requested"]),
                "additionalOptions": " ".join(opts["gamescope_opts"]),
            })
            target_settings["gamescope"] = gs
        if not opts["has_wrapper"]:
            plan.notes.append("No wrapper tools are installed, so Heroic settings are left unchanged; only the preset and session tweaks are recorded.")
            target_settings = current
        if not opts["mangohud"]:
            plan.notes.append("MangoHud is not installed; Heroic's MangoHud/FPS overlay toggles are not enabled.")
        plan.notes.append("Heroic's built-in toggles are used; MANGOHUD_CONFIG logging is applied only to Steam and desktop-launched games.")

    plan.before = json.dumps(current, indent=2, sort_keys=True) if current else "{}"
    plan.after = json.dumps(target_settings, indent=2, sort_keys=True) if target_settings else "{}"
    if preset_id == "original":
        merged = dict(current)
        for key in ("useGameMode", "showMangohud", "showFps", "gamescope"):
            if key in original_settings:
                merged[key] = original_settings[key]
            else:
                merged.pop(key, None)
        target_settings = merged
        plan.after = json.dumps(target_settings, indent=2, sort_keys=True) if target_settings else "{}"
        new_text = _heroic_merge(doc, app_name, target_settings)
    else:
        new_text = _heroic_merge(doc, app_name, target_settings)
    plan.changed = new_text != text_before
    plan.file_before = text_before
    plan.file_after = new_text if plan.changed else None
    plan.before_sha = _file_sha(path) if file_existed else None
    plan.extra = {"app_name": app_name}
    return plan


def _build_lutris_plan(
    game: Game, preset_id: str, opts: dict[str, Any], original_system: dict[str, Any] | None
) -> Plan:
    plan = Plan(mode="lutris", used=list(opts["used"]), skipped=list(opts["skipped"]),
                notes=list(opts["notes"]), warnings=list(opts["warnings"]), options=opts)
    if not game.config_path:
        plan.reason = "No Lutris game config (games/<slug>.yml) was found for this entry."
        return plan
    path = Path(game.config_path)
    if not path.is_file():
        plan.reason = "Lutris game config file is missing."
        return plan
    try:
        text_before = path.read_text(encoding="utf-8")
    except OSError as exc:
        plan.reason = f"Cannot read Lutris config: {exc}"
        return plan
    data, err = _lutris_load(path)
    if err:
        plan.reason = err
        return plan
    system = data.get("system") if isinstance(data.get("system"), dict) else {}
    current = {k: system.get(k) for k in ("gamemode", "mangohud", "gamescope", "gamescope_options")}
    plan.supported = True
    plan.target_path = str(path)
    plan.target_label = f"Lutris game config ({path.name})"
    plan.original_record = {"system": original_system if original_system is not None else current}
    base_system = dict(system)
    plan.before_sha = sha256_text(text_before)

    if preset_id == "original" and original_system is None:
        plan.changed = False
        plan.file_after = None
        plan.file_before = text_before
        plan.before = _yaml_snippet(current)
        plan.after = plan.before
        return plan

    target_system = dict(base_system)
    if preset_id == "original":
        for key in ("gamemode", "mangohud", "gamescope", "gamescope_options"):
            if key in original_system:
                target_system[key] = original_system[key]
            else:
                target_system.pop(key, None)
    else:
        if not opts["has_wrapper"]:
            plan.notes.append("No wrapper tools are installed, so Lutris settings are left unchanged; only the preset and session tweaks are recorded.")
        else:
            if opts["gamemode"]:
                target_system["gamemode"] = True
            if opts["mangohud"]:
                target_system["mangohud"] = True
            if opts["gamescope"]:
                target_system["gamescope"] = True
                target_system["gamescope_options"] = opts["gamescope_opts_text"]
            plan.notes.append("Lutris YAML is rewritten with PyYAML after a timestamped backup; comments in the file are not preserved.")
    target_settings = {k: target_system.get(k) for k in ("gamemode", "mangohud", "gamescope", "gamescope_options")}
    plan.before = _yaml_snippet(current)
    plan.after = _yaml_snippet(target_settings)
    plan.file_before = text_before
    if target_system == base_system:
        plan.changed = False
        plan.file_after = None
        return plan
    try:
        new_data = copy.deepcopy(data)
        new_data["system"] = target_system
        new_text = _lutris_dump(new_data)
        import yaml  # type: ignore

        check = yaml.safe_load(new_text)
        if not isinstance(check, dict) or not isinstance(check.get("system"), dict):
            raise ValueError("round-trip verification failed")
    except Exception as exc:
        plan.supported = False
        plan.reason = f"Could not update Lutris config: {exc}"
        return plan
    plan.changed = new_text != text_before
    plan.file_after = new_text if plan.changed else None
    return plan


def _yaml_snippet(d: dict[str, Any]) -> str:
    lines = []
    for k in ("gamemode", "mangohud", "gamescope", "gamescope_options"):
        v = d.get(k)
        if isinstance(v, bool):
            v = "true" if v else "false"
        if v is None:
            v = "null"
        lines.append(f"  {k}: {v}")
    return "system:\n" + "\n".join(lines)


# ---------------------------------------------------------------------------
# Optimizer (token store + apply)
# ---------------------------------------------------------------------------

class Optimizer:
    def __init__(self) -> None:
        self._tokens: dict[str, dict[str, Any]] = {}

    # -- helpers --------------------------------------------------------
    @staticmethod
    def _originals_for(settings: dict[str, Any], game_id: str) -> dict[str, Any]:
        originals = settings.get("game_originals") if isinstance(settings, dict) else None
        if isinstance(originals, dict) and isinstance(originals.get(game_id), dict):
            return originals[game_id]
        return {}

    def preview(
        self,
        game: Game,
        preset_id: str,
        *,
        settings: dict[str, Any],
        tools_status: dict[str, dict[str, Any]],
        display: dict[str, Any],
        extra_opts: str = "",
        tweaks_preview: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if preset_id != "original" and preset_id not in PRESET_DEFS:
            preset_id = "balanced"
        opts = (
            compute_plan_options(preset_id, tools_status, display, extra_opts)
            if preset_id != "original"
            else {
                "preset_id": "original", "preset_name": "Original", "used": [], "skipped": [],
                "notes": [], "warnings": [], "gamemode": False, "mangohud": False, "gamescope": False,
                "gamescope_opts": [], "gamescope_opts_text": "", "vrr_requested": False,
                "hdr_requested": False, "prefix": "", "steam_command": "", "has_wrapper": False,
                "mangohud_env": "", "tweaks": [],
            }
        )
        original = self._originals_for(settings, game.id)
        orig_payload = original.get("original") if isinstance(original.get("original"), dict) else None

        if game.launcher == "steam":
            plan = _build_steam_plan(game, preset_id, opts, None if orig_payload is None else str(orig_payload.get("launch_options", "")))
        elif game.launcher == "heroic":
            plan = _build_heroic_plan(game, preset_id, opts, None if orig_payload is None else orig_payload.get("settings"))
        elif game.launcher == "lutris":
            plan = _build_lutris_plan(game, preset_id, opts, None if orig_payload is None else orig_payload.get("system"))
        elif game.launcher == "desktop":
            plan = _build_desktop_plan(game, preset_id, opts, None if orig_payload is None else str(orig_payload.get("exec", "")))
        else:
            plan = Plan(mode="none", options=opts, used=list(opts["used"]), skipped=list(opts["skipped"]),
                        notes=list(opts["notes"]), warnings=list(opts["warnings"]))
            plan.reason = (
                f"{game.launcher_label} games are managed inside {game.launcher_label}; "
                "automatic launch-option editing is not supported for this launcher. "
                "You can still use the System page tweaks while playing."
            )

        if preset_id == "original":
            plan.notes.append("Reverts the launcher launch options/settings to the state captured before the first optimization.")
            if not orig_payload:
                plan.notes.append("No original state was recorded yet; nothing will change.")

        tweaks_prev = tweaks_preview or []
        token = uuid.uuid4().hex
        created = time.time()
        self._tokens[token] = {
            "created": created,
            "game_id": game.id,
            "game_name": game.name,
            "launcher": game.launcher,
            "preset_id": preset_id,
            "plan": plan,
            "tweaks_preview": tweaks_prev,
            "target_sha": plan.before_sha,
            "target_existed": plan.file_before is not None,
        }
        self._gc()
        install_hint = tools.combined_install_hint() if plan.skipped else ""
        return {
            "ok": True,
            "token": token,
            "game_id": game.id,
            "game_name": game.name,
            "launcher": game.launcher,
            "launcher_label": game.launcher_label,
            "preset_id": preset_id,
            "preset_name": preset_name(preset_id),
            "supported": plan.supported,
            "reason": plan.reason,
            "mode": plan.mode,
            "target_path": plan.target_path,
            "target_label": plan.target_label,
            "before": plan.before or "(empty)",
            "after": plan.after or "(empty)",
            "changed": bool(plan.changed),
            "notes": plan.notes,
            "warnings": plan.warnings,
            "skipped": plan.skipped,
            "used": plan.used,
            "install_hint": install_hint,
            "tweaks": tweaks_prev,
            "reverted": preset_id == "original",
        }

    def _gc(self) -> None:
        cutoff = time.time() - _PREVIEW_TTL
        for key in [k for k, v in self._tokens.items() if v["created"] < cutoff]:
            self._tokens.pop(key, None)

    def get_token(self, token: str) -> dict[str, Any] | None:
        return self._tokens.get(token)

    def redeem(self, token: str) -> dict[str, Any]:
        """Apply a previously previewed plan. Returns a result dict.

        The token is single-use and invalidated on success or on a changed file.
        Caller is responsible for persisting settings updates from the result.
        """
        self._gc()
        pending = self._tokens.get(token)
        if pending is None:
            return {"ok": False, "message": "This preview has expired. Review the change again."}
        plan: Plan = pending["plan"]
        preset_id: str = pending["preset_id"]
        game_id: str = pending["game_id"]

        # Only apply file changes when the plan is supported AND something changes.
        backup_path = ""
        wrote = False
        if plan.supported and plan.target_path and plan.file_after is not None:
            target = Path(plan.target_path)
            existed = pending["target_existed"]
            current_sha = _file_sha(target) if target.exists() else None
            if existed:
                if not target.exists():
                    self._tokens.pop(token, None)
                    return {"ok": False, "message": "The config file disappeared after the preview was made. Review the change again."}
                if current_sha != pending["target_sha"]:
                    self._tokens.pop(token, None)
                    return {"ok": False, "message": "The config file changed after the preview was made. Nothing was written — review the updated preview."}
            else:
                if target.exists() and current_sha != pending["target_sha"]:
                    self._tokens.pop(token, None)
                    return {"ok": False, "message": "The config file was created after the preview was made. Nothing was written — review the updated preview."}
            label = {
                "steam": "steam-localconfig",
                "desktop": "desktop-entry",
                "heroic": "heroic-game-config",
                "lutris": "lutris-game-config",
            }.get(plan.mode, "config")
            try:
                backup_path = backup_file(target, label) if target.exists() else ""
                write_text_atomic(target, plan.file_after)
                wrote = True
            except OSError as exc:
                return {"ok": False, "message": f"Could not write {target}: {exc}"}
        self._tokens.pop(token, None)

        original_record: dict[str, Any] | None = None
        if preset_id != "original" and plan.supported and plan.original_record:
            original_record = plan.original_record

        message = self._success_message(pending, plan, wrote, backup_path)
        return {
            "ok": True,
            "game_id": game_id,
            "launcher": pending["launcher"],
            "preset_id": preset_id,
            "preset_name": preset_name(preset_id),
            "wrote": wrote,
            "backup": backup_path,
            "target_path": plan.target_path,
            "original_record": original_record,
            "has_original": preset_id != "original" and bool(plan.original_record),
            "changed": bool(plan.changed),
            "message": message,
            "tweaks": pending["tweaks_preview"],
        }

    @staticmethod
    def _success_message(pending: dict[str, Any], plan: Plan, wrote: bool, backup: str) -> str:
        name = pending["game_name"]
        if pending["preset_id"] == "original":
            if wrote:
                return f"Restored original launch settings for {name}. Backup: {backup}"
            return f"Nothing to revert for {name}."
        if not plan.supported:
            return plan.reason or f"No launcher changes supported for {name}."
        if wrote:
            return f"Applied {preset_name(pending['preset_id'])} to {name}. Backup saved."
        return f"Recorded {preset_name(pending['preset_id'])} for {name}; launch files needed no changes."


# ---------------------------------------------------------------------------
# Settings update helpers (pure functions, easy to unit-test)
# ---------------------------------------------------------------------------

def record_apply(settings: dict[str, Any], result: dict[str, Any]) -> None:
    """Update settings in place after a successful redeem()."""
    presets = settings.setdefault("game_presets", {})
    originals = settings.setdefault("game_originals", {})
    if not isinstance(presets, dict):
        presets = {}
        settings["game_presets"] = presets
    if not isinstance(originals, dict):
        originals = {}
        settings["game_originals"] = originals
    game_id = result["game_id"]
    preset_id = result["preset_id"]
    if preset_id == "original":
        presets.pop(game_id, None)
        originals.pop(game_id, None)
        return
    presets[game_id] = preset_id
    if result.get("original_record") and game_id not in originals:
        originals[game_id] = {
            "launcher": result.get("launcher", ""),
            "original": result["original_record"],
            "captured_at": int(time.time()),
        }
