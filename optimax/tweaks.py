"""Reversible session tweaks: CPU governor, KWin visual effects, screen-lock inhibit.

Every change is described in a preview first and every change is restored on
toggle-off, when the game exits (for preset-applied tweaks) and on app exit.
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

from . import paths, tools
from .util import load_json, run_cmd, save_json, which

# Effects that are part of normal window-management behaviour and should never
# be unloaded. Everything else reported by KWin as active is treated as a
# visual effect.
_KEEP_EFFECTS = {
    "kscreen",
    "screenshot",
    "colorpicker",
    "outline",
    "zoom",
    "magnifier",
    "lookingglass",
    "windowview",
    "overview",
    "grid",
    "desktopgrid",
    "presentwindows",
    "slide",
    "slidingpopups",
}

_QDBUS_TIMEOUT = 4.0


def _cpu_governor_paths() -> list[Path]:
    return sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_governor"))


def _read_governors() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for p in _cpu_governor_paths():
        try:
            out.append((str(p), p.read_text(encoding="utf-8").strip()))
        except OSError:
            continue
    return out


def _pkexec_script(script: str) -> list[str]:
    # The script is passed as one argument so pkexec runs /bin/sh with it.
    return ["pkexec", "/bin/sh", "-c", script]


def _governor_script(targets: list[tuple[str, str]]) -> str:
    parts = ["for p in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do true; done"]
    if not targets:
        return "true"
    vals = {v for _, v in targets}
    single = next(iter(vals)) if len(vals) == 1 else None
    if single is not None:
        return f'for p in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo "{single}" > "$p"; done'
    lines = []
    for path, value in targets:
        lines.append(f'echo "{value}" > {shlex.quote(path)}')
    return "; ".join(lines)


class TweaksManager:
    def __init__(self) -> None:
        self._state: dict[str, Any] = {}
        self._inhibit_proc: subprocess.Popen[bytes] | None = None
        self._load_state()

    # ------------------------------------------------------------------
    # State persistence
    # ------------------------------------------------------------------
    def _load_state(self) -> None:
        raw = load_json(paths.state_path(), {})
        self._state = raw if isinstance(raw, dict) else {}
        for key in ("cpu_governor", "kde_effects", "inhibit"):
            if not isinstance(self._state.get(key), dict):
                self._state[key] = {"active": False}

    def _save_state(self) -> None:
        try:
            save_json(paths.state_path(), self._state)
        except OSError:
            pass

    def _entry(self, name: str) -> dict[str, Any]:
        return self._state.setdefault(name, {"active": False})

    def is_active(self, name: str) -> bool:
        return bool(self._entry(name).get("active"))

    def active_map(self) -> dict[str, dict[str, Any]]:
        return {
            name: {
                "active": bool(self._entry(name).get("active")),
                "source": self._entry(name).get("source", ""),
            }
            for name in ("cpu_governor", "kde_effects", "inhibit")
        }

    def summary(self) -> dict[str, bool]:
        return {name: self.is_active(name) for name in ("cpu_governor", "kde_effects", "inhibit")}

    # ------------------------------------------------------------------
    # KWin D-Bus helpers
    # ------------------------------------------------------------------
    def _qdbus(self, service: str, path: str, iface: str, method: str, *args: str) -> tuple[int, str, str]:
        exe = which("qdbus6") or which("qdbus")
        if not exe:
            return 127, "", "qdbus6 not found"
        # qdbus expects "interface.method" as a single argument.
        proc = run_cmd([exe, service, path, f"{iface}.{method}", *args], timeout=_QDBUS_TIMEOUT)
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()

    def _kwin_active_effects(self) -> tuple[bool, list[str], str]:
        rc, out, err = self._qdbus("org.kde.KWin", "/Effects", "org.kde.kwin.Effects", "activeEffects")
        if rc != 0:
            return False, [], err or "KWin Effects service unavailable"
        effects = [line.strip() for line in out.splitlines() if line.strip()]
        return True, effects, ""

    def _screensaver_inhibit(self) -> int | None:
        rc, out, _err = self._qdbus(
            "org.kde.KWin", "/ScreenSaver", "org.freedesktop.ScreenSaver", "Inhibit",
            "Optimax", "Gaming session",
        )
        if rc != 0:
            return None
        try:
            return int(out.splitlines()[0].strip())
        except (ValueError, IndexError):
            return None

    def _screensaver_uninhibit(self, cookie: int | None) -> bool:
        if cookie is None:
            return False
        rc, _out, _err = self._qdbus(
            "org.kde.KWin", "/ScreenSaver", "org.freedesktop.ScreenSaver", "UnInhibit", str(int(cookie))
        )
        return rc == 0

    # ------------------------------------------------------------------
    # Previews
    # ------------------------------------------------------------------
    def preview(self, name: str, enabled: bool) -> dict[str, Any]:
        if name == "cpu_governor":
            return self._preview_governor(enabled)
        if name == "kde_effects":
            return self._preview_effects(enabled)
        if name == "inhibit":
            return self._preview_inhibit(enabled)
        return {
            "name": name, "title": name, "enabled": enabled, "available": False,
            "steps": [], "command_text": "", "warning": "Unknown tweak.",
        }

    def _preview_governor(self, enabled: bool) -> dict[str, Any]:
        base = {
            "name": "cpu_governor",
            "title": "Performance CPU governor",
            "enabled": enabled,
            "available": True,
            "steps": [],
            "command_text": "",
            "warning": "",
            "needs_auth": True,
        }
        govs = _read_governors()
        if not govs:
            base.update(available=False, warning="cpufreq scaling governors are not exposed by this kernel.")
            return base
        available_vals: list[str] = []
        avail_path = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors")
        try:
            available_vals = avail_path.read_text(encoding="utf-8").split()
        except OSError:
            pass
        current_vals = [v for _, v in govs]
        if enabled:
            if "performance" not in available_vals and "performance" not in current_vals:
                base.update(available=False, warning="The 'performance' governor is not offered by this CPU driver.")
                return base
            if all(v == "performance" for v in current_vals):
                base.update(already=True, warning="")
                base["steps"] = [{"label": "Current governor", "detail": "All CPUs already use 'performance'."}]
                base["command_text"] = "(no change needed)"
                return base
            script = _governor_script([(p, "performance") for p, _ in govs])
            cmd = _pkexec_script(script)
            base["steps"] = [
                {"label": "Current governors", "detail": ", ".join(sorted(set(current_vals)))},
                {"label": "Target governor", "detail": "performance (all CPUs)"},
                {"label": "Saved for restore", "detail": ", ".join(current_vals)},
                {"label": "Privilege", "detail": "pkexec asks for administrator approval through polkit."},
            ]
            base["command_text"] = " ".join(shlex.quote(c) for c in cmd)
            return base
        # disabling
        if not self.is_active("cpu_governor"):
            base["steps"] = [{"label": "State", "detail": "Performance governor was not activated by Optimax."}]
            base["warning"] = "Nothing to restore."
            base["already"] = True
            return base
        original = self._entry("cpu_governor").get("original") or []
        if not original:
            original = [("", v) for v, _ in govs]  # fallback: just use current list order
            original = [(p, "powersave") for p, _ in govs]
        pairs: list[tuple[str, str]] = []
        for i, (path, value) in enumerate(govs):
            orig = original[i] if i < len(original) else "powersave"
            pairs.append((path, orig if isinstance(orig, str) else str(orig)))
        script = _governor_script(pairs)
        cmd = _pkexec_script(script)
        base["steps"] = [
            {"label": "Current governors", "detail": ", ".join(sorted(set(current_vals)))},
            {"label": "Restore to", "detail": ", ".join(pairs[i][1] for i in range(len(pairs)))},
            {"label": "Privilege", "detail": "pkexec asks for administrator approval through polkit."},
        ]
        base["command_text"] = " ".join(shlex.quote(c) for c in cmd)
        return base

    def _preview_effects(self, enabled: bool) -> dict[str, Any]:
        base = {
            "name": "kde_effects",
            "title": "Disable KDE visual effects while gaming",
            "enabled": enabled,
            "available": True,
            "steps": [],
            "command_text": "",
            "warning": "",
            "needs_auth": False,
        }
        ok, effects, err = self._kwin_active_effects()
        if not ok:
            base.update(available=False, warning=f"KWin effects D-Bus service is not reachable: {err}")
            return base
        removables = [e for e in effects if e not in _KEEP_EFFECTS]
        if enabled:
            if not removables:
                base["already"] = True
                base["steps"] = [{"label": "Active effects", "detail": "No visual effects are currently active."}]
                base["command_text"] = "(no change needed)"
                return base
            base["steps"] = [
                {"label": "Active effects", "detail": ", ".join(effects)},
                {"label": "Unload", "detail": ", ".join(removables)},
                {"label": "Note", "detail": "KWin 6 on Wayland cannot turn compositing off; unloading visual effect plugins is the supported alternative and is reversed on restore."},
            ]
            base["command_text"] = "\n".join(
                f"qdbus6 org.kde.KWin /Effects org.kde.kwin.Effects.unloadEffect {e}" for e in removables
            )
            return base
        removed = self._entry("kde_effects").get("removed") or []
        if not removed:
            base.update(already=True, warning="No effects were unloaded by Optimax.")
            base["steps"] = [{"label": "State", "detail": "Nothing to reload."}]
            base["command_text"] = "(no change needed)"
            return base
        to_load = [e for e in removed if e not in effects]
        base["steps"] = [
            {"label": "Reload effects", "detail": ", ".join(to_load) or "(already loaded)"},
            {"label": "Active effects now", "detail": ", ".join(effects) or "(none)"},
        ]
        base["command_text"] = "\n".join(
            f"qdbus6 org.kde.KWin /Effects org.kde.kwin.Effects.loadEffect {e}" for e in to_load
        ) or "(no change needed)"
        return base

    def _preview_inhibit(self, enabled: bool) -> dict[str, Any]:
        base = {
            "name": "inhibit",
            "title": "Prevent screen lock and idle sleep",
            "enabled": enabled,
            "available": True,
            "steps": [],
            "command_text": "",
            "warning": "",
            "needs_auth": False,
        }
        status = tools.tool_status()
        have_screensaver = status["qdbus6"]["available"] and status["qdbus6"]["available"]
        has_systemd_inhibit = status["systemd-inhibit"]["available"]
        if not enabled:
            entry = self._entry("inhibit")
            base["steps"] = [
                {"label": "KDE ScreenSaver cookie", "detail": str(entry.get("cookie")) if entry.get("cookie") is not None else "(none)"},
                {"label": "systemd-inhibit process", "detail": str(entry.get("pid")) if entry.get("pid") else "(none)"},
                {"label": "Effect", "detail": "Release all inhibitors so screen locking and idle sleep return to normal."},
            ]
            base["command_text"] = (
                f"qdbus6 org.kde.KWin /ScreenSaver org.freedesktop.ScreenSaver.UnInhibit {entry.get('cookie')}"
                if entry.get("cookie") is not None else "(no D-Bus cookie to release)"
            )
            if not self.is_active("inhibit") and entry.get("cookie") is None and not entry.get("pid"):
                base["already"] = True
                base["warning"] = "No inhibitor is active."
            return base
        if not have_screensaver and not has_systemd_inhibit:
            base.update(available=False, warning="Neither qdbus6 (KDE ScreenSaver) nor systemd-inhibit is available.")
            return base
        steps = []
        cmd_lines = []
        if have_screensaver:
            steps.append({"label": "KDE ScreenSaver", "detail": "Inhibit(‘Optimax’, ‘Gaming session’) via org.kde.KWin /ScreenSaver"})
            cmd_lines.append('qdbus6 org.kde.KWin /ScreenSaver org.freedesktop.ScreenSaver.Inhibit "Optimax" "Gaming session"')
        if has_systemd_inhibit:
            steps.append({"label": "systemd-logind", "detail": "Block idle, sleep and lid-switch handling while a game is running."})
            cmd_lines.append(
                "systemd-inhibit --what=idle:sleep:handle-lid-switch --who=\"Optimax\" --why=\"Gaming session\" --mode=block sleep infinity"
            )
        if self.is_active("inhibit"):
            base["already"] = True
        steps.append({"label": "Restore", "detail": "Inhibitors are released on toggle-off, when the game exits and when Optimax closes."})
        base["steps"] = steps
        base["command_text"] = "\n".join(cmd_lines)
        return base

    # ------------------------------------------------------------------
    # Apply
    # ------------------------------------------------------------------
    def apply(self, name: str, enabled: bool, *, source: str = "manual") -> dict[str, Any]:
        if name == "cpu_governor":
            return self._apply_governor(enabled, source)
        if name == "kde_effects":
            return self._apply_effects(enabled, source)
        if name == "inhibit":
            return self._apply_inhibit(enabled, source)
        return {"ok": False, "message": f"Unknown tweak {name}"}

    def _apply_governor(self, enabled: bool, source: str) -> dict[str, Any]:
        preview = self._preview_governor(enabled)
        if not preview["available"]:
            return {"ok": False, "message": preview["warning"]}
        if preview.get("already"):
            return {"ok": True, "message": "CPU governor already in the requested state.", "noop": True}
        if not which("pkexec"):
            return {"ok": False, "message": "pkexec is not installed, so the CPU governor cannot be changed."}
        govs = _read_governors()
        if enabled:
            original = [v for _, v in govs]
            exe = _pkexec_script(_governor_script([(p, "performance") for p, _ in govs]))
            proc = run_cmd(exe, timeout=180.0)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "pkexec failed").strip().splitlines()
                return {"ok": False, "message": "CPU governor was not changed: " + (detail[-1] if detail else "authentication failed or cancelled")}
            now = [v for _, v in _read_governors()]
            if any(v != "performance" for v in now):
                return {"ok": False, "message": f"Governor change did not stick (current: {', '.join(sorted(set(now)))})."}
            entry = self._entry("cpu_governor")
            entry.update({"active": True, "original": original, "source": source, "changed_at": int(time.time())})
            self._save_state()
            return {"ok": True, "message": "CPU governor switched to performance on all CPUs.", "state": self.summary()}
        entry = self._entry("cpu_governor")
        original = entry.get("original") or []
        pairs: list[tuple[str, str]] = []
        for i, (path, _value) in enumerate(govs):
            orig = original[i] if i < len(original) else "powersave"
            pairs.append((path, orig))
        exe = _pkexec_script(_governor_script(pairs))
        proc = run_cmd(exe, timeout=180.0)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "pkexec failed").strip().splitlines()
            return {"ok": False, "message": "Could not restore the CPU governor: " + (detail[-1] if detail else "unknown error")}
        now = [v for _, v in _read_governors()]
        entry.update({"active": False, "original": [], "source": ""})
        self._save_state()
        return {"ok": True, "message": f"CPU governor restored ({', '.join(sorted(set(now))) or 'unknown'}).", "state": self.summary()}

    def _apply_effects(self, enabled: bool, source: str) -> dict[str, Any]:
        preview = self._preview_effects(enabled)
        if not preview["available"]:
            return {"ok": False, "message": preview["warning"]}
        if preview.get("already"):
            if enabled:
                return {"ok": True, "message": "No visual effects are active.", "noop": True}
            entry = self._entry("kde_effects")
            entry.update({"active": False, "removed": [], "source": ""})
            self._save_state()
            return {"ok": True, "message": "No unloaded effects needed reloading.", "noop": True}
        if enabled:
            ok, effects, err = self._kwin_active_effects()
            if not ok:
                return {"ok": False, "message": f"KWin effects unavailable: {err}"}
            removed: list[str] = []
            failed: list[str] = []
            for effect in effects:
                if effect in _KEEP_EFFECTS:
                    continue
                rc, out, _err = self._qdbus(
                    "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", "unloadEffect", effect
                )
                # qdbus exits 0 and prints "true"/"false" for bool returns
                if rc == 0 and out.strip().lower() not in ("false", "0"):
                    removed.append(effect)
                else:
                    failed.append(effect)
            if not removed:
                return {"ok": False, "message": "KWin did not unload any effect" + (f" (failed: {', '.join(failed)})" if failed else ".")}
            entry = self._entry("kde_effects")
            entry.update({"active": True, "removed": removed, "source": source, "changed_at": int(time.time())})
            self._save_state()
            msg = f"Unloaded {len(removed)} visual effect{'s' if len(removed) != 1 else ''}: {', '.join(removed)}."
            if failed:
                msg += f" Could not unload: {', '.join(failed)}."
            return {"ok": True, "message": msg, "state": self.summary()}
        entry = self._entry("kde_effects")
        removed = list(entry.get("removed") or [])
        failed = []
        reloaded = []
        for effect in removed:
            rc, out, _err = self._qdbus(
                "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", "loadEffect", effect
            )
            if rc == 0 and out.strip().lower() not in ("false", "0"):
                reloaded.append(effect)
            else:
                failed.append(effect)
        entry.update({"active": bool(failed), "removed": failed, "source": source if failed else ""})
        self._save_state()
        if failed:
            return {"ok": False, "message": f"Reloaded {len(reloaded)} effects, but failed to reload: {', '.join(failed)}."}
        return {"ok": True, "message": f"Reloaded visual effects: {', '.join(reloaded) or 'none'}.", "state": self.summary()}

    def _apply_inhibit(self, enabled: bool, source: str) -> dict[str, Any]:
        preview = self._preview_inhibit(enabled)
        if enabled and not preview["available"]:
            return {"ok": False, "message": preview["warning"]}
        entry = self._entry("inhibit")
        if enabled:
            if entry.get("active"):
                return {"ok": True, "message": "Screen lock / sleep is already inhibited.", "noop": True}
            cookie = None
            if which("qdbus6") or which("qdbus"):
                cookie = self._screensaver_inhibit()
            pid = None
            if which("systemd-inhibit"):
                try:
                    proc = subprocess.Popen(
                        [
                            "systemd-inhibit",
                            "--what=idle:sleep:handle-lid-switch",
                            "--who=Optimax",
                            "--why=Gaming session",
                            "--mode=block",
                            "sleep", "infinity",
                        ],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                        close_fds=True,
                    )
                    # Give it a moment to register; if it exits immediately it failed.
                    time.sleep(0.15)
                    if proc.poll() is None:
                        self._inhibit_proc = proc
                        pid = proc.pid
                except OSError:
                    pid = None
            if cookie is None and pid is None:
                return {"ok": False, "message": "Could not acquire any inhibitor (KDE ScreenSaver D-Bus and systemd-inhibit both failed)."}
            entry.update({
                "active": True, "cookie": cookie, "pid": pid, "source": source, "changed_at": int(time.time())
            })
            self._save_state()
            parts = []
            if cookie is not None:
                parts.append(f"KDE ScreenSaver cookie {cookie}")
            if pid is not None:
                parts.append(f"systemd-inhibit pid {pid}")
            return {"ok": True, "message": "Screen lock and idle sleep inhibited (" + ", ".join(parts) + ").", "state": self.summary()}
        # disable
        cookie = entry.get("cookie")
        freed = []
        if cookie is not None and self._screensaver_uninhibit(int(cookie)):
            freed.append("KDE ScreenSaver inhibitor")
        pid = entry.get("pid")
        if pid:
            self._terminate_pid(int(pid))
            freed.append("systemd-inhibit")
        if self._inhibit_proc is not None:
            try:
                if self._inhibit_proc.poll() is None:
                    self._inhibit_proc.terminate()
            except OSError:
                pass
            self._inhibit_proc = None
        entry.update({"active": False, "cookie": None, "pid": None, "source": ""})
        self._save_state()
        return {"ok": True, "message": "Inhibitors released" + (f" ({', '.join(freed)})" if freed else "") + ".", "state": self.summary()}

    @staticmethod
    def _terminate_pid(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return
        deadline = time.time() + 1.5
        while time.time() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                return
            time.sleep(0.05)
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Bulk restore
    # ------------------------------------------------------------------
    def restore(self, name: str) -> dict[str, Any]:
        return self.apply(name, False, source="manual")

    def release_preset_tweaks(self) -> list[dict[str, Any]]:
        """Restore tweaks that were activated automatically by a preset."""
        results = []
        for name in ("inhibit", "kde_effects", "cpu_governor"):
            entry = self._entry(name)
            if entry.get("active") and entry.get("source") == "preset":
                res = self.apply(name, False, source="manual")
                res["name"] = name
                results.append(res)
        return results

    def restore_all(self) -> list[dict[str, Any]]:
        results = []
        for name in ("inhibit", "kde_effects", "cpu_governor"):
            if self.is_active(name):
                res = self.apply(name, False, source="manual")
                res["name"] = name
                results.append(res)
        return results
