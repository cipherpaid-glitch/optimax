"""Live monitor: MangoHud CSV log parsing and system sampler smoke tests."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_TMP = Path(tempfile.mkdtemp(prefix="optimax-monitor-"))


class MonitorTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = {k: os.environ.get(k) for k in ("HOME", "OPTIMAX_DATA_DIR")}
        os.environ["HOME"] = str(_TMP / "home")
        os.environ["OPTIMAX_DATA_DIR"] = str(_TMP / "data")
        self.logdir = _TMP / "logs"
        shutil.rmtree(self.logdir, ignore_errors=True)
        self.logdir.mkdir(parents=True)

    def tearDown(self) -> None:
        for k, v in self._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_mangohud_csv_follows_appends_and_ignores_partial_lines(self) -> None:
        from optimax import monitor as mon

        log = self.logdir / "Game_2026-12-31_10-00-00.csv"
        log.write_text(
            "os,cpu,gpu,ram,kernel\n"
            "Arch,Intel,Intel,4GB,7.4\n"
            "fps,frametime,cpu_load,gpu_load\n"
            "60.5,16.2,20,50\n"
            "59.8,16.7,25,55\n",
            encoding="utf-8",
        )
        watcher = mon.MangoHudLogWatcher()
        with mock.patch("optimax.monitor.mangohud_log_dirs", return_value=[self.logdir]):
            r = watcher.sample()
            self.assertTrue(r["available"])
            self.assertEqual(r["fps"], 59.8)
            self.assertEqual(r["frametime_ms"], 16.7)
            self.assertEqual(r["gpu_load"], 55.0)
            self.assertEqual(r["cpu_load"], 25.0)
            self.assertFalse(r["stale"])

            # Partial trailing line (no newline yet) must not be consumed.
            with open(log, "a", encoding="utf-8") as fh:
                fh.write("61.9,16.0,30,6")
            r2 = watcher.sample()
            self.assertEqual(r2["fps"], 59.8)
            with open(log, "a", encoding="utf-8") as fh:
                fh.write("0\n")
            r3 = watcher.sample()
            self.assertEqual(r3["fps"], 61.9)
            self.assertEqual(r3["frametime_ms"], 16.0)
            self.assertEqual(r3["gpu_load"], 60.0)

    def test_mangohud_missing_log_is_honest(self) -> None:
        from optimax import monitor as mon

        watcher = mon.MangoHudLogWatcher()
        with mock.patch("optimax.monitor.mangohud_log_dirs", return_value=[self.logdir]):
            r = watcher.sample()
            self.assertFalse(r["available"])
            self.assertIsNone(r["fps"])
            self.assertIn("No MangoHud CSV log", r["message"])

    def test_mangohud_detects_stale_log(self) -> None:
        from optimax import monitor as mon

        log = self.logdir / "Game.csv"
        log.write_text("fps,frametime\n60,16.6\n", encoding="utf-8")
        old = 1_000_000.0
        os.utime(log, (old, old))
        watcher = mon.MangoHudLogWatcher()
        with mock.patch("optimax.monitor.mangohud_log_dirs", return_value=[self.logdir]):
            r = watcher.sample()
            self.assertTrue(r["available"])
            self.assertTrue(r["stale"])
            self.assertIn("not updating", r["message"])

    def test_monitor_sample_shape_and_history(self) -> None:
        from optimax.monitor import Monitor

        m = Monitor({"vendor": "intel", "driver": "i915"})
        d1 = m.sample()
        d2 = m.sample()
        self.assertIn("ts", d2)
        for section in ("cpu", "gpu", "memory", "mangohud", "history"):
            self.assertIn(section, d2)
        for key in ("cpu", "gpu", "ram", "fps"):
            self.assertEqual(len(d2["history"][key]), 2)
        self.assertGreater(d2["memory"]["total"], 0)
        self.assertIsNotNone(d2["cpu"]["freq_mhz"])
        self.assertIn(d1["gpu"]["vendor"], ("intel", "unknown"))


if __name__ == "__main__":
    unittest.main()
