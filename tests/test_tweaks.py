"""Preview/tests for the reversible tweaks with a fake qdbus6 shim."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="optimax-tweaks-"))
os.environ["HOME"] = str(_TMP / "home")
os.environ["OPTIMAX_DATA_DIR"] = str(_TMP / "data")
(_TMP / "home").mkdir(parents=True, exist_ok=True)

from optimax.tweaks import TweaksManager  # noqa: E402

FAKE_QDBUS = """#!/usr/bin/env bash
# fake qdbus6 for tests; state lives in $FAKE_QDBUS_STATE
state="$FAKE_QDBUS_STATE"
touch "$state/effects"; touch "$state/calls"
args="$*"
echo "$args" >> "$state/calls"
case "$args" in
  *"activeEffects"*) cat "$state/effects" ;;
  *"unloadEffect "*) eff="${args##* }"; grep -vx "$eff" "$state/effects" > "$state/e.tmp" || true; mv "$state/e.tmp" "$state/effects"; echo true ;;
  *"loadEffect "*) eff="${args##* }"; grep -qx "$eff" "$state/effects" || echo "$eff" >> "$state/effects"; echo true ;;
  *"UnInhibit"*) rm -f "$state/cookie"; echo "" ;;
  *"Inhibit"*) [ -f "$state/cookie" ] && cat "$state/cookie" || { echo 4242 > "$state/cookie"; echo 4242; } ;;
  *) echo "unsupported" >&2; exit 1 ;;
esac
"""


class TweaksTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(_TMP / "data", ignore_errors=True)
        self.bin = _TMP / "bin"
        self.bin.mkdir(exist_ok=True)
        shim = self.bin / "qdbus6"
        shim.write_text(FAKE_QDBUS)
        shim.chmod(shim.stat().st_mode | stat.S_IXUSR)
        self.state = _TMP / "fake-state"
        shutil.rmtree(self.state, ignore_errors=True)
        self.state.mkdir()
        (self.state / "effects").write_text("fluctusglass\nblur\n")
        os.environ["FAKE_QDBUS_STATE"] = str(self.state)
        self._old_path = os.environ.get("PATH", "")
        # Put the fake qdbus6 first, but keep system tools available.
        os.environ["PATH"] = f"{self.bin}:{self._old_path}"
        self.tm = TweaksManager()

    def tearDown(self) -> None:
        os.environ["PATH"] = self._old_path
        self.tm.restore_all()

    def test_effects_toggle_roundtrip(self) -> None:
        pv = self.tm.preview("kde_effects", True)
        self.assertTrue(pv["available"])
        self.assertEqual(pv["steps"][1]["detail"], "fluctusglass, blur")
        self.assertIn("unloadEffect blur", pv["command_text"])

        res = self.tm.apply("kde_effects", True)
        self.assertTrue(res["ok"], res)
        self.assertEqual((self.state / "effects").read_text().split(), [])
        calls = (self.state / "calls").read_text()
        self.assertIn("unloadEffect fluctusglass", calls)
        self.assertIn("unloadEffect blur", calls)

        # Already active: preview for enable reports nothing to change.
        self.assertTrue(self.tm.preview("kde_effects", True).get("already"))
        pv_off = self.tm.preview("kde_effects", False)
        self.assertEqual(pv_off["steps"][0]["detail"], "fluctusglass, blur")

        res = self.tm.apply("kde_effects", False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(sorted((self.state / "effects").read_text().split()), ["blur", "fluctusglass"])
        self.assertFalse(self.tm.is_active("kde_effects"))

    def test_inhibit_toggle_roundtrip(self) -> None:
        pv = self.tm.preview("inhibit", True)
        self.assertTrue(pv["available"])
        self.assertIn("ScreenSaver.Inhibit", pv["command_text"])
        res = self.tm.apply("inhibit", True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.tm._entry("inhibit").get("cookie"), 4242)
        self.assertTrue(self.tm.is_active("inhibit"))
        res = self.tm.apply("inhibit", False)
        self.assertTrue(res["ok"], res)
        self.assertFalse((self.state / "cookie").exists())
        self.assertFalse(self.tm.is_active("inhibit"))

    def test_governor_preview_when_unavailable_or_inactive(self) -> None:
        pv = self.tm.preview("cpu_governor", False)
        self.assertTrue(pv.get("already"))  # nothing active yet
        # Unknown tweak name handled
        bad = self.tm.preview("nope", True)
        self.assertFalse(bad["available"])

    def test_restore_all_releases_preset_tweaks(self) -> None:
        res = self.tm.apply("kde_effects", True, source="preset")
        self.assertTrue(res["ok"], res)
        res = self.tm.apply("inhibit", True, source="preset")
        self.assertTrue(res["ok"], res)
        results = self.tm.restore_all()
        self.assertTrue(all(r["ok"] for r in results), results)
        self.assertFalse(self.tm.is_active("kde_effects"))
        self.assertFalse(self.tm.is_active("inhibit"))
        self.assertEqual(sorted((self.state / "effects").read_text().split()), ["blur", "fluctusglass"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
