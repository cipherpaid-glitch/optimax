"""Live telemetry: CPU / GPU / RAM from kernel interfaces and MangoHud CSV logs."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from . import paths
from .system_info import get_memory_info
from .util import run_cmd

_ENGINE_LINE_PREFIX = "drm-engine-"


def _read_text(path: Path | str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _hwmon_temp(kind: str) -> float | None:
    """Read a temperature (Celsius) from hwmon for a chip name or list of names."""
    names = [kind] if isinstance(kind, str) else list(kind)
    base = Path("/sys/class/hwmon")
    if not base.is_dir():
        return None
    candidates: list[tuple[int, Path]] = []
    for hw in sorted(base.glob("hwmon*")):
        chip = _read_text(hw / "name").strip().lower()
        if not any(n in chip for n in names):
            continue
        for i, label_file in enumerate(sorted(hw.glob("temp*_label"))):
            label = _read_text(label_file).strip().lower()
            idx = label_file.name.split("_")[0]
            input_file = hw / f"{idx}_input"
            val = _read_text(input_file).strip()
            if not val:
                continue
            try:
                temp = int(val) / 1000.0
            except ValueError:
                continue
            if temp <= 0 or temp > 150:
                continue
            priority = 0 if any(w in label for w in ("package", "tctl", "tdie", "composite", "edge")) else 1
            candidates.append((priority, temp))
        if not candidates:
            for i in range(1, 6):
                val = _read_text(hw / f"temp{i}_input").strip()
                if not val:
                    continue
                try:
                    temp = int(val) / 1000.0
                except ValueError:
                    continue
                if 0 < temp <= 150:
                    candidates.append((2, temp))
                    break
        if candidates:
            break
    if not candidates:
        return None
    candidates.sort(key=lambda t: t[0])
    return round(candidates[0][1], 1)


def _cpu_temp() -> float | None:
    t = _hwmon_temp(["coretemp", "k10temp", "zenpower", "cpu_thermal", "soc_thermal"])
    if t is not None:
        return t
    for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
        ztype = _read_text(zone / "type").lower()
        if "x86_pkg" in ztype or "cpu" in ztype or "pkg" in ztype:
            val = _read_text(zone / "temp").strip()
            try:
                temp = int(val) / 1000.0
            except ValueError:
                continue
            if 0 < temp <= 150:
                return round(temp, 1)
    return None


def _cpu_freq_mhz() -> float | None:
    vals: list[float] = []
    for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq")):
        try:
            vals.append(int(_read_text(p).strip()) / 1000.0)
        except ValueError:
            continue
    if not vals:
        for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/cpuinfo_cur_freq")):
            try:
                vals.append(int(_read_text(p).strip()) / 1000.0)
            except ValueError:
                continue
    if not vals:
        return None
    return round(sum(vals) / len(vals), 0)


class _CpuSampler:
    def __init__(self) -> None:
        self._prev: tuple[int, int] | None = None  # (busy, total)

    def sample(self) -> float | None:
        line = ""
        for l in _read_text("/proc/stat").splitlines():
            if l.startswith("cpu "):
                line = l
                break
        if not line:
            return None
        parts = line.split()[1:]
        try:
            nums = [int(x) for x in parts]
        except ValueError:
            return None
        idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
        total = sum(nums)
        busy = total - idle
        if self._prev is None:
            self._prev = (busy, total)
            return None
        d_busy = busy - self._prev[0]
        d_total = total - self._prev[1]
        self._prev = (busy, total)
        if d_total <= 0:
            return None
        return max(0.0, min(100.0, d_busy / d_total * 100.0))


class _IntelGpuSampler:
    """Utilisation from i915 DRM fdinfo engine busyness counters."""

    def __init__(self) -> None:
        self._prev: dict[tuple[str, str], int] = {}
        self._prev_time: float | None = None

    def _read_engines(self) -> dict[tuple[str, str], int]:
        sums: dict[tuple[str, str], int] = {}
        proc = Path("/proc")
        try:
            pids = [p for p in os.listdir(proc) if p.isdigit()]
        except OSError:
            return sums
        for pid in pids:
            fdinfo = proc / pid / "fdinfo"
            try:
                fds = os.listdir(fdinfo)
            except OSError:
                continue
            for fd in fds:
                text = _read_text(fdinfo / fd)
                if "drm-engine-" not in text:
                    continue
                client = ""
                pdev = ""
                for line in text.splitlines():
                    if line.startswith("drm-client-id:"):
                        client = line.split(":", 1)[1].strip()
                    elif line.startswith("drm-pdev:"):
                        pdev = line.split(":", 1)[1].strip()
                    elif line.startswith(_ENGINE_LINE_PREFIX):
                        key_part, _, val_part = line.partition(":")
                        engine = key_part.strip()
                        try:
                            ns = int(val_part.strip().split()[0])
                        except (ValueError, IndexError):
                            continue
                        key = (f"{pid}:{client}:{pdev}", engine)
                        sums[key] = ns
        return sums

    def sample(self) -> float | None:
        now = time.monotonic()
        engines = self._read_engines()
        if self._prev_time is None:
            self._prev = engines
            self._prev_time = now
            return None
        elapsed_ns = max(1, int((now - self._prev_time) * 1e9))
        if not engines:
            self._prev = engines
            self._prev_time = now
            return 0.0
        best = 0.0
        for key, ns in engines.items():
            prev = self._prev.get(key)
            if prev is None:
                continue
            delta = max(0, ns - prev)
            pct = delta / elapsed_ns * 100.0
            if pct > best:
                best = pct
        self._prev = engines
        self._prev_time = now
        return max(0.0, min(100.0, best))


class _GpuSampler:
    def __init__(self, gpu_info: dict[str, Any] | None = None) -> None:
        info = gpu_info or {}
        self.vendor = str(info.get("vendor") or "unknown")
        self.driver = str(info.get("driver") or "")
        self._intel = _IntelGpuSampler() if self.vendor == "intel" else None
        self._amd_card: Path | None = None
        if self.vendor == "amd":
            for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
                if (card / "device" / "gpu_busy_percent").exists():
                    self._amd_card = card / "device"
                    break
        self._nvidia_ok = self.vendor == "nvidia"

    def sample(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "usage_pct": None, "temp_c": None, "vram_used": None, "vram_total": None,
            "source": "unavailable", "vendor": self.vendor,
        }
        if self.vendor == "intel":
            if self._intel is not None:
                out["usage_pct"] = self._intel.sample()
                out["source"] = "i915 fdinfo engine counters"
            out["temp_c"] = _hwmon_temp(["i915", "xe"])
            if out["usage_pct"] is None and out["source"] == "unavailable":
                out["source"] = "starting…"
        elif self.vendor == "amd":
            if self._amd_card is not None:
                val = _read_text(self._amd_card / "gpu_busy_percent").strip()
                try:
                    out["usage_pct"] = float(val)
                    out["source"] = "amdgpu gpu_busy_percent"
                except ValueError:
                    pass
                used = _read_text(self._amd_card / "mem_info_vram_used").strip()
                total = _read_text(self._amd_card / "mem_info_vram_total").strip()
                try:
                    out["vram_used"] = int(used)
                    out["vram_total"] = int(total)
                except ValueError:
                    pass
            out["temp_c"] = _hwmon_temp(["amdgpu"])
        elif self.vendor == "nvidia":
            proc = run_cmd(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                timeout=2.0,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
                try:
                    out["usage_pct"] = float(parts[0])
                    out["temp_c"] = float(parts[1])
                    out["vram_used"] = int(float(parts[2])) * 1024 * 1024
                    out["vram_total"] = int(float(parts[3])) * 1024 * 1024
                    out["source"] = "nvidia-smi"
                except (ValueError, IndexError):
                    pass
            out["temp_c"] = out["temp_c"] if out["temp_c"] is not None else _hwmon_temp(["nvidia"])
        return out


def mangohud_log_dirs() -> list[Path]:
    """Folders that may contain MangoHud CSV logs, in priority order."""
    dirs: list[Path] = [paths.mangohud_log_dir()]
    cfg = paths.home() / ".config" / "MangoHud" / "MangoHud.conf"
    try:
        for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            if key.strip().lower() == "output_folder" and val.strip():
                dirs.append(Path(os.path.expanduser(val.strip())))
    except OSError:
        pass
    dirs += [
        paths.home() / "MangoHud",
        paths.home() / ".local" / "share" / "MangoHud",
        paths.home() / "mangohud-logs",
    ]
    out: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        try:
            key = str(d.expanduser().resolve())
        except OSError:
            key = str(d)
        if key not in seen:
            seen.add(key)
            out.append(d.expanduser())
    return out


def _parse_mango_row(header: list[str], line: str) -> dict[str, float] | None:
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 2:
        return None
    row: dict[str, float] = {}
    for i, name in enumerate(header):
        if i >= len(parts):
            break
        try:
            row[name] = float(parts[i])
        except ValueError:
            continue
    if "fps" not in row and "frametime" not in row:
        return None
    return row


class MangoHudLogWatcher:
    """Follows the newest MangoHud CSV log and yields the latest frame metrics."""

    def __init__(self) -> None:
        self._path: Path | None = None
        self._offset = 0
        self._header: list[str] = []
        self._latest: dict[str, float] | None = None
        self._latest_ts: float | None = None
        self._dirs = mangohud_log_dirs()

    def _newest_log(self) -> Path | None:
        best: Path | None = None
        best_mtime = 0.0
        for d in mangohud_log_dirs():
            if not d.is_dir():
                continue
            try:
                for p in d.glob("*.csv"):
                    try:
                        st = p.stat()
                    except OSError:
                        continue
                    if st.st_size > 0 and st.st_mtime >= best_mtime:
                        best, best_mtime = p, st.st_mtime
            except OSError:
                continue
        return best

    def _reset(self, path: Path | None) -> None:
        self._path = path
        self._offset = 0
        self._header = []
        self._latest = None
        self._latest_ts = None

    def _read_new(self, max_bytes: int = 1_000_000) -> None:
        if self._path is None:
            return
        try:
            size = self._path.stat().st_size
        except OSError:
            return
        if size < self._offset:
            self._offset = 0
            self._header = []
        if size == self._offset:
            return
        try:
            with open(self._path, "rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read(max_bytes)
        except OSError:
            return
        if not chunk:
            return
        # Only advance past complete lines so a partially written row is retried.
        last_nl = chunk.rfind(b"\n")
        if last_nl < 0:
            return
        complete = chunk[: last_nl + 1]
        self._offset += len(complete)
        text = complete.decode("utf-8", errors="replace")
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.startswith("fps,"):
                self._header = [c.strip() for c in line.split(",")]
                continue
            if not self._header:
                continue
            row = _parse_mango_row(self._header, line)
            if row is not None:
                self._latest = row
                self._latest_ts = time.time()

    def sample(self) -> dict[str, Any]:
        newest = self._newest_log()
        if newest != self._path:
            # Follow a new log file when one appears (MangoHud rotates on game launch).
            switch = False
            if newest is None:
                switch = self._path is not None
            elif self._path is None:
                switch = True
            else:
                try:
                    switch = newest.stat().st_mtime >= self._path.stat().st_mtime
                except OSError:
                    switch = True
            if switch:
                self._reset(newest)
        self._read_new()
        out: dict[str, Any] = {
            "available": False,
            "fps": None,
            "frametime_ms": None,
            "gpu_load": None,
            "cpu_load": None,
            "stale": True,
            "age_s": None,
            "source": str(self._path) if self._path else "",
            "search_dirs": [str(d) for d in self._dirs],
            "message": "",
        }
        if self._path is None:
            out["message"] = "No MangoHud CSV log found yet. Launch a game through an Optimax preset to enable logging."
            return out
        out["source"] = str(self._path)
        if self._latest is None:
            out["message"] = "MangoHud log found, but no frame data rows yet. Start playing to populate it."
            return out
        try:
            age = time.time() - self._path.stat().st_mtime
        except OSError:
            age = 9999.0
        out["available"] = True
        out["fps"] = round(self._latest.get("fps", 0.0), 1) if "fps" in self._latest else None
        out["frametime_ms"] = round(self._latest.get("frametime", 0.0), 2) if "frametime" in self._latest else None
        out["gpu_load"] = self._latest.get("gpu_load")
        out["cpu_load"] = self._latest.get("cpu_load")
        out["age_s"] = round(age, 1)
        out["stale"] = age > 4.0
        out["message"] = (
            f"MangoHud log is not updating ({age:.0f}s old). It refreshes while the game is running."
            if out["stale"] else ""
        )
        return out


# ---------------------------------------------------------------------------
# Monitor
# ---------------------------------------------------------------------------

HISTORY_LEN = 120


class Monitor:
    def __init__(self, gpu_info: dict[str, Any] | None = None) -> None:
        self._cpu = _CpuSampler()
        self._gpu = _GpuSampler(gpu_info)
        self._mango = MangoHudLogWatcher()
        self._mem = get_memory_info()
        self.history: dict[str, list[float | None]] = {"cpu": [], "gpu": [], "ram": [], "fps": []}
        self._last: dict[str, Any] | None = None

    def sample(self) -> dict[str, Any]:
        cpu = self._cpu.sample()
        cpu_temp = _cpu_temp()
        cpu_freq = _cpu_freq_mhz()
        gpu = self._gpu.sample()
        mem = get_memory_info()
        self._mem = mem
        total = mem.get("total") or 0
        used = max(0, total - int(mem.get("available") or 0))
        ram_pct = (used / total * 100.0) if total else None
        mango = self._mango.sample()

        self.history["cpu"].append(cpu)
        self.history["gpu"].append(gpu.get("usage_pct"))
        self.history["ram"].append(ram_pct)
        self.history["fps"].append(mango.get("fps") if mango.get("available") and not mango.get("stale") else None)
        for k in self.history:
            if len(self.history[k]) > HISTORY_LEN:
                self.history[k] = self.history[k][-HISTORY_LEN:]

        data: dict[str, Any] = {
            "ts": time.time(),
            "cpu": {
                "usage_pct": round(cpu, 1) if cpu is not None else None,
                "temp_c": cpu_temp,
                "freq_mhz": cpu_freq,
            },
            "gpu": {
                "usage_pct": round(gpu["usage_pct"], 1) if gpu.get("usage_pct") is not None else None,
                "temp_c": gpu.get("temp_c"),
                "vram_used": gpu.get("vram_used"),
                "vram_total": gpu.get("vram_total"),
                "source": gpu.get("source") or "",
                "vendor": gpu.get("vendor") or "",
            },
            "memory": {
                "used": used,
                "total": total,
                "used_pct": round(ram_pct, 1) if ram_pct is not None else None,
                "swap_total": mem.get("swap_total", 0),
            },
            "mangohud": mango,
            "history": {k: list(v) for k, v in self.history.items()},
        }
        self._last = data
        return data
