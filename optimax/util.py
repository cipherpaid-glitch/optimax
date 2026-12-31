"""Shared helpers: safe file edits, VDF parsing, formatting, process calls."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from . import paths


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def which(name: str) -> str | None:
    if not name or "/" in name:
        return None
    return shutil.which(name)


def run_cmd(cmd: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
    """Run a command without a shell, capturing text output. Never raises on failure."""
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=os.environ.copy(),
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", f"{cmd[0]}: command not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", f"{cmd[0]}: timed out after {timeout:g}s")
    except OSError as exc:
        return subprocess.CompletedProcess(cmd, 126, "", f"{cmd[0]}: {exc}")


def human_size(num: int | float | None) -> str:
    try:
        n = float(num or 0)
    except (TypeError, ValueError):
        return "0 B"
    if n < 0:
        n = 0.0
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(n)} {unit}"
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return "0 B"


def format_ago(ts: int | float | None) -> str:
    try:
        ts = int(ts or 0)
    except (TypeError, ValueError):
        return "Never"
    if ts <= 0:
        return "Never"
    try:
        dt = datetime.fromtimestamp(ts)
    except (OverflowError, OSError, ValueError):
        return "Never"
    now = datetime.now()
    if dt.date() == now.date():
        return f"Today, {dt.strftime('%H:%M')}"
    if dt.date() == (now - timedelta(days=1)).date():
        return "Yesterday"
    if dt.year == now.year:
        return dt.strftime("%d %b")
    return dt.strftime("%d %b %Y")


def load_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, TypeError):
        return default


def save_json(path: Path, data: Any) -> None:
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def write_text_atomic(path: Path, text: str, mode: int | None = None) -> None:
    """Write text atomically, preserving the existing file mode when possible."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        try:
            mode = path.stat().st_mode & 0o777
        except OSError:
            mode = 0o644
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def backup_file(path: Path, label: str = "config") -> str:
    """Copy a config file into the app's backup folder and return the backup path.

    Backups are timestamped and never deleted automatically. For files that do not
    exist yet, an empty marker is *not* created; callers get an empty string.
    """
    path = Path(path)
    if not path.exists():
        return ""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stamp += f"-{time.time_ns() % 1_000_000_000:09d}"
    safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "-", label).strip("-") or "config"
    try:
        rel = path.resolve().relative_to(paths.home().resolve())
    except (ValueError, OSError):
        resolved = path.resolve()
        rel = resolved.relative_to("/") if resolved.is_absolute() else Path(path.name)
    dest = paths.backups_dir() / stamp / safe_label / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return str(dest)


def write_text_with_backup(path: Path, text: str, label: str = "config") -> str:
    """Back up *path*, then write *text* atomically. Returns backup path (or '')."""
    path = Path(path)
    backup = backup_file(path, label)
    write_text_atomic(path, text)
    return backup


def safe_mkdir(path: Path) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Valve KeyValues (VDF / ACF) round-trip parser
# ---------------------------------------------------------------------------

class VdfParseError(ValueError):
    pass


@dataclass
class VdfNode:
    kind: str  # "object" or "string"
    entries: list[tuple[str, "VdfNode"]] = field(default_factory=list)
    raw: str = ""  # raw token content, escaped as in the source file
    value: str = ""  # decoded value for strings

    @classmethod
    def string(cls, raw_token: str) -> "VdfNode":
        return cls(kind="string", raw=raw_token, value=vdf_unescape(raw_token))

    @classmethod
    def object(cls) -> "VdfNode":
        return cls(kind="object")


def vdf_unescape(raw: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "\\":
                out.append("\\")
            elif nxt == '"':
                out.append('"')
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def vdf_escape(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )


class _VdfParser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.i = 0
        self.n = len(text)

    def _skip(self) -> None:
        while self.i < self.n:
            ch = self.text[self.i]
            if ch in " \t\r\n":
                self.i += 1
            elif self.text.startswith("//", self.i):
                nl = self.text.find("\n", self.i)
                self.i = self.n if nl < 0 else nl + 1
            elif self.text.startswith("/*", self.i):
                end = self.text.find("*/", self.i + 2)
                self.i = self.n if end < 0 else end + 2
            else:
                break

    def _token(self) -> tuple[str, str]:
        """Return (kind, raw) where kind is '{', '}' or 'string'."""
        self._skip()
        if self.i >= self.n:
            raise VdfParseError("unexpected end of file")
        ch = self.text[self.i]
        if ch in "{}":
            self.i += 1
            return ch, ch
        if ch == '"':
            self.i += 1
            start = self.i
            while self.i < self.n:
                c = self.text[self.i]
                if c == "\\":
                    self.i += 2
                    continue
                if c == '"':
                    raw = self.text[start:self.i]
                    self.i += 1
                    return "string", raw
                self.i += 1
            raise VdfParseError("unterminated quoted string")
        # Unquoted token (used by some older VDF files / platform conditionals)
        start = self.i
        while self.i < self.n and self.text[self.i] not in ' \t\r\n{}"':
            self.i += 1
        return "string", self.text[start:self.i]

    def parse_object(self, top: bool = False) -> VdfNode:
        node = VdfNode.object()
        while True:
            self._skip()
            if self.i >= self.n:
                if not top:
                    raise VdfParseError("unexpected end of file inside object")
                return node
            if self.text[self.i] == "}":
                if top:
                    raise VdfParseError("unexpected closing brace at top level")
                self.i += 1
                return node
            kind, key = self._token()
            if kind != "string":
                raise VdfParseError(f"expected key, got {kind!r}")
            kind, val = self._token()
            if kind == "{":
                child = self.parse_object()
                node.entries.append((key, child))
            elif kind == "string":
                node.entries.append((key, VdfNode.string(val)))
            else:
                raise VdfParseError("unexpected closing brace where value was expected")

    def parse(self) -> VdfNode:
        self._skip()
        if self.i >= self.n:
            return VdfNode.object()
        return self.parse_object(top=True)


def vdf_parse(text: str) -> VdfNode:
    return _VdfParser(text).parse()


def vdf_get(node: VdfNode | None, *keys: str) -> VdfNode | None:
    if node is None:
        return None
    cur: VdfNode | None = node
    for key in keys:
        if cur is None or cur.kind != "object":
            return None
        found = None
        for raw_key, child in cur.entries:
            if vdf_unescape(raw_key) == key:
                found = child
        if found is None:
            return None
        cur = found
    return cur


def vdf_get_str(node: VdfNode | None, *keys: str, default: str = "") -> str:
    target = vdf_get(node, *keys)
    if target is None or target.kind != "string":
        return default
    return target.value


def vdf_ensure(node: VdfNode, *keys: str) -> VdfNode:
    cur = node
    for key in keys:
        if cur.kind != "object":
            raise VdfParseError("cannot descend into a string")
        found = None
        for raw_key, child in cur.entries:
            if vdf_unescape(raw_key) == key:
                found = child
                break
        if found is None:
            found = VdfNode.object()
            cur.entries.append((vdf_escape(key), found))
        elif found.kind != "object":
            raise VdfParseError(f"key {key!r} is a string, expected an object")
        cur = found
    return cur


def vdf_set_str(node: VdfNode, keys: Iterable[str], value: str) -> None:
    keys = list(keys)
    if not keys:
        raise ValueError("at least one key is required")
    parent = vdf_ensure(node, *keys[:-1])
    raw = vdf_escape(value)
    for raw_key, child in parent.entries:
        if vdf_unescape(raw_key) == keys[-1]:
            child.kind = "string"
            child.raw = raw
            child.value = value
            child.entries = []
            return
    parent.entries.append((vdf_escape(keys[-1]), VdfNode.string(raw)))


def vdf_serialize(node: VdfNode, depth: int = 0) -> str:
    """Serialize a VDF tree using Steam-like tab indentation."""
    out: list[str] = []

    def emit_object(obj: VdfNode, lvl: int) -> None:
        tabs = "\t" * lvl
        for raw_key, child in obj.entries:
            if child.kind == "object":
                out.append(f'{tabs}"{raw_key}"\n')
                out.append(f"{tabs}{{\n")
                emit_object(child, lvl + 1)
                out.append(f"{tabs}}}\n")
            else:
                out.append(f'{tabs}"{raw_key}"\t\t"{child.raw}"\n')

    emit_object(node, depth)
    return "".join(out)


def vdf_semantic(node: VdfNode) -> Any:
    """Order-insensitive-ish semantic representation used by tests."""
    if node.kind == "string":
        return node.value
    return [(vdf_unescape(k), vdf_semantic(v)) for k, v in node.entries]


# ---------------------------------------------------------------------------
# Misc parsing helpers
# ---------------------------------------------------------------------------

def parse_desktop_file(path: Path) -> dict[str, str]:
    """Parse the [Desktop Entry] section of a .desktop file."""
    result: dict[str, str] = {}
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return result
    in_entry = False
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_entry = stripped == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key not in result:
            result[key] = value.strip()
    return result


_FIELD_CODE_RE = re.compile(r"%[fFuUdDnNickvm]")


def desktop_exec_tokens(exec_line: str, *, shell: bool = False) -> list[str]:
    """Turn a Desktop Entry Exec= value into an argv list (field codes removed)."""
    import shlex

    cleaned = _FIELD_CODE_RE.sub("", exec_line).replace("%%", "%")
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return []
    try:
        tokens = shlex.split(cleaned)
    except ValueError:
        tokens = cleaned.split()
    return tokens


def resolve_icon(icon: str) -> str:
    """Best-effort resolution of a themed icon name to an absolute file path."""
    if not icon:
        return ""
    p = Path(icon)
    if p.is_absolute() and p.exists():
        return str(p)
    name = Path(icon).name
    stem = name
    for ext in (".svg", ".png", ".xpm", ".jpg"):
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break
    exts = (".svg", ".png", ".xpm", ".jpg")
    roots = [
        Path.home() / ".local" / "share" / "icons",
        Path("/usr/share/icons"),
        Path("/var/lib/flatpak/exports/share/icons"),
        Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "icons",
    ]
    sizes = ("256x256", "128x128", "64x64", "48x48", "32x32", "scalable", "symbolic")
    subdirs = ("apps", "applications", "devices", "mimetypes")
    for root in roots:
        if not root.exists():
            continue
        for size in sizes:
            for sub in subdirs:
                for ext in exts:
                    candidate = root / "hicolor" / size / sub / f"{stem}{ext}"
                    if candidate.exists():
                        return str(candidate)
        # Also search a couple of common themes at their common sizes.
        for theme in ("breeze", "breeze-dark", "Adwaita", "Papirus", "Papirus-Dark"):
            for size in ("64x64", "48x48", "32x32", "scalable"):
                for sub in ("apps", "applications", "devices"):
                    for ext in exts:
                        candidate = root / theme / size / sub / f"{stem}{ext}"
                        if candidate.exists():
                            return str(candidate)
    for pd in (Path("/usr/share/pixmaps"), Path.home() / ".local" / "share" / "pixmaps"):
        for ext in exts:
            candidate = pd / f"{stem}{ext}"
            if candidate.exists():
                return str(candidate)
    return ""
