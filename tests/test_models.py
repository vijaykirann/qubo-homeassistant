"""Unit tests for Qubo camera capability registry (models.py)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "qubo_camera"


def _load_package_modules():
    """Load pure-Python integration modules without requiring full Home Assistant."""
    if "custom_components" not in sys.modules:
        pkg = types.ModuleType("custom_components")
        pkg.__path__ = [str(ROOT / "custom_components")]
        sys.modules["custom_components"] = pkg
    if "custom_components.qubo_camera" not in sys.modules:
        sub = types.ModuleType("custom_components.qubo_camera")
        sub.__path__ = [str(PKG_DIR)]
        sys.modules["custom_components.qubo_camera"] = sub

    def _load(name: str):
        fqn = f"custom_components.qubo_camera.{name}"
        if fqn in sys.modules:
            return sys.modules[fqn]
        spec = importlib.util.spec_from_file_location(fqn, PKG_DIR / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[fqn] = mod
        spec.loader.exec_module(mod)
        return mod

    return _load("const"), _load("models")


CONST, MODELS = _load_package_modules()


class TestModels(unittest.TestCase):
    def test_outdoor_bullet_models_first_class(self):
        for code in ("HCO01", "HCO04", "HCO05", "HCO06", "HCO07"):
            self.assertTrue(MODELS.is_camera_model(code))
            caps = MODELS.get_capabilities(code)
            self.assertTrue(caps.is_outdoor)
            self.assertEqual(caps.device_type, "OSC")

    def test_bullet_night_mode_attribute(self):
        self.assertEqual(
            MODELS.get_capabilities("HCO01").night_mode_attr, "mpc_nightMode"
        )
        for code in ("HCO04", "HCO05", "HCO06", "HCO07"):
            caps = MODELS.get_capabilities(code)
            self.assertEqual(caps.night_mode_attr, "bulletCamNightMode")
            self.assertTrue(caps.spotlight)
            self.assertTrue(caps.intruder_alarm)

    def test_hco06_hco07_pro_features(self):
        hco06 = MODELS.get_capabilities("HCO06")
        self.assertTrue(hco06.wdr)
        self.assertTrue(hco06.anti_flicker)
        self.assertFalse(hco06.recording_led)
        self.assertFalse(hco06.is_ptz)

        hco07 = MODELS.get_capabilities("HCO07")
        self.assertTrue(hco07.wdr)
        self.assertTrue(hco07.anti_flicker)
        self.assertTrue(hco07.is_ptz)

    def test_non_camera_models_rejected(self):
        for non_cam in ("HSP01", "HLM01", "HPH04", "HLB10", "HDS01"):
            self.assertFalse(MODELS.is_camera_model(non_cam))

    def test_newer_v3376_models_present(self):
        for code in ("HCP21", "HCP22", "HCD05", "HCB01", "HCI01", "HCM01"):
            self.assertIn(code, MODELS.CAMERA_MODELS)
        self.assertTrue(MODELS.get_capabilities("HCP21").is_4g)
        self.assertTrue(MODELS.get_capabilities("HCP22").is_bullet)
        self.assertTrue(MODELS.get_capabilities("HCD05").is_doorbell)

    def test_unknown_hco_fallback(self):
        caps = MODELS.get_capabilities("HCO99")
        self.assertTrue(caps.is_outdoor)
        self.assertTrue(caps.is_bullet)
        self.assertEqual(caps.night_mode_attr, "bulletCamNightMode")


if __name__ == "__main__":
    unittest.main()
