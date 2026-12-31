"""Proton runtime listing and reversible shader-cache clear/restore tests."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_TMP = Path(tempfile.mkdtemp(prefix="optimax-proton-"))


class ProtonTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = {k: os.environ.get(k) for k in ("HOME", "OPTIMAX_DATA_DIR")}
        self.home = _TMP / "home"
        shutil.rmtree(self.home, ignore_errors=True)
        self.data = _TMP / "data"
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

    def tearDown(self) -> None:
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # ------------------------------------------------------------------
    # Proton runtimes
    # ------------------------------------------------------------------
    def test_lists_ge_and_steam_protons(self) -> None:
        from optimax.proton import list_protons

        ge = self.home / ".steam" / "root" / "compatibilitytools.d" / "GE-Proton11-20-x86_64"
        ge.mkdir(parents=True)
        (ge / "version").write_text("1798252491 GE-Proton11-20\n", encoding="utf-8")
        exp = self.steamapps / "common" / "Proton - Experimental"
        exp.mkdir(parents=True)
        (exp / "version").write_text("1797844437 experimental-11.0-20261221-x86_64\n", encoding="utf-8")
        # Unrelated folders must be ignored.
        (self.steamapps / "common" / "Some Game").mkdir()

        protons = list_protons()
        names = {p["name"]: p for p in protons}
        self.assertIn("GE-Proton11-20-x86_64", names)
        self.assertIn("Proton - Experimental", names)
        self.assertNotIn("Some Game", names)
        self.assertEqual(names["GE-Proton11-20-x86_64"]["kind"], "GE-Proton")
        self.assertEqual(names["Proton - Experimental"]["kind"], "Proton")
        # GE runs first in the sorted listing.
        self.assertEqual(protons[0]["kind"], "GE-Proton")

    def test_ge_install_hint_never_runs_anything(self) -> None:
        from optimax.proton import ge_install_hint

        hint = ge_install_hint("GE-Proton11-20")
        self.assertIn("compatibilitytools.d", hint)
        self.assertIn("GE-Proton11-20.tar.xz", hint)
        self.assertIn("never run", hint.lower())

    # ------------------------------------------------------------------
    # Shader caches
    # ------------------------------------------------------------------
    def _make_cache(self, appid: str, name: str, payload: bytes = b"shader-bytes") -> Path:
        (self.steamapps / f"appmanifest_{appid}.acf").write_text(
            '"AppState"\n{\n\t"appid"\t\t"%s"\n\t"name"\t\t"%s"\n\t"StateFlags"\t\t"4"\n}\n' % (appid, name),
            encoding="utf-8",
        )
        cache = self.steamapps / "shadercache" / appid
        (cache / "nested").mkdir(parents=True)
        (cache / "nested" / "a.cache").write_bytes(payload)
        return cache

    def test_list_shader_caches_uses_manifest_names(self) -> None:
        from optimax.proton import list_shader_caches

        self._make_cache("2281730", "Combat Master", b"x" * 2048)
        result = list_shader_caches()
        self.assertEqual(len(result["entries"]), 1)
        entry = result["entries"][0]
        self.assertEqual(entry["appid"], "2281730")
        self.assertEqual(entry["name"], "Combat Master")
        self.assertEqual(entry["size"], 2048)
        self.assertEqual(entry["files"], 1)
        self.assertEqual(result["total"], 2048)

    def test_clear_then_restore_shader_cache(self) -> None:
        from optimax.proton import ShaderManager, list_shader_caches

        cache = self._make_cache("2281730", "Combat Master")
        cache_file = cache / "nested" / "a.cache"
        mgr = ShaderManager()
        with mock.patch("optimax.proton.steam_running", return_value=False):
            entry = list_shader_caches()["entries"][0]
            pv = mgr.preview_clear(entry["appid"], entry["name"], entry["path"], entry["size"])
            self.assertEqual(pv["kind"], "clear")
            self.assertIn("Space freed", [s["label"] for s in pv["steps"]])
            res = mgr.apply_clear(pv["token"])
            self.assertTrue(res["ok"], res)
            self.assertFalse(cache.exists())
            backup_path = Path(res["backup"]["backup_path"])
            self.assertTrue((backup_path / "nested" / "a.cache").is_file())
            self.assertEqual(mgr.backups()[0]["available"], True)
            self.assertEqual(list_shader_caches()["entries"], [])

            # Preview restore and apply.
            rpv = mgr.preview_restore(res["backup"]["id"])
            self.assertEqual(rpv["kind"], "restore")
            self.assertEqual(rpv.get("blocked"), "")
            rres = mgr.apply_restore(rpv["token"])
            self.assertTrue(rres["ok"], rres)
            self.assertTrue(cache_file.is_file())
            self.assertEqual(cache_file.read_bytes(), b"shader-bytes")
            self.assertFalse(backup_path.exists())
            self.assertEqual(mgr.backups()[0]["available"], False)

    def test_clear_blocked_while_steam_running(self) -> None:
        from optimax.proton import ShaderManager

        cache = self._make_cache("1112400", "Project Torque")
        mgr = ShaderManager()
        with mock.patch("optimax.proton.steam_running", return_value=True):
            pv = mgr.preview_clear("1112400", "Project Torque", str(cache), 100)
            self.assertNotEqual(pv["warning"], "")
            res = mgr.apply_clear(pv["token"])
            self.assertFalse(res["ok"])
            self.assertIn("Steam is running", res["message"])
            self.assertTrue(cache.exists())

    def test_tokens_are_single_use(self) -> None:
        from optimax.proton import ShaderManager

        cache = self._make_cache("1112400", "Project Torque")
        mgr = ShaderManager()
        with mock.patch("optimax.proton.steam_running", return_value=False):
            pv = mgr.preview_clear("1112400", "Project Torque", str(cache), 100)
            self.assertTrue(mgr.apply_clear(pv["token"])["ok"])
            second = mgr.apply_clear(pv["token"])
            self.assertFalse(second["ok"])
            self.assertIn("expired", second["message"].lower())

    def test_refuses_to_move_non_shadercache_folder(self) -> None:
        from optimax.proton import ShaderManager

        other = self.home / "Documents"
        other.mkdir()
        (other / "a.txt").write_text("x")
        mgr = ShaderManager()
        with mock.patch("optimax.proton.steam_running", return_value=False):
            pv = mgr.preview_clear("1", "Not a cache", str(other), 1)
            res = mgr.apply_clear(pv["token"])
            self.assertFalse(res["ok"])
            self.assertTrue(other.exists())


if __name__ == "__main__":
    unittest.main()
