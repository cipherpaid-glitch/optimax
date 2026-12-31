"""Real game detection for Steam, Lutris, Heroic, Bottles and desktop entries.

No placeholder data: if a launcher or library is missing, that provider simply
returns nothing and the UI hides it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterable

from . import paths
from .models import Game, file_uri
from .util import (
    desktop_exec_tokens,
    load_json,
    parse_desktop_file,
    resolve_icon,
    vdf_get,
    vdf_get_str,
    vdf_parse,
    which,
)


# ---------------------------------------------------------------------------
# Steam
# ---------------------------------------------------------------------------

_NON_GAME_APPIDS = {
    "228980",   # Steamworks Common Redistributables
    "1070560",  # Steam Linux Runtime 1.0 (scout)
    "1391110",  # Steam Linux Runtime 2.0 (soldier)
    "1628350",  # Steam Linux Runtime 3.0 (sniper)
    "2180100",  # Proton Hotfix
    "2805730",  # Proton 9.0
    "3658110",  # Steam Linux Runtime 4.0
    "4183110",  # Steam Linux Runtime 4.0
    "1493710",  # Proton Experimental
    "4099820",  # Ubisoft Connect Services
    "1826330",  # Proton EasyAntiCheat Runtime
    "1161040",  # Proton BattlEye Runtime
}
_NON_GAME_RE = re.compile(
    r"^(steam linux runtime|steamworks common redistributables|steamvr|"
    r"proton(\s|$|-)|steamos tools|ubuntu runtime|ubisoft connect services)",
    re.IGNORECASE,
)

_LIBRARY_COVER_PREFERENCE = (
    "library_600x900.jpg",
    "library_600x900.png",
    "library_600x900_2x.jpg",
    "library_600x900_2x.png",
    "library_capsule.jpg",
    "library_capsule.png",
    "capsule_616x353.jpg",
    "capsule_616x353.png",
    "header.jpg",
    "header.png",
    "library_header.jpg",
    "library_hero.jpg",
    "library_hero.png",
    "logo.png",
)


def _steam_roots() -> list[Path]:
    return paths.steam_roots()


def _steam_library_paths(roots: list[Path]) -> list[Path]:
    libs: list[Path] = []
    seen: set[str] = set()

    def add(p: str | Path) -> None:
        try:
            pp = Path(p).expanduser()
            if not pp.exists():
                return
            real = str(pp.resolve())
            if real not in seen:
                seen.add(real)
                libs.append(pp)
        except OSError:
            pass

    for root in roots:
        add(root)
        for vdf_path in (root / "steamapps" / "libraryfolders.vdf", root / "config" / "libraryfolders.vdf"):
            if not vdf_path.is_file():
                continue
            try:
                tree = vdf_parse(vdf_path.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            top = None
            for key, child in tree.entries:
                if key.lower() in ("libraryfolders", "libraryfolders"):
                    top = child
                    break
            if top is None and tree.entries:
                top = tree.entries[0][1]
            if top is None or top.kind != "object":
                continue
            for _, entry in top.entries:
                if entry.kind == "object":
                    path_node = vdf_get(entry, "path")
                    if path_node is not None and path_node.kind == "string" and path_node.value:
                        add(path_node.value)
                elif entry.kind == "string" and entry.value:
                    add(entry.value)
    return libs


def _steam_localconfigs(roots: list[Path]) -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        userdata = root / "userdata"
        if not userdata.is_dir():
            continue
        for candidate in sorted(userdata.glob("*/config/localconfig.vdf")):
            try:
                real = str(candidate.resolve())
            except OSError:
                continue
            if real not in seen and candidate.is_file():
                seen.add(real)
                out.append(candidate)
    return out


def _read_steam_launch_options(roots: list[Path]) -> tuple[dict[str, str], Path | None]:
    """Return appid -> launch options and the preferred localconfig path."""
    options: dict[str, str] = {}
    preferred: Path | None = None
    for cfg in _steam_localconfigs(roots):
        try:
            tree = vdf_parse(cfg.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        apps = vdf_get(tree, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        if apps is None or apps.kind != "object":
            continue
        if preferred is None:
            preferred = cfg
        for raw_appid, entry in apps.entries:
            appid = raw_appid
            if entry.kind != "object":
                continue
            opt = vdf_get_str(entry, "LaunchOptions", default="")
            if opt or appid not in options:
                options[appid] = opt
    return options, preferred


def _steam_cover(appid: str, roots: list[Path], library: Path) -> str:
    # 1) User's custom grid artwork (portrait "p" art takes priority).
    for root in roots:
        userdata = root / "userdata"
        if not userdata.is_dir():
            continue
        for grid in sorted(userdata.glob("*/config/grid")):
            for name in (f"{appid}p.jpg", f"{appid}p.png", f"{appid}.jpg", f"{appid}.png"):
                candidate = grid / name
                if candidate.is_file():
                    return file_uri(candidate)

    # 2) Steam's own cached library artwork. Modern Steam stores some art in
    #    hashed subfolders below the appid folder, so search recursively.
    cache_dirs: list[Path] = []
    seen: set[str] = set()
    for root in [*roots, library]:
        for candidate in (
            root / "appcache" / "librarycache" / appid,
            root / "steamapps" / "appcache" / "librarycache" / appid,
        ):
            try:
                real = str(candidate.resolve())
            except OSError:
                real = str(candidate)
            if candidate.is_dir() and real not in seen:
                seen.add(real)
                cache_dirs.append(candidate)
    for cache in cache_dirs:
        for name in _LIBRARY_COVER_PREFERENCE:
            direct = cache / name
            if direct.is_file():
                return file_uri(direct)
        try:
            files = [p for p in cache.rglob("*") if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
        except OSError:
            files = []
        files.sort(key=lambda p: (-p.stat().st_size if p.exists() else 0, p.name))
        for name in _LIBRARY_COVER_PREFERENCE:
            for p in files:
                if p.name == name and "blur" not in p.name.lower():
                    return file_uri(p)
        for p in files:
            if "blur" not in p.name.lower() and "logo" not in p.name.lower():
                return file_uri(p)
    return ""


def detect_steam(errors: list[str]) -> list[Game]:
    roots = _steam_roots()
    if not roots:
        return []
    libraries = _steam_library_paths(roots)
    launch_options, preferred_cfg = _read_steam_launch_options(roots)
    steam_bin = which("steam")
    games: list[Game] = []
    seen_appids: set[str] = set()

    for lib in libraries:
        steamapps = lib / "steamapps"
        if not steamapps.is_dir():
            continue
        for manifest in sorted(steamapps.glob("appmanifest_*.acf")):
            try:
                tree = vdf_parse(manifest.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:
                errors.append(f"Steam manifest {manifest.name}: {exc}")
                continue
            state = vdf_get(tree, "AppState")
            if state is None or state.kind != "object":
                continue
            appid = vdf_get_str(state, "appid", default="") or manifest.stem.replace("appmanifest_", "")
            name = vdf_get_str(state, "name", default="").strip()
            installdir = vdf_get_str(state, "installdir", default="")
            if not appid or not name:
                continue
            try:
                flags = int(vdf_get_str(state, "StateFlags", default="0") or 0)
            except ValueError:
                flags = 0
            try:
                size = int(vdf_get_str(state, "SizeOnDisk", default="0") or 0)
            except ValueError:
                size = 0
            try:
                last_played = int(vdf_get_str(state, "LastPlayed", default="0") or 0)
            except ValueError:
                last_played = 0

            # Bit 4 (StateFlags & 4) means fully installed. Exclude runtimes/tools.
            if not (flags & 4):
                continue
            if appid in _NON_GAME_APPIDS or _NON_GAME_RE.match(name) or _NON_GAME_RE.match(installdir):
                continue
            if appid in seen_appids:
                continue
            seen_appids.add(appid)
            install_path = steamapps / "common" / installdir if installdir else steamapps / "common"
            cover = _steam_cover(appid, roots, lib)
            uri = f"steam://rungameid/{appid}"
            launch_cmd = [steam_bin, uri] if steam_bin else ["xdg-open", uri]
            games.append(
                Game(
                    id=f"steam:{appid}",
                    launcher="steam",
                    launcher_label="Steam",
                    name=name,
                    app_id=appid,
                    install_path=str(install_path),
                    install_size=size,
                    last_played=last_played,
                    cover=cover,
                    launch_options=launch_options.get(appid, ""),
                    config_path=str(preferred_cfg) if preferred_cfg else "",
                    runner="steam",
                    launchable=bool(steam_bin),
                    launch_cmd=launch_cmd,
                    source_detail=str(lib),
                )
            )
    return games


# ---------------------------------------------------------------------------
# Lutris
# ---------------------------------------------------------------------------

def _lutris_cover(slug: str, roots: list[Path]) -> str:
    if not slug:
        return ""
    for root in roots:
        for sub, names in (
            ("coverart", (f"{slug}.jpg", f"{slug}.png", f"{slug}.webp")),
            ("banners", (f"{slug}.jpg", f"{slug}.png")),
        ):
            for name in names:
                p = root / "coverart" / name if sub == "coverart" else root / "banners" / name
                if p.is_file():
                    return file_uri(p)
    return ""


def _find_lutris_config(configpath: str, slug: str, roots: list[Path]) -> str:
    if configpath:
        p = Path(configpath).expanduser()
        if not p.is_absolute():
            for root in roots:
                cand = root / configpath
                if cand.is_file():
                    return str(cand)
        elif p.is_file():
            return str(p)
    if slug:
        for root in roots:
            games_dir = root / "games"
            if not games_dir.is_dir():
                continue
            matches = sorted(games_dir.glob(f"{slug}-*.yml")) + sorted(games_dir.glob(f"{slug}.yml"))
            if matches:
                return str(matches[0])
    return ""


def detect_lutris(errors: list[str]) -> list[Game]:
    data_roots = [p for p in paths.lutris_data_roots() if p.exists()]
    if not data_roots:
        return []
    config_roots = paths.lutris_config_roots()
    lutris_bin = which("lutris")
    games: list[Game] = []
    seen: set[str] = set()
    for data_root in data_roots:
        db_path = data_root / "pga.db"
        if not db_path.is_file():
            continue
        try:
            conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
            conn.row_factory = sqlite3.Row
        except sqlite3.Error as exc:
            errors.append(f"Lutris database {db_path}: {exc}")
            continue
        try:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(games)")}
            if not cols:
                continue
            wanted = [
                "id", "name", "slug", "runner", "folder", "directory", "configpath",
                "lastplayed", "playtime", "platform", "year", "installed", "hidden",
            ]
            select = [c for c in wanted if c in cols]
            if "id" not in select or "name" not in select:
                continue
            query = "SELECT " + ", ".join(select) + " FROM games"
            for row in conn.execute(query):
                d = {k: row[k] for k in row.keys()}
                if d.get("hidden") in (1, True):
                    continue
                if "installed" in d and d["installed"] in (0, False):
                    continue
                runner = str(d.get("runner") or "").strip()
                if not runner:
                    continue
                name = str(d.get("name") or "").strip()
                if not name:
                    continue
                ident = str(d.get("id"))
                if ident in seen:
                    continue
                seen.add(ident)
                slug = str(d.get("slug") or "").strip()
                folder = str(d.get("folder") or d.get("directory") or "").strip()
                folder_path = Path(folder).expanduser() if folder else None
                installed = True
                if folder and not folder_path.exists():
                    installed = False
                cfg = _find_lutris_config(str(d.get("configpath") or ""), slug, config_roots)
                try:
                    last_played = int(d.get("lastplayed") or 0)
                except (TypeError, ValueError):
                    last_played = 0
                target = slug or ident
                uri = f"lutris:rungame/{target}"
                launch_cmd = [lutris_bin, uri] if lutris_bin else ["xdg-open", uri]
                games.append(
                    Game(
                        id=f"lutris:{ident}",
                        launcher="lutris",
                        launcher_label="Lutris",
                        name=name,
                        app_id=ident,
                        install_path=str(folder_path) if folder_path else "",
                        install_size=0,
                        last_played=last_played,
                        cover=_lutris_cover(slug, data_roots),
                        config_path=cfg,
                        runner=runner,
                        slug=slug,
                        launchable=bool(lutris_bin) and installed,
                        launch_cmd=launch_cmd,
                        installed=installed,
                        source_detail=f"Lutris · {runner}",
                    )
                )
        except sqlite3.Error as exc:
            errors.append(f"Lutris database {db_path}: {exc}")
        finally:
            try:
                conn.close()
            except Exception:
                pass
    return games


# ---------------------------------------------------------------------------
# Heroic (Epic via legendary, GOG, Amazon/Nile, sideloaded)
# ---------------------------------------------------------------------------

def _heroic_entries(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        if isinstance(raw.get("library"), list):
            return [x for x in raw["library"] if isinstance(x, dict)]
        out = []
        for k, v in raw.items():
            if k.startswith("__"):
                continue
            if isinstance(v, dict):
                item = dict(v)
                item.setdefault("app_name", k)
                out.append(item)
        return out
    return []


def _heroic_cover(config_root: Path, entry: dict[str, Any]) -> tuple[str, str]:
    for key in ("art_cover", "art_square", "art_background"):
        url = str(entry.get(key) or "").strip()
        if not url:
            continue
        local = config_root / "images-cache" / hashlib.sha256(url.encode("utf-8")).hexdigest()
        if local.is_file():
            return file_uri(local), ""
        if url.startswith(("http://", "https://")):
            return "", url
    return "", ""


def detect_heroic(errors: list[str]) -> list[Game]:
    roots = [p for p in paths.heroic_config_roots() if p.is_dir()]
    if not roots:
        return []
    config_root = roots[0]
    heroic_bin = which("heroic") or which("heroic-games-launcher") or which("heroic-games-launcher-bin")
    games: list[Game] = []
    seen: set[str] = set()

    for runner, lib_file, install_file in (
        ("legendary", "legendary_library.json", "legendary_install_info.json"),
        ("gog", "gog_library.json", "gog_install_info.json"),
        ("nile", "nile_library.json", "nile_install_info.json"),
    ):
        lib_path = config_root / "store_cache" / lib_file
        raw_lib = load_json(lib_path, None)
        if raw_lib is None:
            continue
        entries = _heroic_entries(raw_lib)
        installs = load_json(config_root / "store_cache" / install_file, {}) or {}
        if not isinstance(installs, dict):
            installs = {}
        for entry in entries:
            app_name = str(entry.get("app_name") or "").strip()
            title = str(entry.get("title") or "").strip()
            if not app_name or not title:
                continue
            ident = f"heroic:{runner}:{app_name}"
            if ident in seen:
                continue
            seen.add(ident)
            info = installs.get(app_name) if isinstance(installs.get(app_name), dict) else {}
            install = info.get("install") if isinstance(info.get("install"), dict) else {}
            manifest = info.get("manifest") if isinstance(info.get("manifest"), dict) else {}
            entry_install = entry.get("install") if isinstance(entry.get("install"), dict) else {}
            installed = bool(entry.get("is_installed")) or bool(install.get("install_path"))
            install_path = str(install.get("install_path") or entry_install.get("install_path") or "")
            if install_path and not Path(install_path).expanduser().is_dir():
                # Install info can be stale; trust an existing directory only.
                installed = False
            try:
                size = int(
                    install.get("install_size")
                    or entry_install.get("install_size")
                    or manifest.get("disk_size")
                    or 0
                )
            except (TypeError, ValueError):
                size = 0
            cover, remote = _heroic_cover(config_root, entry)
            uri = f"heroic://launch/{runner}/{app_name}"
            launch_cmd = [heroic_bin, uri] if heroic_bin else ["xdg-open", uri]
            developer = str(entry.get("developer") or "").strip()
            games.append(
                Game(
                    id=ident,
                    launcher="heroic",
                    launcher_label="Heroic",
                    name=title,
                    app_id=app_name,
                    install_path=install_path,
                    install_size=size,
                    cover=cover,
                    cover_remote=remote,
                    config_path=str(config_root / "GamesConfig" / f"{app_name}.json"),
                    runner=runner,
                    description=developer,
                    installed=installed,
                    launchable=installed,  # launching without Heroic is attempted via URL handler
                    launch_cmd=launch_cmd,
                    source_detail=f"Heroic · {runner}",
                )
            )
    return games


# ---------------------------------------------------------------------------
# Bottles
# ---------------------------------------------------------------------------

def detect_bottles(errors: list[str]) -> list[Game]:
    roots = [p for p in paths.bottles_roots() if p.is_dir()]
    if not roots:
        return []
    try:
        import yaml  # type: ignore
    except Exception as exc:  # pragma: no cover - PyYAML is available on CachyOS
        errors.append(f"Bottles: PyYAML unavailable ({exc})")
        return []
    cli = which("bottles-cli")
    games: list[Game] = []
    seen: set[str] = set()
    for root in roots:
        bottles_dir = root / "bottles"
        if not bottles_dir.is_dir():
            continue
        for bottle_file in sorted(bottles_dir.glob("*/bottle.yml")):
            try:
                data = yaml.safe_load(bottle_file.read_text(encoding="utf-8", errors="replace")) or {}
            except Exception as exc:
                errors.append(f"Bottles {bottle_file}: {exc}")
                continue
            if not isinstance(data, dict):
                continue
            bottle_name = str(data.get("Name") or bottle_file.parent.name)
            ext = data.get("External_Programs") or {}
            if not isinstance(ext, dict):
                continue
            for pid, prog in ext.items():
                if not isinstance(prog, dict):
                    continue
                name = str(prog.get("name") or "").strip()
                exe = str(prog.get("path") or prog.get("executable") or "").strip()
                if not name or not exe:
                    continue
                ident = f"bottles:{bottle_name}:{pid}"
                if ident in seen:
                    continue
                seen.add(ident)
                cmd = [cli, "run", "-b", bottle_name, "-e", exe] if cli else []
                games.append(
                    Game(
                        id=ident,
                        launcher="bottles",
                        launcher_label="Bottles",
                        name=name,
                        app_id=str(pid),
                        install_path=str(Path(exe).parent),
                        launchable=bool(cli),
                        launch_cmd=cmd,
                        config_path=str(bottle_file),
                        runner="bottles",
                        source_detail=f"Bottles · {bottle_name}",
                        installed=True,
                    )
                )
    return games


# ---------------------------------------------------------------------------
# Plain .desktop games in ~/.local/share/applications
# ---------------------------------------------------------------------------

_LAUNCHER_SHORTCUT_RE = re.compile(
    r"(steam(?:\s+steam)?://rungameid/|lutris:rungame|heroic://launch|bottles-cli|"
    r"net\.lutris\.Lutris|com\.heroicgameslauncher\.hgl|com\.usebottles\.bottles)",
    re.IGNORECASE,
)


def detect_desktop_games(errors: list[str]) -> list[Game]:
    app_dir = Path.home() / ".local" / "share" / "applications"
    if not app_dir.is_dir():
        return []
    games: list[Game] = []
    seen: set[str] = set()
    konsole = which("konsole")
    for path in sorted(app_dir.rglob("*.desktop")):
        if path.name == "optimax.desktop":
            continue
        info = parse_desktop_file(path)
        if not info:
            continue
        if info.get("Hidden", "").lower() == "true" or info.get("NoDisplay", "").lower() == "true":
            continue
        if info.get("Type", "Application") != "Application":
            continue
        categories = [c.strip().lower() for c in info.get("Categories", "").split(";") if c.strip()]
        if "game" not in categories:
            continue
        name = info.get("Name", "").strip()
        exec_line = info.get("Exec", "").strip()
        if not name or not exec_line:
            continue
        if _LAUNCHER_SHORTCUT_RE.search(exec_line):
            # Steam/Lutris/Heroic/Bottles shortcuts are already shown from their
            # real library source; hiding them here prevents duplicate cards.
            continue
        tokens = desktop_exec_tokens(exec_line)
        if not tokens:
            continue
        if info.get("Terminal", "").lower() == "true" and konsole:
            tokens = [konsole, "--hold", "-e", *tokens]
        first = tokens[0]
        if os.path.isabs(first):
            launchable = os.path.exists(first) and os.access(first, os.X_OK)
        else:
            launchable = which(first) is not None
        fid = f"desktop:{path.name}"
        if fid in seen:
            continue
        seen.add(fid)
        icon = info.get("Icon", "").strip()
        icon_path = resolve_icon(icon)
        games.append(
            Game(
                id=fid,
                launcher="desktop",
                launcher_label="Desktop",
                name=name,
                app_id=path.name,
                install_size=0,
                last_played=0,
                cover="",
                icon_path=icon_path,
                config_path=str(path),
                runner="desktop",
                description=info.get("Comment", "").strip(),
                installed=True,
                launchable=launchable,
                launch_cmd=tokens,
                source_detail="~/.local/share/applications",
                desktop_exec=exec_line,
                desktop_path=str(path),
            )
        )
    return games


# ---------------------------------------------------------------------------
# Aggregate detection
# ---------------------------------------------------------------------------

def detect_all() -> dict[str, Any]:
    errors: list[str] = []
    games: list[Game] = []
    for fn in (detect_steam, detect_lutris, detect_heroic, detect_bottles, detect_desktop_games):
        try:
            found = fn(errors)
            games.extend(found)
        except Exception as exc:  # A broken launcher folder must never crash the app.
            errors.append(f"{fn.__name__}: {exc}")

    # Defensive de-duplication by stable id.
    unique: list[Game] = []
    seen: set[str] = set()
    for game in games:
        if game.id in seen:
            continue
        seen.add(game.id)
        unique.append(game)
    unique.sort(key=lambda g: (not g.installed, -(g.last_played or 0), g.name.lower()))

    counts: dict[str, int] = {}
    for g in unique:
        counts[g.launcher] = counts.get(g.launcher, 0) + 1

    launchers = {
        "steam": {
            "name": "Steam",
            "detected": bool(paths.steam_roots()) or counts.get("steam", 0) > 0,
            "binary": bool(which("steam")),
            "count": counts.get("steam", 0),
        },
        "lutris": {
            "name": "Lutris",
            "detected": any((p / "pga.db").is_file() for p in paths.lutris_data_roots()) or counts.get("lutris", 0) > 0,
            "binary": bool(which("lutris")),
            "count": counts.get("lutris", 0),
        },
        "heroic": {
            "name": "Heroic",
            "detected": any(p.is_dir() for p in paths.heroic_config_roots()) or counts.get("heroic", 0) > 0,
            "binary": bool(which("heroic") or which("heroic-games-launcher") or which("heroic-games-launcher-bin")),
            "count": counts.get("heroic", 0),
        },
        "bottles": {
            "name": "Bottles",
            "detected": any(p.is_dir() for p in paths.bottles_roots()) or counts.get("bottles", 0) > 0,
            "binary": bool(which("bottles-cli") or which("bottles")),
            "count": counts.get("bottles", 0),
        },
        "desktop": {
            "name": "Desktop entries",
            "detected": counts.get("desktop", 0) > 0,
            "binary": True,
            "count": counts.get("desktop", 0),
        },
    }
    return {"games": unique, "errors": errors, "launchers": launchers}


# ---------------------------------------------------------------------------
# Running games / processes
# ---------------------------------------------------------------------------

_HELPER_COMMS = {
    "steam", "steamwebhelper", "steam-runtime", "pressure-vessel", "reaper",
    "python", "python3", "bash", "sh", "zsh", "fish", "gamemoderun", "gamemode",
    "mangohud", "gamescope", "xdg-open", "gio", "gtk-launch", "env", "konsole",
    "systemd-inhibit", "sleep", "wineboot", "wineserver", "services.exe",
    "plugplay.exe", "winedevice.exe", "rpcss.exe", "explorer.exe",
}


def _read_proc(pid: str) -> dict[str, Any] | None:
    base = Path("/proc") / pid
    try:
        cmdline_raw = (base / "cmdline").read_bytes()
    except OSError:
        return None
    cmdline = [p.decode("utf-8", errors="replace") for p in cmdline_raw.split(b"\0") if p]
    try:
        comm = (base / "comm").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        comm = ""
    try:
        exe = os.readlink(base / "exe")
    except OSError:
        exe = ""
    try:
        cwd = os.readlink(base / "cwd")
    except OSError:
        cwd = ""
    env: dict[str, str] = {}
    try:
        env_raw = (base / "environ").read_bytes()
        for item in env_raw.split(b"\0"):
            if b"=" in item:
                k, v = item.split(b"=", 1)
                env[k.decode("utf-8", errors="replace")] = v.decode("utf-8", errors="replace")
    except OSError:
        pass
    return {"pid": int(pid), "comm": comm, "cmdline": cmdline, "exe": exe, "cwd": cwd, "env": env}


def _inside(path_str: str, root: str) -> bool:
    if not path_str or not root:
        return False
    try:
        p = os.path.realpath(path_str)
        r = os.path.realpath(root)
        return p == r or p.startswith(r.rstrip("/") + "/")
    except OSError:
        return False


def _desktop_match(proc: dict[str, Any], game: Game) -> bool:
    cmd = game.launch_cmd or []
    if game.launcher == "desktop":
        cmd = desktop_exec_tokens(game.desktop_exec) if game.desktop_exec else cmd
    candidates: list[str] = []
    for token in cmd:
        if not token or token.startswith("%"):
            continue
        if token.startswith("-") or "=" in token and not os.path.exists(token):
            continue
        candidates.append(token)
    tokens = set(proc["cmdline"]) | {proc["exe"], proc["cwd"]}
    for cand in candidates:
        token_path = cand if os.path.isabs(cand) else None
        if token_path:
            if token_path == proc["exe"] or any(_same_path(t, token_path) for t in proc["cmdline"] if os.path.isabs(t)) or proc["cwd"] == token_path:
                return True
        elif os.path.basename(cand) and os.path.basename(cand) == os.path.basename(proc["exe"] or proc["cmdline"][0] if proc["cmdline"] else ""):
            return True
    return False


def _same_path(a: str, b: str) -> bool:
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except OSError:
        return a == b


def detect_running(games: Iterable[Game]) -> list[dict[str, Any]]:
    """Map live processes to detected games.

    Uses Steam's SteamAppId environment, Steam compatdata paths, install folders
    and exact desktop launch commands. Never guesses by window title.
    """
    game_list = [g for g in games if g.installed]
    steam_by_appid = {g.app_id: g for g in game_list if g.launcher == "steam"}
    hits: dict[str, set[int]] = {}
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return []
    own_pid = os.getpid()
    for pid in pids:
        if int(pid) == own_pid:
            continue
        proc = _read_proc(pid)
        if not proc:
            continue
        comm = proc["comm"].lower()
        cmd_text = "\0".join(proc["cmdline"])
        env = proc["env"]
        matched: Game | None = None
        if not comm.startswith("steam") and comm not in ("steamwebhelper",):
            for key in ("SteamAppId", "SteamGameId"):
                appid = env.get(key, "")
                if appid in steam_by_appid:
                    matched = steam_by_appid[appid]
                    break
            if matched is None:
                # Proton compatdata path carries the appid even when a game
                # sanitised its environment.
                for text in (cmd_text, env.get("STEAM_COMPAT_DATA_PATH", ""), env.get("WINEPREFIX", "")):
                    m = re.search(r"/compatdata/(\d+)(?:/|$)", text)
                    if m and m.group(1) in steam_by_appid:
                        matched = steam_by_appid[m.group(1)]
                        break
        if matched is None and comm not in _HELPER_COMMS and not comm.startswith(("steam", "pressure-vessel")):
            for game in game_list:
                try:
                    if game.launcher == "steam":
                        if game.install_path and (
                            _inside(proc["exe"], game.install_path)
                            or _inside(proc["cwd"], game.install_path)
                            or game.install_path in cmd_text
                        ):
                            matched = game
                            break
                    elif game.launcher == "lutris":
                        if game.install_path and (
                            _inside(proc["exe"], game.install_path)
                            or _inside(proc["cwd"], game.install_path)
                            or (game.app_id and env.get("LUTRIS_GAME_ID") == game.app_id)
                        ):
                            matched = game
                            break
                        if game.slug and f"lutris:rungame/{game.slug}" in cmd_text:
                            matched = game
                            break
                    elif game.launcher == "heroic":
                        if game.install_path and (
                            _inside(proc["exe"], game.install_path)
                            or _inside(proc["cwd"], game.install_path)
                            or game.install_path in cmd_text
                        ):
                            matched = game
                            break
                    elif game.launcher in ("desktop", "bottles"):
                        if _desktop_match(proc, game):
                            matched = game
                            break
                except Exception:
                    continue
        if matched is not None:
            hits.setdefault(matched.id, set()).add(proc["pid"])

    by_id = {g.id: g for g in game_list}
    result = []
    for gid, pid_set in hits.items():
        g = by_id.get(gid)
        if g:
            result.append({"game_id": gid, "name": g.name, "pids": sorted(pid_set), "launcher": g.launcher})
    result.sort(key=lambda r: r["name"].lower())
    return result
