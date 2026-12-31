"""Proton runtimes, GE-Proton update check and reversible shader cache clearing."""

from __future__ import annotations

import json
import os
import shutil
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from . import paths
from .util import human_size, load_json, save_json, vdf_get, vdf_get_str, vdf_parse

GE_API_URL = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases/latest"
GE_RELEASES_URL = "https://github.com/GloriousEggroll/proton-ge-custom/releases"


def steam_running() -> bool:
    try:
        import psutil  # type: ignore

        for p in psutil.process_iter(["name"]):
            if (p.info.get("name") or "").lower() == "steam":
                return True
    except Exception:
        pass
    return False


def library_steamapps_dirs() -> list[Path]:
    """All steamapps dirs from every Steam root plus libraryfolders.vdf paths."""
    out: list[Path] = []
    seen: set[str] = set()

    def add(p: Path) -> None:
        try:
            key = str(p.resolve())
        except OSError:
            key = str(p)
        if key not in seen and p.is_dir():
            seen.add(key)
            out.append(p)

    for root in paths.steam_roots():
        add(root / "steamapps")
        lf = root / "steamapps" / "libraryfolders.vdf"
        if lf.is_file():
            try:
                tree = vdf_parse(lf.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                tree = None
            folders = vdf_get(tree, "libraryfolders") if tree is not None else None
            if folders is not None and folders.kind == "object":
                for _k, child in folders.entries:
                    if child.kind != "object":
                        continue
                    p = vdf_get_str(child, "path")
                    if p:
                        add(Path(p) / "steamapps")
    return out


# ---------------------------------------------------------------------------
# Proton runtimes
# ---------------------------------------------------------------------------

def _proton_version_text(folder: Path) -> str:
    for name in ("version", "compatibilitytool.vdf", "toolmanifest.vdf"):
        p = folder / name
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if name == "version":
            line = next((l.strip() for l in text.splitlines() if l.strip()), "")
            if line:
                return line
        else:
            try:
                tree = vdf_parse(text)
            except Exception:
                continue
            ver = vdf_get_str(tree, "compatibilitytools", "compat_tools")
            # compatibilitytool.vdf: {"compatibilitytools":{"compat_tools":{"<name>":{"display_name":"..."}}}}
            ct = vdf_get(tree, "compatibilitytools", "compat_tools")
            if ct is not None and ct.kind == "object":
                for _k, child in ct.entries:
                    disp = vdf_get_str(child, "display_name")
                    if disp:
                        return disp
            if ver:
                return ver
    return ""


def list_protons() -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}

    def consider(folder: Path, kind_hint: str = "") -> None:
        if not folder.is_dir():
            return
        name = folder.name
        # Symlinked tool dirs resolve to the same target; keep first display name.
        key = name
        if key in found:
            return
        version_line = _proton_version_text(folder)
        low = (name + " " + version_line).lower()
        is_ge = "ge-proton" in low or kind_hint == "GE-Proton"
        if not is_ge and not (name.lower().startswith("proton") or "proton" in name.lower() or kind_hint == "Proton"):
            return
        kind = "GE-Proton" if is_ge else "Proton"
        found[key] = {
            "name": name,
            "display_name": version_line if version_line and version_line.lower() != name.lower() else name,
            "kind": kind,
            "version": version_line or name,
            "path": str(folder),
            "source": kind_hint or ("compatibilitytools.d" if kind == "Proton" else ""),
        }

    comp_dirs: list[Path] = []
    for base in [paths.home() / ".steam" / "root", paths.home() / ".local" / "share" / "Steam", paths.home() / ".steam" / "steam"]:
        c = base / "compatibilitytools.d"
        if c.is_dir():
            try:
                real = str(c.resolve())
            except OSError:
                real = str(c)
            if all(str(x.resolve()) != real for x in comp_dirs):
                comp_dirs.append(c)
    for c in comp_dirs:
        try:
            entries = sorted(c.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for folder in entries:
            if folder.is_dir():
                consider(folder, "GE-Proton" if "ge-proton" in folder.name.lower() else "Proton")

    for steamapps in library_steamapps_dirs():
        common = steamapps / "common"
        if not common.is_dir():
            continue
        try:
            entries = sorted(common.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for folder in entries:
            low = folder.name.lower()
            if folder.is_dir() and (low.startswith("proton") and " " in folder.name or "proton" in low):
                if low.startswith("proton - "):
                    consider(folder, "Proton")
    return sorted(found.values(), key=lambda d: (0 if d["kind"] == "GE-Proton" else 1, d["name"].lower()))


def latest_ge_proton(timeout: float = 10.0) -> dict[str, Any]:
    """Query GitHub for the newest GE-Proton release. Never raises."""
    req = urllib.request.Request(
        GE_API_URL,
        headers={
            "User-Agent": "Optimax/1.0 (+https://github.com/)",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        tag = str(data.get("tag_name") or "").strip()
        if not tag:
            return {"ok": False, "error": "GitHub response did not contain a release tag."}
        assets = data.get("assets") if isinstance(data.get("assets"), list) else []
        tarball = ""
        for a in assets:
            if isinstance(a, dict) and str(a.get("name", "")).endswith(".tar.xz"):
                tarball = str(a.get("browser_download_url") or "")
                break
        return {
            "ok": True,
            "tag": tag,
            "name": str(data.get("name") or tag),
            "url": str(data.get("html_url") or GE_RELEASES_URL),
            "published_at": str(data.get("published_at") or ""),
            "tarball_url": tarball,
            "releases_url": GE_RELEASES_URL,
            "checked_at": int(time.time()),
        }
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"GitHub API returned HTTP {exc.code} (rate limit or network policy).", "releases_url": GE_RELEASES_URL}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {"ok": False, "error": f"Could not reach GitHub: {exc}", "releases_url": GE_RELEASES_URL}


def ge_install_hint(tag: str = "") -> str:
    name = tag or "GE-Proton"
    return (
        "Manual install (only shown, never run by Optimax):\n"
        "  1. Download the .tar.xz from https://github.com/GloriousEggroll/proton-ge-custom/releases\n"
        f"  2. mkdir -p ~/.steam/root/compatibilitytools.d && tar -xf {name}.tar.xz -C ~/.steam/root/compatibilitytools.d/\n"
        "  3. Restart Steam and pick it under Properties → Compatibility."
    )


# ---------------------------------------------------------------------------
# Shader caches
# ---------------------------------------------------------------------------

def _dir_stats(path: Path) -> tuple[int, int]:
    """Return (total_bytes, file_count) for a directory tree, safely."""
    total = 0
    files = 0
    for root, _dirs, names in os.walk(path, followlinks=False):
        for n in names:
            try:
                st = os.lstat(os.path.join(root, n))
            except OSError:
                continue
            total += st.st_size
            files += 1
    return total, files


def _manifest_names() -> dict[str, str]:
    names: dict[str, str] = {}
    for steamapps in library_steamapps_dirs():
        for m in steamapps.glob("appmanifest_*.acf"):
            try:
                tree = vdf_parse(m.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            state = vdf_get(tree, "AppState")
            if state is None:
                continue
            appid = vdf_get_str(state, "appid", default="") or m.stem.replace("appmanifest_", "")
            name = vdf_get_str(state, "name", default="").strip()
            if appid and name:
                names[appid] = name
    return names


def list_shader_caches(game_names: dict[str, str] | None = None) -> dict[str, Any]:
    names = _manifest_names()
    if game_names:
        for k, v in game_names.items():
            if k and v:
                names.setdefault(k, v)
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for steamapps in library_steamapps_dirs():
        cache_root = steamapps / "shadercache"
        if not cache_root.is_dir():
            continue
        try:
            children = sorted(cache_root.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for d in children:
            if not d.is_dir():
                continue
            if d.name in seen:
                continue
            seen.add(d.name)
            size, files = _dir_stats(d)
            entries.append({
                "appid": d.name,
                "name": names.get(d.name, f"App {d.name}"),
                "path": str(d),
                "size": size,
                "size_text": human_size(size),
                "files": files,
            })
    entries.sort(key=lambda e: (-e["size"], e["name"].lower()))
    total = sum(e["size"] for e in entries)
    return {"entries": entries, "total": total, "total_text": human_size(total)}


class ShaderManager:
    def __init__(self) -> None:
        self._tokens: dict[str, dict[str, Any]] = {}

    # -- backup index ---------------------------------------------------
    def _index(self) -> list[dict[str, Any]]:
        raw = load_json(paths.shader_backups_index(), [])
        return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []

    def _save_index(self, entries: list[dict[str, Any]]) -> None:
        save_json(paths.shader_backups_index(), entries)

    def backups(self) -> list[dict[str, Any]]:
        out = []
        for b in self._index():
            item = dict(b)
            item["size_text"] = human_size(int(item.get("size") or 0))
            exists = Path(str(item.get("backup_path") or "")).exists()
            item["available"] = exists and not item.get("restored_at")
            out.append(item)
        return list(reversed(out))

    # -- preview / apply ------------------------------------------------
    def preview_clear(self, appid: str, name: str, path: str, size: int) -> dict[str, Any]:
        target = Path(path)
        token = uuid.uuid4().hex
        self._tokens[token] = {
            "kind": "clear",
            "appid": appid,
            "name": name,
            "path": str(target),
            "size": int(size),
            "created": time.time(),
        }
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = paths.shader_backups_dir() / f"{stamp}-{appid}"
        return {
            "token": token,
            "kind": "clear",
            "title": "Clear shader cache",
            "name": name,
            "appid": appid,
            "size": int(size),
            "size_text": human_size(int(size)),
            "source": str(target),
            "destination": str(dest),
            "steps": [
                {"label": "Shader cache folder", "detail": str(target)},
                {"label": "Space freed", "detail": human_size(int(size))},
                {"label": "Moved to backup (reversible)", "detail": str(dest)},
                {"label": "Steam must be closed", "detail": "Clearing is blocked while Steam is running so it cannot recreate or corrupt the cache mid-write."},
            ],
            "warning": "Steam is currently running. Close Steam before confirming." if steam_running() else "",
        }

    def apply_clear(self, token: str) -> dict[str, Any]:
        pending = self._tokens.pop(token, None)
        if pending is None or pending["kind"] != "clear":
            return {"ok": False, "message": "This preview has expired. Review the change again."}
        if steam_running():
            return {"ok": False, "message": "Steam is running. Close Steam first, then clear the shader cache."}
        src = Path(pending["path"])
        if not src.is_dir():
            return {"ok": False, "message": "Shader cache folder no longer exists."}
        if src.parent.name != "shadercache":
            return {"ok": False, "message": "Refusing to move a folder that is not inside a Steam shadercache directory."}
        size, files = _dir_stats(src)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = paths.shader_backups_dir() / f"{stamp}-{pending['appid']}"
        n = 1
        while dest.exists():
            dest = paths.shader_backups_dir() / f"{stamp}-{pending['appid']}-{n}"
            n += 1
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        except OSError as exc:
            return {"ok": False, "message": f"Could not move shader cache: {exc}"}
        entry = {
            "id": uuid.uuid4().hex,
            "appid": pending["appid"],
            "name": pending["name"],
            "size": size,
            "files": files,
            "original_path": str(src),
            "backup_path": str(dest),
            "created_at": int(time.time()),
            "restored_at": None,
        }
        index = self._index()
        index.append(entry)
        try:
            self._save_index(index)
        except OSError as exc:
            # Roll back the move so state stays consistent.
            try:
                shutil.move(str(dest), str(src))
            except OSError:
                pass
            return {"ok": False, "message": f"Could not write backup index: {exc}"}
        return {
            "ok": True,
            "message": f"Cleared {human_size(size)} of shader cache for {pending['name']}. Backup kept at {dest}.",
            "backup": entry,
        }

    def preview_restore(self, backup_id: str) -> dict[str, Any]:
        entry = next((b for b in self._index() if b.get("id") == backup_id), None)
        if entry is None:
            return {"ok": False, "message": "Backup entry not found."}
        backup_path = Path(str(entry.get("backup_path") or ""))
        original = Path(str(entry.get("original_path") or ""))
        warning = ""
        blocked = ""
        if not backup_path.is_dir():
            blocked = "The backup folder is missing on disk."
        elif original.exists():
            blocked = f"A shader cache already exists at {original}. Clear it first, then restore this backup."
        elif steam_running():
            blocked = "Steam is running. Close Steam before restoring a shader cache."
        token = uuid.uuid4().hex
        self._tokens[token] = {"kind": "restore", "backup_id": backup_id, "created": time.time()}
        return {
            "token": token,
            "kind": "restore",
            "title": "Restore shader cache backup",
            "name": entry.get("name", entry.get("appid", "")),
            "appid": entry.get("appid", ""),
            "size": int(entry.get("size") or 0),
            "size_text": human_size(int(entry.get("size") or 0)),
            "source": str(backup_path),
            "destination": str(original),
            "steps": [
                {"label": "Backup folder", "detail": str(backup_path)},
                {"label": "Restore to", "detail": str(original)},
                {"label": "Note", "detail": "Steam will reuse the existing shader cache instead of recompiling it."},
            ],
            "warning": warning,
            "blocked": blocked,
        }

    def apply_restore(self, token: str) -> dict[str, Any]:
        pending = self._tokens.pop(token, None)
        if pending is None or pending["kind"] != "restore":
            return {"ok": False, "message": "This preview has expired. Review the change again."}
        index = self._index()
        entry = next((b for b in index if b.get("id") == pending["backup_id"]), None)
        if entry is None:
            return {"ok": False, "message": "Backup entry not found."}
        backup_path = Path(str(entry.get("backup_path") or ""))
        original = Path(str(entry.get("original_path") or ""))
        if steam_running():
            return {"ok": False, "message": "Steam is running. Close Steam before restoring a shader cache."}
        if not backup_path.is_dir():
            return {"ok": False, "message": "The backup folder is missing on disk."}
        if original.exists():
            return {"ok": False, "message": "A shader cache already exists at the original location. Clear it first."}
        try:
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(backup_path), str(original))
        except OSError as exc:
            return {"ok": False, "message": f"Could not restore shader cache: {exc}"}
        entry["restored_at"] = int(time.time())
        try:
            self._save_index(index)
        except OSError:
            pass
        return {"ok": True, "message": f"Restored shader cache for {entry.get('name', entry.get('appid'))}."}
