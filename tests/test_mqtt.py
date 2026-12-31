"""Unit tests for Qubo MQTT payload parser (mqtt.py)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "qubo_camera"


def _load_mqtt_module():
    if "custom_components" not in sys.modules:
        pkg = types.ModuleType("custom_components")
        pkg.__path__ = [str(ROOT / "custom_components")]
        sys.modules["custom_components"] = pkg
    if "custom_components.qubo_camera" not in sys.modules:
        sub = types.ModuleType("custom_components.qubo_camera")
        sub.__path__ = [str(PKG_DIR)]
        sys.modules["custom_components.qubo_camera"] = sub

    # Stub paho.mqtt.client only if not installed in test env
    if "paho" not in sys.modules:
        try:
            import paho.mqtt.client  # noqa: F401
        except ModuleNotFoundError:
            paho_mod = types.ModuleType("paho")
            mqtt_mod = types.ModuleType("paho.mqtt")
            client_mod = types.ModuleType("paho.mqtt.client")
            client_mod.Client = object
            client_mod.MQTTMessage = object
            client_mod.CallbackAPIVersion = types.SimpleNamespace(VERSION2=2)
            client_mod.MQTTv311 = 4
            sys.modules["paho"] = paho_mod
            sys.modules["paho.mqtt"] = mqtt_mod
            sys.modules["paho.mqtt.client"] = client_mod

    for name in ("const", "mqtt"):
        fqn = f"custom_components.qubo_camera.{name}"
        if fqn not in sys.modules:
            spec = importlib.util.spec_from_file_location(fqn, PKG_DIR / f"{name}.py")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[fqn] = mod
            spec.loader.exec_module(mod)
    return sys.modules["custom_components.qubo_camera.mqtt"]


MQTT = _load_mqtt_module()


class TestMqttParser(unittest.TestCase):
    def test_recording_control_motion_event(self):
        payload = json.dumps(
            {
                "serviceName": "recordingControl",
                "eventName": "stateChanged",
                "parameters": {"cause": "MOTION_DETECTED"},
            }
        )
        ev = MQTT.parse_mqtt_message("/monitor/unit-1/dev-hco06/event", payload)
        self.assertIsNotNone(ev)
        self.assertEqual(ev.unit_uuid, "unit-1")
        self.assertEqual(ev.device_uuid, "dev-hco06")
        self.assertEqual(ev.event_type, "motion")
        self.assertEqual(ev.cause, "MOTION_DETECTED")

    def test_person_and_car_zone_events(self):
        for cause, expected in (
            ("PERSON_DETECTED", "person"),
            ("PET_DETECTED", "pet"),
            ("CAR_HAS_ENTERED", "car_entered"),
            ("CAR_HAS_EXITED", "car_exited"),
            ("DOORBELL_PRESSED", "doorbell_ring"),
            ("BABY_CRYING_DETECTED", "baby_crying"),
            ("BREACH_DETECTED", "breach"),
        ):
            ev = MQTT.parse_mqtt_message(
                "/monitor/u/d",
                json.dumps(
                    {
                        "serviceName": "recordingControl",
                        "eventName": "stateChanged",
                        "parameters": {"cause": cause},
                    }
                ),
            )
            self.assertEqual(ev.event_type, expected)

    def test_face_recognized_event(self):
        ev = MQTT.parse_mqtt_message(
            "/monitor/u/d",
            json.dumps(
                {
                    "serviceName": "ooiService",
                    "eventName": "ooiStateChanged",
                    "parameters": {"recognizedUUID": "face-uuid-42"},
                }
            ),
        )
        self.assertEqual(ev.event_type, "face_recognized")
        self.assertEqual(ev.recognized_uuid, "face-uuid-42")

    def test_shadow_delta_update(self):
        ev = MQTT.parse_mqtt_message(
            "/monitor/u/d/shadow",
            json.dumps(
                {
                    "wdrModeState": {"attributes": {"state": "enable"}},
                    "nightModeControl": {"attributes": {"bulletCamNightMode": "auto"}},
                }
            ),
        )
        self.assertEqual(ev.attribute_updates["wdrModeState"]["state"], "enable")
        self.assertEqual(
            ev.attribute_updates["nightModeControl"]["bulletCamNightMode"], "auto"
        )

    def test_invalid_payload_returns_none(self):
        self.assertIsNone(MQTT.parse_mqtt_message("/monitor/u/d", b"not-json"))


if __name__ == "__main__":
    unittest.main()
