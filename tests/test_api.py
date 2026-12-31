"""Unit tests for Qubo REST client (api.py) with mocked HTTP responses."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "qubo_camera"


def _load_modules():
    if "custom_components" not in sys.modules:
        pkg = types.ModuleType("custom_components")
        pkg.__path__ = [str(ROOT / "custom_components")]
        sys.modules["custom_components"] = pkg
    if "custom_components.qubo_camera" not in sys.modules:
        sub = types.ModuleType("custom_components.qubo_camera")
        sub.__path__ = [str(PKG_DIR)]
        sys.modules["custom_components.qubo_camera"] = sub

    # Stub minimal aiohttp symbols if aiohttp is not installed locally
    if "aiohttp" not in sys.modules:
        try:
            import aiohttp  # noqa: F401
        except ModuleNotFoundError:
            aiohttp_mod = types.ModuleType("aiohttp")

            class _ClientTimeout:
                def __init__(self, total=None):
                    self.total = total

            class _ClientError(Exception):
                pass

            aiohttp_mod.ClientSession = object
            aiohttp_mod.ClientTimeout = _ClientTimeout
            aiohttp_mod.ClientError = _ClientError
            sys.modules["aiohttp"] = aiohttp_mod

    def _load(name: str):
        fqn = f"custom_components.qubo_camera.{name}"
        if fqn in sys.modules:
            return sys.modules[fqn]
        spec = importlib.util.spec_from_file_location(fqn, PKG_DIR / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[fqn] = mod
        spec.loader.exec_module(mod)
        return mod

    return _load("const"), _load("models"), _load("api")


class _FakeResponse:
    def __init__(self, status: int, body: dict | str):
        self.status = status
        self._body = body

    async def text(self) -> str:
        import json
        return self._body if isinstance(self._body, str) else json.dumps(self._body)

    async def json(self, content_type=None):
        import json
        return json.loads(self._body) if isinstance(self._body, str) else self._body

    async def read(self) -> bytes:
        return b"\xff\xd8\xff\xe0"

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def request(self, method, url, headers=None, json=None, params=None, timeout=None):
        self.requests.append(
            {"method": method, "url": url, "headers": headers, "json": json, "params": params}
        )
        return self.responses.pop(0)

    def get(self, url, headers=None, timeout=None):
        self.requests.append({"method": "GET", "url": url, "headers": headers})
        return self.responses.pop(0)


class TestQuboApi(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.const, cls.models, cls.api = _load_modules()
            cls.skip_reason = None
        except ModuleNotFoundError as err:
            cls.skip_reason = f"Optional dependency missing: {err}"

    def setUp(self):
        if self.skip_reason:
            self.skipTest(self.skip_reason)

    async def test_login_discover_shadow_and_commands(self):
        fake = _FakeSession(
            [
                # email login
                _FakeResponse(
                    200,
                    {
                        "accessToken": "tok-abc",
                        "refreshToken": "ref-xyz",
                        "userUUID": "user-1",
                        "expiresIn": 3600,
                    },
                ),
                # units/mpc/sync
                _FakeResponse(
                    200,
                    {
                        "units": [
                            {
                                "uuid": "unit-1",
                                "entities": [
                                    {
                                        "uuid": "ent-1",
                                        "devices": [
                                            {
                                                "uuid": "dev-hco06",
                                                "name": "Driveway Cam",
                                                "modelNo": "HCO06",
                                                "macAddress": "AA:BB:CC:DD:EE:FF",
                                                "isOnline": True,
                                            },
                                            {
                                                "uuid": "dev-plug",
                                                "name": "Smart Plug",
                                                "modelNo": "HSP01",
                                            },
                                        ],
                                    }
                                ],
                            }
                        ]
                    },
                ),
                # spotlight command
                _FakeResponse(200, {"status": "ok"}),
                # night mode attribute
                _FakeResponse(200, {"status": "ok"}),
                # stream start
                _FakeResponse(
                    200,
                    {
                        "streamUrl": "rtsps://wowza.platform.quboworld.com:443/live/dev-hco06?token=secret123",
                        "appSessionId": "sess-9",
                        "instanceId": 1,
                    },
                ),
            ]
        )

        client = self.api.QuboCloudClient(fake, source_device_id="src-1", subscriber_key="sub-key")
        tokens = await client.login_with_email("user@example.com", "pass")
        self.assertEqual(tokens.access_token, "tok-abc")
        self.assertEqual(tokens.refresh_token, "ref-xyz")

        cams = await client.discover_cameras()
        self.assertEqual(len(cams), 1)
        cam = cams[0]
        self.assertEqual(cam.model_code, "HCO06")
        self.assertTrue(cam.capabilities.spotlight)

        # Spotlight command envelope matches classes2.dex verbatim
        await client.set_spotlight(cam, True)
        spot_req = fake.requests[2]
        self.assertEqual(
            spot_req["json"],
            {
                "spotLight": {
                    "commands": {
                        "manualSpotLight": {
                            "instanceId": 0,
                            "parameters": {"value": "on"},
                        }
                    }
                }
            },
        )
        self.assertEqual(spot_req["headers"]["Subscriber-Key"], "sub-key")

        # Night vision uses bulletCamNightMode for HCO06
        await client.set_night_mode(cam, "auto")
        night_req = fake.requests[3]
        self.assertEqual(
            night_req["json"],
            {
                "nightModeControl": {
                    "instanceId": 0,
                    "attributes": {"bulletCamNightMode": "auto"},
                }
            },
        )

        # Stream start passes deviceType=OSC and redacts token in debug URL helper
        stream = await client.start_stream(cam, quality="HIGH")
        self.assertIn("rtsps://", stream.url)
        self.assertEqual(fake.requests[4]["params"]["deviceType"], "OSC")
        self.assertEqual(fake.requests[4]["params"]["type"], "HIGH")
        redacted = self.api.build_debug_stream_url(stream.url)
        self.assertNotIn("secret123", redacted)
        self.assertIn("token=%2A%2A%2A", redacted)

    def test_extract_attr_and_parse_bool(self):
        shadow = {
            "data": {
                "reported": {
                    "cameraFunction": {"attributes": {"state": "disable"}},
                    "wdrModeState": {"attributes": {"state": "enable"}},
                    "videoRotation": {"attributes": {"rotation": "180"}},
                }
            }
        }
        self.assertEqual(self.api._extract_attr(shadow, "cameraFunction", "state"), "disable")
        self.assertFalse(self.api._parse_bool("disable"))
        self.assertTrue(self.api._parse_bool("enable"))
        self.assertEqual(self.api._extract_attr(shadow, "videoRotation", "rotation"), "180")


if __name__ == "__main__":
    unittest.main()
