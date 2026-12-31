"""Read-only hardware, display, session and tool inspection."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
from pathlib import Path
from typing import Any

from . import tools
from .util import human_size, run_cmd, which

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text or "")


def _read_text(path: Path | str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# CPU
# ---------------------------------------------------------------------------

def get_cpu_info() -> dict[str, Any]:
    model = ""
    for line in _read_text("/proc/cpuinfo").splitlines():
        if line.lower().startswith("model name"):
            model = line.split(":", 1)[1].strip()
            break
    if not model:
        model = _read_text("/sys/devices/system/cpu/cpu0/../model_name").strip() or "Unknown CPU"

    governors: list[str] = []
    gov_paths = sorted(Path("/sys/devices/system/cpu").glob("cpu*/cpufreq/scaling_governor"))
    for p in gov_paths:
        val = _read_text(p).strip()
        if val:
            governors.append(val)
    available: list[str] = []
    avail_paths = sorted(Path("/sys/devices/system/cpu").glob("cpu*/cpufreq/scaling_available_governors"))
    if avail_paths:
        available = _read_text(avail_paths[0]).split()
    driver = ""
    driver_link = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver")
    if driver_link.exists():
        driver = _read_text(driver_link).strip()

    logical = os.cpu_count() or len(governors) or 1
    phys_ids: set[str] = set()
    core_ids: set[tuple[str, str]] = set()
    phys = ""
    core = ""
    for line in _read_text("/proc/cpuinfo").splitlines():
        if not line.strip():
            phys = core = ""
            continue
        if line.startswith("physical id"):
            phys = line.split(":", 1)[1].strip()
            phys_ids.add(phys)
        elif line.startswith("core id"):
            core = line.split(":", 1)[1].strip()
            core_ids.add((phys, core))
    physical = len(core_ids) if core_ids else logical

    current = governors[0] if governors else ""
    if governors and len(set(governors)) > 1:
        current = "mixed"

    return {
        "model": model,
        "logical": logical,
        "physical": physical,
        "governor": current,
        "governors": governors,
        "available_governors": available,
        "driver": driver,
        "cpufreq": bool(governors),
        "can_performance": bool(governors) and ("performance" in available),
    }


# ---------------------------------------------------------------------------
# GPU
# ---------------------------------------------------------------------------

_VENDOR_LABELS = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA", "0x1a03": "ASPEED"}
_VENDOR_KEYS = {"0x8086": "intel", "0x1002": "amd", "0x10de": "nvidia"}


def _short_gpu_model(model: str, vendor_key: str) -> str:
    text = model
    for prefix in ("Mesa ", "Intel(R) ", "AMD ", "NVIDIA ", "Corporation "):
        text = text.replace(prefix, "")
    if vendor_key == "intel":
        m = re.search(r"(HD Graphics\s+\w+|UHD Graphics\s+\w+|Iris(?:\s+\w+)?\s+Graphics\s+\w*|Arc(?:\s+\w+)?(?:\s+Graphics)?)", text)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip()
    if vendor_key == "amd":
        m = re.search(r"(Radeon\s+[A-Za-z0-9 ()]+?)(?:\s*\(|$)", text)
        if m:
            return m.group(1).strip()
    if vendor_key == "nvidia":
        m = re.search(r"(GeForce\s+[A-Za-z0-9 ]+|Quadro\s+[A-Za-z0-9 ]+|RTX\s+[A-Za-z0-9 ]+)", text)
        if m:
            return " ".join(m.group(1).split()[:4])
    cleaned = " ".join(text.split())
    return cleaned[:42] or "Unknown GPU"


def _gl_info() -> dict[str, str]:
    out = {"renderer": "", "vendor": "", "version": ""}
    if not which("glxinfo") or not os.environ.get("DISPLAY"):
        return out
    proc = run_cmd(["glxinfo", "-B"], timeout=4.0)
    if proc.returncode != 0:
        return out
    for line in proc.stdout.splitlines():
        s = line.strip()
        if s.startswith("OpenGL renderer string:"):
            out["renderer"] = s.split(":", 1)[1].strip()
        elif s.startswith("OpenGL vendor string:"):
            out["vendor"] = s.split(":", 1)[1].strip()
        elif s.startswith("OpenGL core profile version string:") or s.startswith("OpenGL version string:"):
            if not out["version"]:
                out["version"] = s.split(":", 1)[1].strip()
    m = re.search(r"Mesa\s+([0-9][0-9A-Za-z.\-+]*)", out["version"])
    out["mesa"] = m.group(1) if m else ""
    return out


def _gpu_vendor_advice(vendor_key: str, driver: str, tools_status: dict[str, dict[str, Any]]) -> list[str]:
    if vendor_key == "intel":
        return [
            "Intel integrated graphics share system RAM: keep games at the display's native resolution and close background apps while playing.",
            "GameMode (gamemoderun) raises the CPU governor to performance so the iGPU gets full CPU headroom.",
            "Use the Mesa ANV Vulkan driver (default) and keep mesa up to date; avoid forcing the older i965 driver on Gen9+.",
        ]
    if vendor_key == "amd":
        return [
            "Use the Mesa RADV Vulkan driver (default on CachyOS) with the amdgpu kernel driver.",
            "Enable Adaptive Sync / VRR in System Settings → Display & Monitor when the monitor supports it, then use the Cinematic preset.",
            "GameMode and MangoHud are available natively; add `radv_perftest=gpl` only if you know your titles benefit from it.",
        ]
    if vendor_key == "nvidia":
        advice = [
            "Use the proprietary NVIDIA driver (nvidia-open / nvidia) and make sure `nvidia-drm.modeset=1` is active for Wayland.",
            "VRR on Wayland needs a VRR-capable monitor with Adaptive Sync enabled in KDE Display settings.",
            "Shader cache lives in ~/.nv/GLCache; set __GL_SHADER_DISK_CACHE=1 and __GL_SHADER_DISK_CACHE_SIZE if it grows too large.",
        ]
        if not tools_status.get("nvidia-smi", {}).get("available"):
            advice.append("nvidia-smi was not found, so GPU load and temperature are unavailable in the Live Monitor.")
        return advice
    return ["GPU vendor not recognised; vendor-specific tuning advice is unavailable."]


def get_gpu_info(tools_status: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    tools_status = tools_status or tools.tool_status()
    vendor_hex = ""
    device_hex = ""
    driver = ""
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        dev = card / "device"
        if not (dev / "vendor").exists():
            continue
        v = _read_text(dev / "vendor").strip().lower()
        d = _read_text(dev / "device").strip().lower()
        if v in _VENDOR_LABELS:
            vendor_hex, device_hex = v, d
            try:
                driver = Path(os.path.realpath(dev / "driver")).name
            except OSError:
                driver = ""
            break

    vendor_key = _VENDOR_KEYS.get(vendor_hex, "unknown")
    gl = _gl_info()
    renderer = gl.get("renderer", "")
    model = renderer or ""
    if not model and vendor_hex:
        # lspci fallback
        for line in run_cmd(["lspci", "-nn"], timeout=3.0).stdout.splitlines():
            if vendor_hex in line.lower() and ("vga" in line.lower() or "3d" in line.lower() or "display" in line.lower()):
                model = line.split(":", 2)[-1].strip()
                break
    if not model:
        model = f"{_VENDOR_LABELS.get(vendor_hex, 'Unknown')} GPU"

    # If glxinfo reports a different vendor (e.g. software rendering), trust sysfs.
    if vendor_key == "unknown":
        low = renderer.lower()
        if "intel" in low:
            vendor_key = "intel"
        elif "amd" in low or "radeon" in low:
            vendor_key = "amd"
        elif "nvidia" in low:
            vendor_key = "nvidia"

    memory = "Shared system memory" if vendor_key == "intel" else ""
    try:
        if vendor_key == "amd":
            vram = _read_text(Path("/sys/class/drm/card0/device/mem_info_vram_total")).strip()
            if vram:
                memory = human_size(int(vram))
        elif vendor_key == "nvidia" and tools_status.get("nvidia-smi", {}).get("available"):
            proc = run_cmd(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], timeout=3.0)
            if proc.returncode == 0 and proc.stdout.strip():
                memory = f"{proc.stdout.strip().splitlines()[0].strip()} MiB"
    except (ValueError, OSError):
        pass

    return {
        "vendor": vendor_key,
        "vendor_label": _VENDOR_LABELS.get(vendor_hex, vendor_key.capitalize()),
        "model": model,
        "short_model": _short_gpu_model(model, vendor_key),
        "driver": driver or "unknown",
        "pci": f"{vendor_hex}:{device_hex}".strip(":"),
        "mesa": gl.get("mesa", ""),
        "gl_renderer": renderer,
        "gl_version": gl.get("version", ""),
        "memory": memory,
        "advice": _gpu_vendor_advice(vendor_key, driver, tools_status),
    }


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------

def get_memory_info() -> dict[str, Any]:
    mem: dict[str, int] = {}
    for line in _read_text("/proc/meminfo").splitlines():
        if ":" in line:
            key, rest = line.split(":", 1)
            parts = rest.split()
            if parts and parts[0].isdigit():
                mem[key.strip()] = int(parts[0]) * 1024  # kB -> bytes
    total = mem.get("MemTotal", 0)
    available = mem.get("MemAvailable", mem.get("MemFree", 0))
    swap_total = mem.get("SwapTotal", 0)
    return {
        "total": total,
        "total_text": human_size(total),
        "available": available,
        "swap_total": swap_total,
        "swap_text": human_size(swap_total),
        "ram_gib": round(total / (1024 ** 3), 1) if total else 0,
    }


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

def _yes_no_capability(value: str) -> str:
    v = (value or "").strip().lower()
    if not v:
        return "unknown"
    if "incapable" in v or "unsupported" in v or "not supported" in v:
        return "incapable"
    if "capable" in v or "supported" in v or "available" in v:
        return "capable"
    return v


def _kscreen_output_text() -> dict[str, dict[str, Any]]:
    """Parse `kscreen-doctor -o` text blocks keyed by output name."""
    out: dict[str, dict[str, Any]] = {}
    if not which("kscreen-doctor"):
        return out
    proc = run_cmd(["kscreen-doctor", "-o"], timeout=4.0)
    if proc.returncode != 0:
        return out
    text = _strip_ansi(proc.stdout)
    current: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.lower().startswith("output:"):
            parts = line.split(":", 1)[1].split()
            name = parts[1] if len(parts) > 1 else (parts[0] if parts else "")
            current = {"name": name}
            if name:
                out[name] = current
        elif current is not None and ":" in line:
            key, val = line.split(":", 1)
            current[key.strip().lower()] = val.strip()
        elif current is not None and line in ("enabled", "connected", "disabled", "disconnected"):
            current[line] = True
    return out


def get_display_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "available": False,
        "name": "",
        "width": 0,
        "height": 0,
        "refresh_hz": 0.0,
        "max_refresh_hz": 0.0,
        "width_mode": 0,
        "mode_name": "",
        "vrr": "unknown",
        "hdr": "unknown",
        "adaptive_sync": "unknown",
        "vrr_capable": False,
        "vrr_enabled": False,
        "hdr_capable": False,
        "hdr_enabled": False,
        "outputs": [],
        "source": "",
    }
    if not which("kscreen-doctor"):
        info["source"] = "kscreen-doctor not found"
        return info
    proc = run_cmd(["kscreen-doctor", "-j"], timeout=4.0)
    if proc.returncode != 0:
        info["source"] = f"kscreen-doctor failed: {proc.stderr.strip()[:120]}"
        return info
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        info["source"] = "kscreen-doctor returned invalid JSON"
        return info
    outputs = data.get("outputs") if isinstance(data, dict) else None
    if not isinstance(outputs, list) or not outputs:
        info["source"] = "No outputs reported by KScreen"
        return info
    text_info = _kscreen_output_text()

    parsed: list[dict[str, Any]] = []
    for o in outputs:
        if not isinstance(o, dict):
            continue
        name = str(o.get("name") or "")
        connected = bool(o.get("connected", False))
        enabled = bool(o.get("enabled", False))
        modes = o.get("modes") if isinstance(o.get("modes"), list) else []
        cur_id = str(o.get("currentModeId") or "")
        cur_mode = next((m for m in modes if isinstance(m, dict) and str(m.get("id")) == cur_id), None)
        if cur_mode is None and modes:
            cur_mode = modes[0]
        width = int((cur_mode or {}).get("size", {}).get("width", 0) or 0)
        height = int((cur_mode or {}).get("size", {}).get("height", 0) or 0)
        refresh = float((cur_mode or {}).get("refreshRate", 0.0) or 0.0)
        # Highest refresh among modes with the same resolution as the current one,
        # falling back to the highest refresh of any mode.
        same_res = [
            float(m.get("refreshRate", 0.0) or 0.0)
            for m in modes
            if isinstance(m, dict)
            and int(m.get("size", {}).get("width", 0) or 0) == width
            and int(m.get("size", {}).get("height", 0) or 0) == height
        ]
        all_ref = [float(m.get("refreshRate", 0.0) or 0.0) for m in modes if isinstance(m, dict)]
        max_ref = max(same_res or all_ref or [refresh] or [0.0])
        t = text_info.get(name, {})
        vrr = _yes_no_capability(str(t.get("vrr", "")))
        hdr = _yes_no_capability(str(t.get("hdr", "")))
        adaptive = _yes_no_capability(str(t.get("adaptive sync", "")))
        parsed.append({
            "name": name,
            "connected": connected,
            "enabled": enabled,
            "width": width,
            "height": height,
            "refresh_hz": round(refresh, 2),
            "max_refresh_hz": round(max_ref, 2),
            "mode_name": str((cur_mode or {}).get("name", "")),
            "priority": int(o.get("priority", 99) or 99),
            "scale": o.get("scale", 1),
            "vrr": vrr,
            "hdr": hdr,
            "adaptive_sync": adaptive,
        })
    info["outputs"] = parsed
    active = [p for p in parsed if p["enabled"] and p["connected"]]
    if not active:
        active = [p for p in parsed if p["connected"]] or parsed
    active.sort(key=lambda p: (p["priority"], 0 if p["enabled"] else 1))
    main = active[0]
    info.update({
        "available": True,
        "name": main["name"],
        "width": main["width"],
        "height": main["height"],
        "refresh_hz": main["refresh_hz"],
        "max_refresh_hz": main["max_refresh_hz"],
        "mode_name": main["mode_name"],
        "vrr": main["vrr"],
        "hdr": main["hdr"],
        "adaptive_sync": main["adaptive_sync"],
        "vrr_capable": main["vrr"] == "capable",
        "vrr_enabled": main["vrr"] in ("automatic", "always", "enabled", "on") or main["adaptive_sync"] in ("automatic", "always", "enabled", "on"),
        "hdr_capable": main["hdr"] == "capable",
        "hdr_enabled": main["hdr"] in ("automatic", "always", "enabled", "on"),
        "source": "kscreen-doctor",
    })
    return info


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

def _first_line(args: list[str], timeout: float = 3.0) -> str:
    proc = run_cmd(args, timeout=timeout)
    if proc.returncode != 0:
        return ""
    for line in proc.stdout.splitlines():
        if line.strip():
            return line.strip()
    return ""


def get_session_info() -> dict[str, Any]:
    session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if not session_type:
        session_type = "wayland" if os.environ.get("WAYLAND_DISPLAY") else ("x11" if os.environ.get("DISPLAY") else "unknown")
    desktop = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or ""
    desktop_l = desktop.lower()
    desktop_label = "KDE Plasma" if "kde" in desktop_l else (desktop or "Unknown desktop")

    plasma = ""
    out = _first_line(["plasmashell", "--version"])
    m = re.search(r"(\d+(?:\.\d+)+)", out)
    if m:
        plasma = m.group(1)
    kwin = ""
    out = _first_line(["kwin_wayland", "--version"]) or _first_line(["kwin_x11", "--version"])
    m = re.search(r"(\d+(?:\.\d+)+)", out)
    if m:
        kwin = m.group(1)

    distro = ""
    for line in _read_text("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            distro = line.split("=", 1)[1].strip().strip('"')
            break
    try:
        kernel = os.uname().release
    except OSError:
        kernel = ""
    hostname = ""
    try:
        hostname = socket.gethostname()
    except OSError:
        pass

    return {
        "type": session_type,
        "desktop": desktop_label,
        "desktop_raw": desktop,
        "kde": "kde" in desktop_l or bool(plasma) or bool(kwin),
        "kde_version": plasma or kwin,
        "kwin_version": kwin,
        "distro": distro,
        "kernel": kernel,
        "hostname": hostname,
        "is_kde": "kde" in desktop_l or bool(plasma) or bool(kwin),
    }


# ---------------------------------------------------------------------------
# Warnings
# ---------------------------------------------------------------------------

def build_warnings(
    cpu: dict[str, Any],
    gpu: dict[str, Any],
    memory: dict[str, Any],
    display: dict[str, Any],
    session: dict[str, Any],
    tools_status: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []

    missing_core = [k for k in ("gamemoderun", "mangohud", "gamescope") if not tools_status[k]["available"]]
    if missing_core:
        labels = ", ".join(tools_status[k]["label"] for k in missing_core)
        warnings.append({
            "level": "warn",
            "title": f"Missing gaming tools: {labels}",
            "detail": "Launch wrappers only include tools that are installed; missing ones are skipped instead of writing broken commands.",
            "advice": tools.combined_install_hint(),
            "kind": "tools",
        })
    if not tools_status.get("steam", {}).get("available"):
        warnings.append({
            "level": "warn",
            "title": "Steam launcher not found on PATH",
            "detail": "Steam games were detected from their manifests, but the Launch button falls back to xdg-open steam:// links.",
            "advice": tools.TOOL_DEFS["steam"]["hint"],
            "kind": "steam",
        })

    if display.get("available"):
        if display.get("vrr") == "incapable":
            warnings.append({
                "level": "info",
                "title": f"VRR is not supported on {display.get('name') or 'this display'}",
                "detail": "The panel or connector reports VRR as incapable, so Adaptive Sync flags are left out of generated launch options.",
                "advice": "No action needed on this display. VRR-specific options will be skipped automatically.",
                "kind": "vrr_incapable",
            })
        elif display.get("vrr") == "capable" and not display.get("vrr_enabled"):
            warnings.append({
                "level": "warn",
                "title": "VRR is supported but not enabled",
                "detail": "Adaptive Sync is available on this display yet currently off, so frame pacing falls back to fixed refresh.",
                "advice": "Enable Adaptive Sync / VRR in System Settings → Display & Monitor (or run: kscreen-doctor output.<name>.vrr automatic).",
                "kind": "vrr_disabled",
            })

        cur = float(display.get("refresh_hz") or 0)
        max_ref = float(display.get("max_refresh_hz") or 0)
        if max_ref and cur and cur + 0.5 < max_ref:
            warnings.append({
                "level": "warn",
                "title": f"Refresh rate is below the panel maximum ({cur:.0f} Hz of {max_ref:.0f} Hz)",
                "detail": "You are not running the display at its highest available refresh rate for this resolution.",
                "advice": f"Switch to the {max_ref:.0f} Hz mode in System Settings → Display & Monitor, or run: kscreen-doctor output.{display.get('name', '')}.mode.{display.get('width')}x{display.get('height')}@{max_ref:.0f}",
                "kind": "refresh",
            })
        if display.get("hdr") == "capable" and not display.get("hdr_enabled"):
            warnings.append({
                "level": "info",
                "title": "HDR is supported but disabled",
                "detail": "The Cinematic preset can request HDR in gamescope only when HDR is enabled in KDE.",
                "advice": "Enable HDR in System Settings → Display & Monitor if you want HDR output.",
                "kind": "hdr_disabled",
            })

    if not session.get("is_kde"):
        warnings.append({
            "level": "info",
            "title": "KDE Plasma session not detected",
            "detail": "KWin effect and screen-lock controls rely on KDE D-Bus services and will be reported as unavailable.",
            "advice": "Tweaks that need KDE are disabled automatically; launch-option wrapping still works.",
            "kind": "kde",
        })

    if memory.get("ram_gib") and memory["ram_gib"] < 8:
        warnings.append({
            "level": "info",
            "title": f"{memory['ram_gib']} GiB of RAM limits headroom",
            "detail": "With shared-memory graphics, background apps compete with games for RAM.",
            "advice": "Close browsers and Electron apps before launching; consider a small swap/zram setup.",
            "kind": "ram",
        })
    if "i5-6200U" in cpu.get("model", "") or cpu.get("physical", 99) <= 2:
        warnings.append({
            "level": "info",
            "title": "Dual-core CPU detected",
            "detail": "CPU-heavy titles will be limited by two physical cores; frame-time spikes are more likely.",
            "advice": "Use the Competitive preset and keep the performance CPU governor + GameMode enabled while playing.",
            "kind": "cpu",
        })
    if gpu.get("vendor") == "intel" and gpu.get("driver") == "i915":
        warnings.append({
            "level": "info",
            "title": "Intel i915 driver with shared system memory",
            "detail": "The GPU uses system RAM; 1080p gaming will be limited on older Skylake-era graphics.",
            "advice": "Run games at 1280×720 or lower with gamescope FSR scaling for the best frame rates.",
            "kind": "gpu",
        })
    if not tools_status.get("nvidia-smi", {}).get("available") and gpu.get("vendor") == "nvidia":
        warnings.append({
            "level": "warn",
            "title": "NVIDIA GPU without nvidia-smi",
            "detail": "GPU load and temperature cannot be read for the Live Monitor.",
            "advice": tools.TOOL_DEFS["nvidia-smi"]["hint"],
            "kind": "nvidia_smi",
        })
    return warnings


def get_system_info() -> dict[str, Any]:
    tools_status = tools.tool_status()
    cpu = get_cpu_info()
    gpu = get_gpu_info(tools_status)
    memory = get_memory_info()
    display = get_display_info()
    session = get_session_info()
    warnings = build_warnings(cpu, gpu, memory, display, session, tools_status)
    return {
        "cpu": cpu,
        "gpu": gpu,
        "memory": memory,
        "display": display,
        "session": session,
        "tools": tools_status,
        "warnings": warnings,
        "install_hint": tools.combined_install_hint(),
    }
