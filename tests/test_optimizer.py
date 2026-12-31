"""Fixture-based tests for preview/apply/revert across all supported launchers."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="optimax-tests-"))
os.environ["HOME"] = str(_TMP / "home")
os.environ["OPTIMAX_DATA_DIR"] = str(_TMP / "data")
(_TMP / "home").mkdir(parents=True, exist_ok=True)

from optimax import paths  # noqa: E402
from optimax.models import Game  # noqa: E402
from optimax.optimizer import (  # noqa: E402
    Optimizer,
    compute_plan_options,
    record_apply,
)
from optimax.util import load_json, save_json, vdf_get, vdf_get_str, vdf_parse  # noqa: E402

TOOLS_ALL = {
    "gamemoderun": {"available": True, "path": "/usr/bin/gamemoderun"},
    "mangohud": {"available": True, "path": "/usr/bin/mangohud"},
    "gamescope": {"available": True, "path": "/usr/bin/gamescope"},
    "steam": {"available": True, "path": "/usr/bin/steam"},
    "lutris": {"available": True, "path": "/usr/bin/lutris"},
    "heroic": {"available": True, "path": "/usr/bin/heroic"},
    "bottles": {"available": False, "path": ""},
}
TOOLS_NONE = {
    "gamemoderun": {"available": False, "path": ""},
    "mangohud": {"available": False, "path": ""},
    "gamescope": {"available": False, "path": ""},
    "steam": {"available": True, "path": "/usr/bin/steam"},
    "lutris": {"available": False, "path": ""},
    "heroic": {"available": False, "path": ""},
    "bottles": {"available": False, "path": ""},
}
DISPLAY = {
    "available": True, "name": "DP-1", "width": 2560, "height": 1440,
    "refresh_hz": 143.99, "max_refresh_hz": 144.0,
    "vrr_capable": False, "vrr_enabled": False, "hdr_capable": False, "hdr_enabled": False,
}
DISPLAY_VRR_HDR = dict(DISPLAY, vrr_capable=True, vrr_enabled=True, hdr_capable=True, hdr_enabled=True)


def _steam_fixture() -> Game:
    root = _TMP / "home" / ".local" / "share" / "Steam"
    cfg = root / "userdata" / "123" / "config" / "localconfig.vdf"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
        '\t\t\t\t"apps"\n\t\t\t\t{\n\t\t\t\t\t"100"\n\t\t\t\t\t{\n'
        '\t\t\t\t\t\t"LaunchOptions"\t\t"-novid -fullscreen"\n\t\t\t\t\t}\n\t\t\t\t}\n'
        "\t\t\t}\n\t\t}\n\t}\n}\n",
        encoding="utf-8",
    )
    return Game(
        id="steam:100", launcher="steam", launcher_label="Steam", name="Test Game",
        app_id="100", config_path=str(cfg), launch_options="-novid -fullscreen",
    )


class OptimizerTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(paths.data_dir(), ignore_errors=True)
        self.opt = Optimizer()
        self.settings: dict = {}

    def test_compute_plan_wrapper_order_and_flags(self) -> None:
        opts = compute_plan_options("competitive", TOOLS_ALL, DISPLAY)
        self.assertTrue(opts["has_wrapper"])
        self.assertEqual(
            opts["prefix"].split(" ", 1)[1],
            "gamemoderun gamescope -W 2560 -H 1440 -r 144 -f -- mangohud",
        )
        self.assertTrue(opts["mangohud_env"].startswith("MANGOHUD_CONFIG=read_cfg,output_folder="))
        self.assertIn("autostart_log=1", opts["mangohud_env"])
        self.assertNotIn("--adaptive-sync", opts["gamescope_opts"])
        self.assertNotIn("--hdr-enabled", opts["gamescope_opts"])

        opts = compute_plan_options("cinematic", TOOLS_ALL, DISPLAY_VRR_HDR)
        self.assertIn("--adaptive-sync", opts["gamescope_opts"])
        self.assertIn("--hdr-enabled", opts["gamescope_opts"])
        self.assertEqual(opts["steam_command"].split()[-1], "%command%")

        opts = compute_plan_options("balanced", TOOLS_ALL, DISPLAY_VRR_HDR)
        self.assertNotIn("--adaptive-sync", opts["gamescope_opts"])
        self.assertNotIn("--hdr-enabled", opts["gamescope_opts"])

        # Missing tools are skipped, never emitted.
        opts = compute_plan_options("balanced", TOOLS_NONE, DISPLAY)
        self.assertFalse(opts["has_wrapper"])
        self.assertEqual(opts["steam_command"], "")
        self.assertEqual({s["tool"] for s in opts["skipped"]}, {"gamemoderun", "mangohud", "gamescope"})

        partial = dict(TOOLS_NONE)
        partial["gamemoderun"] = {"available": True, "path": "/x"}
        opts = compute_plan_options("balanced", partial, DISPLAY)
        self.assertEqual(opts["steam_command"], "gamemoderun %command%")
        self.assertEqual([s["tool"] for s in opts["skipped"]], ["mangohud", "gamescope"])

    def test_steam_apply_verify_and_revert(self) -> None:
        game = _steam_fixture()
        cfg = Path(game.config_path)
        original_text = cfg.read_text()

        preview = self.opt.preview(game, "balanced", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        self.assertTrue(preview["supported"])
        self.assertTrue(preview["changed"])
        self.assertEqual(preview["before"], "-novid -fullscreen")
        self.assertTrue(preview["after"].endswith("gamemoderun gamescope -W 2560 -H 1440 -r 144 -f -- mangohud %command%"))
        # Preview must not touch the file.
        self.assertEqual(cfg.read_text(), original_text)

        result = self.opt.redeem(preview["token"])
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["wrote"])
        self.assertTrue(Path(result["backup"]).is_file())
        self.assertEqual(Path(result["backup"]).read_text(), original_text)
        record_apply(self.settings, result)

        tree = vdf_parse(cfg.read_text())
        new_val = vdf_get_str(vdf_get(tree, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "100"), "LaunchOptions")
        self.assertEqual(new_val, preview["after"])
        self.assertEqual(self.settings["game_presets"]["steam:100"], "balanced")
        # Unrelated entries survive.
        self.assertIn('"Steam"', cfg.read_text())
        # Token is single-use.
        self.assertFalse(self.opt.redeem(preview["token"])["ok"])

        # Revert restores the original launch options exactly.
        revert = self.opt.preview(game, "original", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        self.assertTrue(revert["changed"])
        res2 = self.opt.redeem(revert["token"])
        self.assertTrue(res2["ok"], res2)
        record_apply(self.settings, res2)
        tree = vdf_parse(cfg.read_text())
        self.assertEqual(vdf_get_str(vdf_get(tree, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "100"), "LaunchOptions"), "-novid -fullscreen")
        self.assertNotIn("steam:100", self.settings["game_presets"])
        self.assertNotIn("steam:100", self.settings["game_originals"])

    def test_steam_stale_token_rejected(self) -> None:
        game = _steam_fixture()
        cfg = Path(game.config_path)
        preview = self.opt.preview(game, "competitive", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        cfg.write_text(cfg.read_text() + "\n", encoding="utf-8")
        res = self.opt.redeem(preview["token"])
        self.assertFalse(res["ok"])
        self.assertIn("changed", res["message"].lower())

    def test_steam_no_tools_leaves_file_untouched(self) -> None:
        game = _steam_fixture()
        cfg = Path(game.config_path)
        before = cfg.read_text()
        preview = self.opt.preview(game, "balanced", settings=self.settings, tools_status=TOOLS_NONE, display=DISPLAY)
        self.assertTrue(preview["supported"])
        self.assertFalse(preview["changed"])
        self.assertEqual({s["tool"] for s in preview["skipped"]}, {"gamemoderun", "mangohud", "gamescope"})
        res = self.opt.redeem(preview["token"])
        self.assertTrue(res["ok"])
        self.assertFalse(res["wrote"])
        self.assertEqual(cfg.read_text(), before)
        record_apply(self.settings, res)
        self.assertEqual(self.settings["game_presets"]["steam:100"], "balanced")

    def test_desktop_apply_and_revert(self) -> None:
        apps = _TMP / "home" / ".local" / "share" / "applications"
        apps.mkdir(parents=True, exist_ok=True)
        desk = apps / "test-game.desktop"
        original = (
            "[Desktop Entry]\nType=Application\nName=Test Game\n"
            'Exec=/opt/games/test\\ game --windowed\nIcon=test\nCategories=Game;\n'
        )
        desk.write_text(original)
        game = Game(id="desktop:test-game", launcher="desktop", launcher_label="Desktop", name="Test Game",
                    app_id="test-game", desktop_path=str(desk), config_path=str(desk),
                    desktop_exec='/opt/games/test\\ game --windowed')

        preview = self.opt.preview(game, "balanced", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        self.assertTrue(preview["changed"])
        self.assertTrue(preview["after"].startswith("env MANGOHUD_CONFIG=read_cfg,output_folder="))
        self.assertTrue(preview["after"].endswith("gamemoderun gamescope -W 2560 -H 1440 -r 144 -f -- mangohud /opt/games/test\\ game --windowed"))
        res = self.opt.redeem(preview["token"])
        self.assertTrue(res["ok"], res)
        record_apply(self.settings, res)
        text = desk.read_text()
        self.assertIn("Exec=env MANGOHUD_CONFIG=", text)
        self.assertIn("X-Optimax-OriginalExec=/opt/games/test\\ game --windowed", text)
        self.assertIn("X-Optimax-Preset=balanced", text)
        self.assertIn("Name=Test Game\n", text)

        # Switching preset rewraps from the stored original Exec, not the wrapped one.
        preview2 = self.opt.preview(game, "competitive", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        self.assertEqual(preview2["after"].count("gamemoderun"), 1)
        res = self.opt.redeem(preview2["token"])
        record_apply(self.settings, res)
        self.assertEqual(desk.read_text().count("gamemoderun"), 1)

        # Revert returns to the exact original content.
        revert = self.opt.preview(game, "original", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        res = self.opt.redeem(revert["token"])
        self.assertTrue(res["ok"], res)
        record_apply(self.settings, res)
        self.assertEqual(desk.read_text(), original)

    def test_heroic_apply_and_revert(self) -> None:
        cfg = _TMP / "home" / ".config" / "heroic" / "GamesConfig" / "abc123.json"
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text('{\n  "abc123": {\n    "audio": {"volume": 50}\n  },\n  "version": "v0",\n  "explicit": true\n}\n')
        game = Game(id="heroic:legendary:abc123", launcher="heroic", launcher_label="Heroic", name="Hero Game",
                    app_id="abc123", config_path=str(cfg))

        preview = self.opt.preview(game, "cinematic", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY_VRR_HDR)
        res = self.opt.redeem(preview["token"])
        self.assertTrue(res["ok"], res)
        record_apply(self.settings, res)
        doc = json.loads(cfg.read_text())
        inner = doc["abc123"]
        self.assertTrue(inner["useGameMode"])
        self.assertTrue(inner["showMangohud"])
        self.assertTrue(inner["showFps"])
        self.assertEqual(inner["gamescope"]["windowType"], "fullscreen")
        self.assertTrue(inner["gamescope"]["enableAdaptiveSync"])
        self.assertTrue(inner["gamescope"]["enableHDR"])
        self.assertIn("-W 2560 -H 1440 -r 144 -f --adaptive-sync --hdr-enabled", inner["gamescope"]["additionalOptions"])
        self.assertEqual(inner["audio"], {"volume": 50})
        self.assertEqual(doc["version"], "v0")

        revert = self.opt.preview(game, "original", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY_VRR_HDR)
        res = self.opt.redeem(revert["token"])
        self.assertTrue(res["ok"], res)
        record_apply(self.settings, res)
        doc = json.loads(cfg.read_text())
        self.assertEqual(doc["abc123"], {"audio": {"volume": 50}})
        self.assertNotIn("useGameMode", doc["abc123"])

    def test_lutris_apply_and_revert(self) -> None:
        cfg = _TMP / "home" / ".config" / "lutris" / "games" / "test-slug-1.yml"
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text("game:\n  exe: /games/foo.exe\nsystem:\n  gamemode: false\n  mangohud: false\n  gamescope: false\n  gamescope_options: ''\nwine:\n  version: wine-ge\n")
        game = Game(id="lutris:1", launcher="lutris", launcher_label="Lutris", name="Lutris Game",
                    app_id="1", config_path=str(cfg), slug="test-slug")

        preview = self.opt.preview(game, "balanced", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        self.assertTrue(preview["changed"])
        res = self.opt.redeem(preview["token"])
        self.assertTrue(res["ok"], res)
        record_apply(self.settings, res)
        import yaml

        doc = yaml.safe_load(cfg.read_text())
        self.assertTrue(doc["system"]["gamemode"])
        self.assertTrue(doc["system"]["mangohud"])
        self.assertTrue(doc["system"]["gamescope"])
        self.assertEqual(doc["system"]["gamescope_options"], "-W 2560 -H 1440 -r 144 -f")
        self.assertEqual(doc["game"]["exe"], "/games/foo.exe")

        revert = self.opt.preview(game, "original", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        res = self.opt.redeem(revert["token"])
        self.assertTrue(res["ok"], res)
        record_apply(self.settings, res)
        doc = yaml.safe_load(cfg.read_text())
        self.assertFalse(doc["system"]["gamemode"])
        self.assertFalse(doc["system"]["mangohud"])
        self.assertFalse(doc["system"]["gamescope"])
        self.assertEqual(doc["system"]["gamescope_options"], "")

    def test_bottles_unsupported_gracefully(self) -> None:
        game = Game(id="bottles:1", launcher="bottles", launcher_label="Bottles", name="Bottle Game", app_id="1")
        preview = self.opt.preview(game, "balanced", settings=self.settings, tools_status=TOOLS_ALL, display=DISPLAY)
        self.assertFalse(preview["supported"])
        self.assertIn("Bottles", preview["reason"])
        res = self.opt.redeem(preview["token"])
        self.assertTrue(res["ok"])
        self.assertFalse(res["wrote"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
