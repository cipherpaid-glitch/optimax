"""Backend integration tests against a fake HOME (no real configs touched)."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

_APP = QGuiApplication.instance() or QGuiApplication([])
_TMP = Path(tempfile.mkdtemp(prefix="optimax-backend-"))

TOOLS_ALL = {
    "gamemoderun": {"available": True, "path": "/usr/bin/gamemoderun"},
    "mangohud": {"available": True, "path": "/usr/bin/mangohud"},
    "gamescope": {"available": True, "path": "/usr/bin/gamescope"},
}
DISPLAY = {
    "available": True, "name": "DP-1", "width": 2560, "height": 1440,
    "refresh_hz": 144.0, "max_refresh_hz": 144.0,
    "vrr_capable": False, "vrr_enabled": False, "hdr_capable": False, "hdr_enabled": False,
}


class FakeTweaks:
    """In-memory stand-in so backend tests never touch KWin/pkexec/systemd."""

    def __init__(self) -> None:
        self.active: set[str] = set()
        self.calls: list[tuple[str, bool, str]] = []
        self.released = 0
        self.restored_all = 0

    def preview(self, name: str, enabled: bool) -> dict:
        return {
            "name": name, "title": name, "enabled": enabled, "available": True,
            "steps": [{"label": "Fake step", "detail": "nothing real"}],
            "command_text": "echo fake", "warning": "",
        }

    def apply(self, name: str, enabled: bool, *, source: str = "manual") -> dict:
        self.calls.append((name, enabled, source))
        if enabled:
            self.active.add(name)
        else:
            self.active.discard(name)
        return {"ok": True, "message": "fake applied" if enabled else "fake restored", "noop": False}

    def active_map(self) -> dict:
        return {
            n: {"active": n in self.active, "source": "preset" if n in self.active else ""}
            for n in ("cpu_governor", "kde_effects", "inhibit")
        }

    def release_preset_tweaks(self) -> list:
        self.released += 1
        return []

    def restore_all(self) -> list:
        self.restored_all += 1
        return []


class BackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = {k: os.environ.get(k) for k in ("HOME", "OPTIMAX_DATA_DIR")}
        self.home = _TMP / "home"
        self.data = _TMP / "data"
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.rmtree(self.data, ignore_errors=True)
        os.environ["HOME"] = str(self.home)
        os.environ["OPTIMAX_DATA_DIR"] = str(self.data)

        self.steam = self.home / ".local" / "share" / "Steam"
        self.steamapps = self.steam / "steamapps"
        (self.steamapps / "common").mkdir(parents=True)
        (self.steamapps / "libraryfolders.vdf").write_text(
            '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % self.steam,
            encoding="utf-8",
        )
        (self.steamapps / "appmanifest_100.acf").write_text(
            '"AppState"\n{\n\t"appid"\t\t"100"\n\t"name"\t\t"Test Game"\n\t"StateFlags"\t\t"4"\n'
            '\t"installdir"\t\t"Test Game"\n\t"SizeOnDisk"\t\t"1073741824"\n'
            '\t"LastPlayed"\t\t"1790000000"\n}\n',
            encoding="utf-8",
        )
        (self.steamapps / "common" / "Test Game").mkdir()
        self.localconfig = self.steam / "userdata" / "123" / "config" / "localconfig.vdf"
        self.localconfig.parent.mkdir(parents=True)
        self.localconfig.write_text(
            '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
            '\t\t\t\t"apps"\n\t\t\t\t{\n\t\t\t\t\t"100"\n\t\t\t\t\t{\n'
            '\t\t\t\t\t\t"LaunchOptions"\t\t"-novid -fullscreen"\n'
            "\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n",
            encoding="utf-8",
        )

        from optimax.backend import AppBackend

        self.backend = AppBackend()
        self.fake_tweaks = FakeTweaks()
        self.backend._tweaks = self.fake_tweaks
        self.backend._tools_status = lambda: TOOLS_ALL  # type: ignore[method-assign]
        self.backend._display_info = lambda: DISPLAY  # type: ignore[method-assign]

    def tearDown(self) -> None:
        try:
            self.backend.shutdown()
        except Exception:
            pass
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_detects_games_and_exposes_preset_defs(self) -> None:
        games = self.backend.games
        self.assertEqual(len(games), 1)
        g = games[0]
        self.assertEqual(g["id"], "steam:100")
        self.assertEqual(g["name"], "Test Game")
        self.assertTrue(g["installed"])
        self.assertEqual(g["preset"], "")
        self.assertEqual([p["id"] for p in self.backend.presetDefs()], ["competitive", "balanced", "cinematic"])

    def test_preview_apply_and_revert_preset(self) -> None:
        self.backend.setGameExtraOptions("steam:100", "-F fsr")
        self.assertEqual(self.backend.gameExtraOptions("steam:100"), "-F fsr")

        pv = self.backend.previewPreset("steam:100", "competitive")
        self.assertTrue(pv["ok"], pv)
        self.assertTrue(pv["supported"])
        self.assertEqual(pv["preset_id"], "competitive")
        self.assertIn("gamemoderun", pv["after"])
        self.assertIn("mangohud", pv["after"])
        self.assertIn("-F fsr", pv["after"])
        self.assertEqual({t["name"] for t in pv["tweaks"]}, {"cpu_governor", "kde_effects", "inhibit"})
        # Previewing must never modify the real config file.
        self.assertIn('"LaunchOptions"\t\t"-novid -fullscreen"', self.localconfig.read_text())

        res = self.backend.applyPreset(pv["token"])
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["changed"])
        self.assertTrue(res["wrote"])
        text = self.localconfig.read_text()
        self.assertIn("gamemoderun", text)
        self.assertIn("%command%", text)
        self.assertNotIn('"-novid -fullscreen"', text)
        # Backup exists under the Optimax data dir.
        self.assertTrue(res["backup"])
        self.assertTrue(Path(res["backup"]).is_file())
        self.assertIn(str(self.data), res["backup"])
        # Totals persisted, preset shows up on the game, backups preserved.
        settings = self.backend.settings
        self.assertEqual(settings["game_presets"]["steam:100"], "competitive")
        self.assertEqual(settings["game_originals"]["steam:100"]["original"]["launch_options"], "-novid -fullscreen")
        games = {g["id"]: g for g in self.backend.games}
        self.assertEqual(games["steam:100"]["preset"], "competitive")
        self.assertEqual(games["steam:100"]["preset_name"], "Competitive")
        # Fake tweaks were applied with preset source flag.
        names = {r["name"] for r in res["tweaks_applied"]}
        self.assertEqual(names, {"cpu_governor", "kde_effects", "inhibit"})
        self.assertTrue(all(c[2] == "preset" for c in self.fake_tweaks.calls))
        self.assertTrue((self.data / "settings.json").is_file())

        # Re-applying the same preset needs no file rewrite (token flow still works).
        pv_same = self.backend.previewPreset("steam:100", "competitive")
        self.assertFalse(pv_same["changed"])

        # Revert restores the exact original launch options.
        rev = self.backend.previewPreset("steam:100", "original")
        self.assertTrue(rev["ok"])
        self.assertEqual(rev["preset_id"], "original")
        self.assertEqual(rev["after"], "-novid -fullscreen")
        rres = self.backend.applyPreset(rev["token"])
        self.assertTrue(rres["ok"], rres)
        self.assertTrue(rres["changed"])
        self.assertIn('"LaunchOptions"\t\t"-novid -fullscreen"', self.localconfig.read_text())
        self.assertNotIn("gamemoderun", self.localconfig.read_text())
        self.assertNotIn("steam:100", self.backend.settings["game_presets"])
        self.assertNotIn("steam:100", self.backend.settings["game_originals"])
        self.assertEqual({g["id"]: g for g in self.backend.games}["steam:100"]["preset"], "")

    def test_missing_tools_skips_wrapper_and_reports_install_hint(self) -> None:
        self.backend._tools_status = lambda: {  # type: ignore[method-assign]
            "gamemoderun": {"available": False, "path": ""},
            "mangohud": {"available": False, "path": ""},
            "gamescope": {"available": False, "path": ""},
        }
        pv = self.backend.previewPreset("steam:100", "balanced")
        self.assertTrue(pv["ok"])
        self.assertFalse(pv["changed"])
        self.assertEqual(sorted(s["tool"] for s in pv["skipped"]), ["gamemoderun", "gamescope", "mangohud"])
        self.assertIn("sudo pacman", pv["install_hint"])
        res = self.backend.applyPreset(pv["token"])
        self.assertTrue(res["ok"], res)
        self.assertFalse(res["wrote"])
        self.assertIn('"LaunchOptions"\t\t"-novid -fullscreen"', self.localconfig.read_text())
        # Preset is still recorded so the library reflects the choice.
        self.assertEqual(self.backend.settings["game_presets"]["steam:100"], "balanced")

    def test_preset_tweaks_released_when_last_game_exits(self) -> None:
        self.backend._had_running = True
        self.backend._running_games = [{"game_id": "steam:100"}]
        with mock.patch("optimax.backend.detect_running", return_value=[]):
            self.backend.refreshRunning()
        self.assertEqual(self.fake_tweaks.released, 1)
        self.assertEqual(self.backend.runningGames, [])
        self.backend.shutdown()
        self.assertEqual(self.fake_tweaks.restored_all, 1)

    def test_shader_cache_backend_clear_and_restore(self) -> None:
        cache = self.steamapps / "shadercache" / "100"
        cache.mkdir(parents=True)
        (cache / "a.cache").write_bytes(b"z" * 512)
        self.backend.refreshProtons()
        entries = self.backend.shaderCaches
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["name"], "Test Game")
        self.assertEqual(entries[0]["size"], 512)
        self.assertEqual(self.backend.shaderTotal, "512 B")

        pv = self.backend.previewShaderClear("100")
        self.assertTrue(pv["ok"])
        with mock.patch("optimax.proton.steam_running", return_value=False):
            res = self.backend.applyShaderClear(pv["token"])
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.backend.shaderCaches, [])
        backups = self.backend.shaderBackups
        self.assertEqual(len(backups), 1)
        self.assertTrue(backups[0]["available"])
        self.assertFalse(cache.exists())

        rpv = self.backend.previewShaderRestore(backups[0]["id"])
        self.assertTrue(rpv["ok"])
        self.assertEqual(rpv.get("blocked"), "")
        with mock.patch("optimax.proton.steam_running", return_value=False):
            rres = self.backend.applyShaderRestore(rpv["token"])
        self.assertTrue(rres["ok"], rres)
        self.assertTrue((cache / "a.cache").is_file())
        self.assertEqual(len(self.backend.shaderCaches), 1)
        self.assertFalse(self.backend.shaderBackups[0]["available"])

    def test_ge_proton_check_runs_in_background_and_maps_result(self) -> None:
        import time

        payload = {
            "ok": True, "tag": "GE-Proton99-99", "name": "GE-Proton99-99 Released",
            "url": "https://example.invalid/release", "releases_url": "https://example.invalid/releases",
            "checked_at": 123,
        }
        with mock.patch("optimax.backend.latest_ge_proton", return_value=payload) as fn:
            self.backend.checkGeProton()
            deadline = time.time() + 3.0
            while self.backend.geLatest.get("status") == "loading" and time.time() < deadline:
                _APP.processEvents()
                time.sleep(0.01)
            fn.assert_called_once()
        ge = self.backend.geLatest
        self.assertEqual(ge.get("status"), "ok", ge)
        self.assertEqual(ge.get("tag"), "GE-Proton99-99")
        self.assertFalse(ge.get("installed"))
        self.assertTrue(ge.get("update_available"))
        self.assertIn("GE-Proton99-99", ge.get("install_hint", ""))
        # Unknown/error result maps to an error state, not a crash.
        self.backend._on_ge_checked('{"ok": false, "error": "offline"}')
        self.assertEqual(self.backend.geLatest.get("status"), "error")
        self.assertIn("offline", self.backend.geLatest.get("error", ""))

    def test_tweak_flow_manual_source(self) -> None:
        pv = self.backend.previewTweak("inhibit", True)
        self.assertEqual(pv["name"], "inhibit")
        res = self.backend.applyTweak("inhibit", True)
        self.assertTrue(res["ok"], res)
        self.assertIn("inhibit", res["states"])
        self.assertEqual(self.fake_tweaks.calls[-1], ("inhibit", True, "manual"))
        res2 = self.backend.applyTweak("inhibit", False)
        self.assertTrue(res2["ok"])
        self.assertEqual(self.fake_tweaks.calls[-1], ("inhibit", False, "manual"))


if __name__ == "__main__":
    unittest.main()
