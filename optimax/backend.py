"""Qt-facing backend: detection state, optimizer, system page, Proton, monitor."""

from __future__ import annotations

import json
import subprocess
import threading
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot, QUrl
from PySide6.QtGui import QDesktopServices

from . import __version__, paths
from .detect import detect_all, detect_running
from .models import Game
from .monitor import Monitor
from .optimizer import PRESET_DEFS, PRESET_ORDER, Optimizer, record_apply
from .proton import (
    ShaderManager,
    ge_install_hint,
    latest_ge_proton,
    list_protons,
    list_shader_caches,
)
from .system_info import get_system_info
from .tweaks import TweaksManager
from .util import load_json, save_json

TWEAK_NAMES = ("cpu_governor", "kde_effects", "inhibit")
TWEAK_LABELS = {
    "cpu_governor": "Performance CPU governor",
    "kde_effects": "KDE visual effects disabled",
    "inhibit": "Screen lock & sleep inhibited",
}


class AppBackend(QObject):
    # --- signals exposed to QML ---
    gamesChanged = Signal()
    runningGamesChanged = Signal()
    launchersChanged = Signal()
    detectionErrorsChanged = Signal()
    settingsChanged = Signal()
    presetApplied = Signal(str, str)
    systemInfoChanged = Signal()
    tweakStatesChanged = Signal()
    protonsChanged = Signal()
    shaderCachesChanged = Signal()
    geLatestChanged = Signal()
    monitorDataChanged = Signal()
    presetsChanged = Signal()
    toast = Signal(str, str)  # message, kind (info|success|warning|error)
    pageRequested = Signal(str)
    _geChecked = Signal(str)  # internal: JSON payload from worker thread

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._games_raw: list[Game] = []
        self._games: list[dict[str, Any]] = []
        self._launchers: dict[str, Any] = {}
        self._detection_errors: list[str] = []
        self._running_games: list[dict[str, Any]] = []
        self._had_running = False

        self._settings: dict[str, Any] = load_json(paths.settings_path(), {}) or {}
        if not isinstance(self._settings, dict):
            self._settings = {}
        for key in ("game_presets", "game_originals", "game_extra_opts"):
            if not isinstance(self._settings.get(key), dict):
                self._settings[key] = {}

        self._optimizer = Optimizer()
        self._tweaks = TweaksManager()
        self._shaders = ShaderManager()
        self._system_info: dict[str, Any] = {}
        self._tweak_states: dict[str, Any] = {}
        self._protons: list[dict[str, Any]] = []
        self._shader_caches: dict[str, Any] = {"entries": [], "total": 0, "total_text": "0 B"}
        self._ge_latest: dict[str, Any] = {"status": "idle"}
        self._monitor: Monitor | None = None
        self._monitor_data: dict[str, Any] = {}
        self._monitor_active = False
        self._shutting_down = False

        self._geChecked.connect(self._on_ge_checked)

        self._running_timer = QTimer(self)
        self._running_timer.setInterval(2000)
        self._running_timer.timeout.connect(self.refreshRunning)
        self._running_timer.start()

        self._monitor_timer = QTimer(self)
        self._monitor_timer.setInterval(1000)
        self._monitor_timer.timeout.connect(self._monitor_tick)

        self.refreshSystem()
        self.refreshGames()
        self.refreshProtons()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    def _get_games(self) -> list[dict[str, Any]]:
        return self._games

    games = Property("QVariantList", _get_games, notify=gamesChanged)

    def _get_running_games(self) -> list[dict[str, Any]]:
        return self._running_games

    runningGames = Property("QVariantList", _get_running_games, notify=runningGamesChanged)

    def _get_launchers(self) -> dict[str, Any]:
        return self._launchers

    launchers = Property("QVariantMap", _get_launchers, notify=launchersChanged)

    def _get_detection_errors(self) -> list[str]:
        return self._detection_errors

    detectionErrors = Property("QVariantList", _get_detection_errors, notify=detectionErrorsChanged)

    def _get_settings(self) -> dict[str, Any]:
        return self._settings

    settings = Property("QVariantMap", _get_settings, notify=settingsChanged)

    def _get_version(self) -> str:
        return __version__

    version = Property(str, _get_version, constant=True)

    def _get_system_info(self) -> dict[str, Any]:
        return self._system_info

    systemInfo = Property("QVariantMap", _get_system_info, notify=systemInfoChanged)

    def _get_tweak_states(self) -> dict[str, Any]:
        return self._tweak_states

    tweakStates = Property("QVariantMap", _get_tweak_states, notify=tweakStatesChanged)

    def _get_protons(self) -> list[dict[str, Any]]:
        return self._protons

    protons = Property("QVariantList", _get_protons, notify=protonsChanged)

    def _get_shader_caches(self) -> list[dict[str, Any]]:
        return self._shader_caches.get("entries", [])

    shaderCaches = Property("QVariantList", _get_shader_caches, notify=shaderCachesChanged)

    def _get_shader_total(self) -> str:
        return str(self._shader_caches.get("total_text", "0 B"))

    shaderTotal = Property(str, _get_shader_total, notify=shaderCachesChanged)

    def _get_shader_backups(self) -> list[dict[str, Any]]:
        return self._shaders.backups()

    shaderBackups = Property("QVariantList", _get_shader_backups, notify=shaderCachesChanged)

    def _get_ge_latest(self) -> dict[str, Any]:
        return self._ge_latest

    geLatest = Property("QVariantMap", _get_ge_latest, notify=geLatestChanged)

    def _get_monitor_data(self) -> dict[str, Any]:
        return self._monitor_data

    monitorData = Property("QVariantMap", _get_monitor_data, notify=monitorDataChanged)

    def _get_monitor_active(self) -> bool:
        return self._monitor_active

    monitorActive = Property(bool, _get_monitor_active, notify=monitorDataChanged)

    # ------------------------------------------------------------------
    # Settings helpers
    # ------------------------------------------------------------------
    def _save_settings(self) -> None:
        try:
            save_json(paths.settings_path(), self._settings)
        except OSError as exc:
            self.toast.emit(f"Could not save settings: {exc}", "error")
        self.settingsChanged.emit()

    def _games_by_id(self) -> dict[str, Game]:
        return {g.id: g for g in self._games_raw}

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------
    def _publish_games(self) -> None:
        presets = self._settings.get("game_presets", {})
        extra_opts = self._settings.get("game_extra_opts", {})
        running_ids = {r["game_id"] for r in self._running_games}
        out: list[dict[str, Any]] = []
        for g in self._games_raw:
            d = g.public()
            pid = presets.get(g.id, "") if isinstance(presets, dict) else ""
            pid = pid if isinstance(pid, str) else ""
            d["preset"] = pid
            d["preset_name"] = PRESET_DEFS.get(pid, {}).get("name", "")
            ex = extra_opts.get(g.id, "") if isinstance(extra_opts, dict) else ""
            d["extra_opts"] = ex if isinstance(ex, str) else ""
            d["running"] = g.id in running_ids
            out.append(d)
        self._games = out
        self.gamesChanged.emit()
        self.presetsChanged.emit()

    @Slot()
    def refreshGames(self) -> None:
        result = detect_all()
        self._games_raw = result.get("games", [])
        self._launchers = result.get("launchers", {})
        new_errors = result.get("errors", [])
        changed_errors = new_errors != self._detection_errors
        self._detection_errors = new_errors
        self.launchersChanged.emit()
        if changed_errors:
            self.detectionErrorsChanged.emit()
        self._publish_games()
        self.refreshRunning()

    @Slot()
    def refreshRunning(self) -> None:
        try:
            running = detect_running(self._games_raw)
        except Exception:
            running = []
        if running == self._running_games:
            return
        self._running_games = running
        running_by_id = {r["game_id"]: r for r in running}
        for d in self._games:
            d["running"] = d["id"] in running_by_id
        self.runningGamesChanged.emit()
        self.gamesChanged.emit()
        if running:
            self._had_running = True
        elif self._had_running:
            self._had_running = False
            self._release_preset_tweaks()

    # ------------------------------------------------------------------
    # Launch
    # ------------------------------------------------------------------
    @Slot(str)
    def launchGame(self, game_id: str) -> None:
        game = self._games_by_id().get(game_id)
        if game is None:
            self.toast.emit("Game not found. Refresh the library and try again.", "error")
            return
        if not game.installed:
            self.toast.emit(f"{game.name} is in your {game.launcher_label} library but is not installed.", "warning")
            return
        if any(r["game_id"] == game_id for r in self._running_games):
            self.toast.emit(f"{game.name} is already running.", "info")
            return
        cmd = list(game.launch_cmd or [])
        if not cmd:
            self.toast.emit(f"No launch command is available for {game.name}.", "error")
            return
        if not game.launchable and game.launcher != "desktop":
            self.toast.emit(f"{game.launcher_label} launcher was not found on PATH.", "error")
            return
        try:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        except OSError as exc:
            self.toast.emit(f"Could not launch {game.name}: {exc}", "error")
            return
        self.toast.emit(f"Launching {game.name}…", "success")
        QTimer.singleShot(2500, self.refreshRunning)

    # ------------------------------------------------------------------
    # Optimizer / presets
    # ------------------------------------------------------------------
    def _tools_status(self) -> dict[str, Any]:
        tools_map = self._system_info.get("tools") if isinstance(self._system_info, dict) else None
        return tools_map if isinstance(tools_map, dict) else {}

    def _display_info(self) -> dict[str, Any]:
        disp = self._system_info.get("display") if isinstance(self._system_info, dict) else None
        return disp if isinstance(disp, dict) else {}

    @Slot(result="QVariantList")
    def presetDefs(self) -> list[dict[str, Any]]:
        return [
            {
                "id": pid,
                "name": PRESET_DEFS[pid]["name"],
                "tagline": PRESET_DEFS[pid]["tagline"],
                "description": PRESET_DEFS[pid]["description"],
                "bullets": list(PRESET_DEFS[pid]["bullets"]),
                "tweaks": list(PRESET_DEFS[pid]["tweaks"]),
            }
            for pid in PRESET_ORDER
        ]

    @Slot(str, str, result="QVariantMap")
    def previewPreset(self, game_id: str, preset_id: str) -> dict[str, Any]:
        game = self._games_by_id().get(game_id)
        if game is None:
            return {"ok": False, "reason": "Game not found."}
        if preset_id != "original" and preset_id not in PRESET_DEFS:
            preset_id = "balanced"
        extra = ""
        if isinstance(self._settings.get("game_extra_opts"), dict):
            raw_extra = self._settings["game_extra_opts"].get(game_id, "")
            extra = raw_extra if isinstance(raw_extra, str) else ""
        tweak_previews: list[dict[str, Any]] = []
        if preset_id != "original":
            for name in PRESET_DEFS[preset_id]["tweaks"]:
                pv = self._tweaks.preview(name, True)
                pv["apply"] = True
                tweak_previews.append(pv)
        return self._optimizer.preview(
            game,
            preset_id,
            settings=self._settings,
            tools_status=self._tools_status(),
            display=self._display_info(),
            extra_opts=extra,
            tweaks_preview=tweak_previews,
        )

    @Slot(str, result="QVariantMap")
    def applyPreset(self, token: str) -> dict[str, Any]:
        pending = self._optimizer.get_token(token)
        tweak_names: list[str] = []
        if pending is not None:
            for tp in pending.get("tweaks_preview", []):
                if tp.get("apply") and tp.get("available", True) and not tp.get("already"):
                    tweak_names.append(tp["name"])
        result = self._optimizer.redeem(token)
        if not result.get("ok"):
            return result
        record_apply(self._settings, result)
        self._save_settings()
        self._publish_games()
        self.refreshRunning()
        tweak_results: list[dict[str, Any]] = []
        if result.get("preset_id") != "original":
            for name in tweak_names:
                tr = self._tweaks.apply(name, True, source="preset")
                tr["name"] = name
                tweak_results.append(tr)
            if tweak_results:
                self._reload_system()
        result["tweaks_applied"] = tweak_results
        if result.get("preset_id") != "original":
            self.presetApplied.emit(result["game_id"], result["preset_name"])
        return result

    @Slot(str, str)
    def setGameExtraOptions(self, game_id: str, text: str) -> None:
        if not isinstance(self._settings.get("game_extra_opts"), dict):
            self._settings["game_extra_opts"] = {}
        cleaned = " ".join((text or "").split())
        if cleaned:
            self._settings["game_extra_opts"][game_id] = cleaned
        else:
            self._settings["game_extra_opts"].pop(game_id, None)
        self._publish_games()
        self._save_settings()

    @Slot(str, result=str)
    def gameExtraOptions(self, game_id: str) -> str:
        opts = self._settings.get("game_extra_opts")
        if isinstance(opts, dict):
            v = opts.get(game_id, "")
            return v if isinstance(v, str) else ""
        return ""

    @Slot(str, str)
    def pushToast(self, message: str, kind: str = "info") -> None:
        self.toast.emit(message, kind)

    # ------------------------------------------------------------------
    # System + tweaks
    # ------------------------------------------------------------------
    def _tweak_available(self, name: str) -> bool:
        tools_map = self._tools_status()
        if name == "cpu_governor":
            cpu = self._system_info.get("cpu") if isinstance(self._system_info, dict) else None
            return bool(cpu and cpu.get("can_performance"))
        if name == "kde_effects":
            session = self._system_info.get("session") if isinstance(self._system_info, dict) else {}
            return bool(tools_map.get("qdbus6", {}).get("available")) and bool((session or {}).get("is_kde"))
        if name == "inhibit":
            session = self._system_info.get("session") if isinstance(self._system_info, dict) else {}
            has_tool = bool(
                tools_map.get("qdbus6", {}).get("available")
                or tools_map.get("systemd-inhibit", {}).get("available")
            )
            return has_tool and bool((session or {}).get("is_kde", False))
        return False

    def _publish_tweaks(self) -> None:
        states = self._tweaks.active_map()
        for name in TWEAK_NAMES:
            states[name]["label"] = TWEAK_LABELS[name]
            states[name]["available"] = self._tweak_available(name)
        self._tweak_states = states
        self.tweakStatesChanged.emit()

    def _reload_system(self) -> None:
        self._system_info = get_system_info()
        self.systemInfoChanged.emit()
        self._publish_tweaks()

    @Slot(result="QVariantMap")
    def refreshSystem(self) -> dict[str, Any]:
        self._reload_system()
        return self._system_info

    @Slot(str, bool, result="QVariantMap")
    def previewTweak(self, name: str, enable: bool) -> dict[str, Any]:
        return self._tweaks.preview(name, enable)

    @Slot(str, bool, result="QVariantMap")
    def applyTweak(self, name: str, enable: bool) -> dict[str, Any]:
        result = self._tweaks.apply(name, bool(enable), source="manual")
        # Governor / availability can change; refresh the read-only system view too.
        self._reload_system()
        result["states"] = self._tweak_states
        return result

    def _release_preset_tweaks(self) -> None:
        results = self._tweaks.release_preset_tweaks()
        if not results:
            return
        self._reload_system()
        for r in results:
            self.toast.emit(
                f"{TWEAK_LABELS.get(r.get('name', ''), r.get('name', ''))}: {r.get('message', '')}",
                "info" if r.get("ok") else "warning",
            )

    # ------------------------------------------------------------------
    # Proton + shaders
    # ------------------------------------------------------------------
    @Slot()
    def refreshProtons(self) -> None:
        try:
            self._protons = list_protons()
        except Exception:
            self._protons = []
        self.protonsChanged.emit()
        names = {g.app_id: g.name for g in self._games_raw if g.launcher == "steam"}
        try:
            self._shader_caches = list_shader_caches(names)
        except Exception:
            self._shader_caches = {"entries": [], "total": 0, "total_text": "0 B"}
        self.shaderCachesChanged.emit()

    @Slot()
    def checkGeProton(self) -> None:
        if self._ge_latest.get("status") == "loading":
            return
        self._ge_latest = {"status": "loading"}
        self.geLatestChanged.emit()

        def worker() -> None:
            try:
                payload = json.dumps(latest_ge_proton())
            except Exception as exc:  # pragma: no cover - defensive
                payload = json.dumps({"ok": False, "error": str(exc)})
            self._geChecked.emit(payload)

        threading.Thread(target=worker, daemon=True, name="optimax-ge-proton-check").start()

    def _on_ge_checked(self, payload: str) -> None:
        try:
            res = json.loads(payload)
        except ValueError:
            res = {"ok": False, "error": "Invalid response"}
        if not res.get("ok"):
            self._ge_latest = {
                "status": "error",
                "error": str(res.get("error") or "Unknown error"),
                "releases_url": res.get("releases_url", "https://github.com/GloriousEggroll/proton-ge-custom/releases"),
            }
            self.geLatestChanged.emit()
            return
        tag = str(res.get("tag") or "")
        installed_tags = []
        for p in self._protons:
            if p.get("kind") == "GE-Proton":
                installed_tags.append(str(p.get("display_name") or p.get("name") or ""))
        latest_low = tag.lower()
        installed_match = any(latest_low and latest_low in t.lower() for t in installed_tags)
        self._ge_latest = {
            "status": "ok",
            "tag": tag,
            "name": res.get("name", tag),
            "url": res.get("url", ""),
            "published_at": res.get("published_at", ""),
            "releases_url": res.get("releases_url", ""),
            "checked_at": res.get("checked_at", 0),
            "installed": installed_match,
            "update_available": not installed_match,
            "installed_tags": installed_tags,
            "install_hint": ge_install_hint(tag) if not installed_match else "",
        }
        self.geLatestChanged.emit()

    def _shader_entry(self, appid: str) -> dict[str, Any] | None:
        for e in self._shader_caches.get("entries", []):
            if str(e.get("appid")) == str(appid):
                return e
        return None

    @Slot(str, result="QVariantMap")
    def previewShaderClear(self, appid: str) -> dict[str, Any]:
        entry = self._shader_entry(appid)
        if entry is None:
            return {"ok": False, "message": "Shader cache entry not found. Refresh first."}
        preview = self._shaders.preview_clear(str(entry["appid"]), str(entry["name"]), str(entry["path"]), int(entry["size"]))
        preview["ok"] = True
        return preview

    @Slot(str, result="QVariantMap")
    def applyShaderClear(self, token: str) -> dict[str, Any]:
        result = self._shaders.apply_clear(token)
        if result.get("ok"):
            names = {g.app_id: g.name for g in self._games_raw if g.launcher == "steam"}
            self._shader_caches = list_shader_caches(names)
            self.shaderCachesChanged.emit()
        return result

    @Slot(str, result="QVariantMap")
    def previewShaderRestore(self, backup_id: str) -> dict[str, Any]:
        preview = self._shaders.preview_restore(backup_id)
        if preview.get("token"):
            preview.setdefault("ok", True)
        return preview

    @Slot(str, result="QVariantMap")
    def applyShaderRestore(self, token: str) -> dict[str, Any]:
        result = self._shaders.apply_restore(token)
        if result.get("ok"):
            names = {g.app_id: g.name for g in self._games_raw if g.launcher == "steam"}
            self._shader_caches = list_shader_caches(names)
            self.shaderCachesChanged.emit()
        return result

    @Slot(result=list)
    def presetOrder(self) -> list[str]:
        return list(PRESET_ORDER)

    # ------------------------------------------------------------------
    # Live monitor
    # ------------------------------------------------------------------
    @Slot(bool)
    def setMonitorActive(self, active: bool) -> None:
        if active:
            if self._monitor is None:
                self._monitor = Monitor(self._system_info.get("gpu"))
            if not self._monitor_active:
                self._monitor_active = True
                self._monitor_tick()
                self._monitor_timer.start()
                self.monitorDataChanged.emit()
        else:
            if self._monitor_active:
                self._monitor_active = False
                self._monitor_timer.stop()
                self.monitorDataChanged.emit()

    def _monitor_tick(self) -> None:
        if self._monitor is None:
            return
        try:
            self._monitor_data = self._monitor.sample()
        except Exception as exc:  # keep the UI alive even if a sampler fails
            self._monitor_data = {"error": str(exc), "history": {}}
        self.monitorDataChanged.emit()

    # ------------------------------------------------------------------
    # Misc helpers exposed to QML
    # ------------------------------------------------------------------
    @Slot(str, result=bool)
    def openPath(self, path: str) -> bool:
        if not path:
            return False
        return QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str, result=bool)
    def openUrl(self, url: str) -> bool:
        if not url.startswith(("http://", "https://")):
            return False
        return QDesktopServices.openUrl(QUrl(url))

    @Slot(result=str)
    def dataDir(self) -> str:
        return str(paths.data_dir())

    @Slot(str)
    def copyToClipboard(self, text: str) -> None:
        try:
            from PySide6.QtGui import QGuiApplication

            cb = QGuiApplication.clipboard()
            if cb is not None:
                cb.setText(text or "")
                self.toast.emit("Copied to clipboard.", "info")
        except Exception:
            pass

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self._running_timer.stop()
        self._monitor_timer.stop()
        try:
            self._tweaks.restore_all()
        except Exception:
            pass
