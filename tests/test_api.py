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
                # email login (/user/login?system=CS)
                _FakeResponse(
                    200,
                    {
                        "accessToken": "tok-abc",
                        "refreshToken": "ref-xyz",
                        "uuid": "user-1",
                        "expiresIn": 3600,
                    },
                ),
                # primary GET /units (real field name: unitId)
                _FakeResponse(
                    200,
                    {"data": [{"unitId": "unit-1", "name": "Home"}]},
                ),
                # primary GET /units/unit-1/devices (real field names: deviceUUID, deviceModel, deviceName, entityId)
                _FakeResponse(
                    200,
                    {
                        "data": [
                            {
                                "deviceUUID": "dev-hco06",
                                "entityId": "ent-1",
                                "deviceName": "Driveway Cam",
                                "deviceModel": "HCO06",
                                "deviceType": "bulletcam2K4MP",
                                "macAddress": "AA:BB:CC:DD:EE:FF",
                                "isOnline": True,
                            },
                            {
                                "deviceUUID": "dev-plug",
                                "deviceName": "Smart Plug",
                                "deviceModel": "HSP01",
                            },
                        ]
                    },
                ),
                # spotlight command (PUT)
                _FakeResponse(200, {"status": "ok"}),
                # night mode attribute (PUT)
                _FakeResponse(200, {"status": "ok"}),
                # stream start (POST v1)
                _FakeResponse(
                    200,
                    {
                        "streamURL": "rtsps://wowza.platform.quboworld.com:443/live/dev-hco06?token=secret123",
                        "appSessionId": "sess-9",
                        "instanceId": 1,
                    },
                ),
                # privacy mode on (cameraFunction.state = "disable")
                _FakeResponse(200, {"status": "ok"}),
            ]
        )

        client = self.api.QuboCloudClient(fake, source_device_id="src-1")
        tokens = await client.login_with_email("user@example.com", "pass")
        self.assertEqual(tokens.access_token, "tok-abc")
        self.assertEqual(tokens.refresh_token, "ref-xyz")
        self.assertEqual(tokens.user_uuid, "user-1")

        # Verify exact login endpoint, payload & headers
        login_req = fake.requests[0]
        self.assertIn("/user/login?system=CS", login_req["url"])
        self.assertEqual(login_req["json"]["username"], "user@example.com")
        self.assertEqual(login_req["json"]["email"], "user@example.com")
        self.assertEqual(login_req["json"]["deviceAttribute"], "HomeAssistant")
        self.assertEqual(login_req["headers"]["App-Id"], "com.hero.iot")
        self.assertEqual(login_req["headers"]["Source"], "USER")
        self.assertEqual(login_req["headers"]["Token-Type"], "USER")
        self.assertEqual(login_req["headers"]["Source-Device-Id"], "src-1")

        cams = await client.discover_cameras()
        self.assertEqual(len(cams), 1)
        cam = cams[0]
        self.assertEqual(cam.model_code, "HCO06")
        self.assertEqual(cam.entity_uuid, "ent-1")
        self.assertTrue(cam.capabilities.spotlight)

        # Authenticated headers include Subscriber-Key=access_token & User-UUID
        self.assertEqual(fake.requests[1]["headers"]["Subscriber-Key"], "tok-abc")
        self.assertEqual(fake.requests[1]["headers"]["User-UUID"], "user-1")
        self.assertEqual(fake.requests[1]["headers"]["Authorization"], "Bearer tok-abc")

        # Spotlight command envelope matches classes2.dex verbatim & uses PUT
        await client.set_spotlight(cam, True)
        spot_req = fake.requests[3]
        self.assertEqual(spot_req["method"], "PUT")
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

        # Night vision uses bulletCamNightMode for HCO06 & PUT
        await client.set_night_mode(cam, "auto")
        night_req = fake.requests[4]
        self.assertEqual(night_req["method"], "PUT")
        self.assertEqual(
            night_req["json"],
            {
                "nightModeControl": {
                    "instanceId": 0,
                    "attributes": {"bulletCamNightMode": "auto"},
                }
            },
        )

        # Stream start passes deviceType=OSC, timestamp=NOW, streamSourceCamera=primary
        stream = await client.start_stream(cam, quality="HIGH")
        self.assertIn("rtsps://", stream.url)
        self.assertEqual(fake.requests[5]["params"]["deviceType"], "OSC")
        self.assertEqual(fake.requests[5]["params"]["type"], "high")
        self.assertEqual(fake.requests[5]["params"]["timestamp"], "NOW")
        self.assertEqual(fake.requests[5]["params"]["streamSourceCamera"], "primary")
        redacted = self.api.build_debug_stream_url(stream.url)
        self.assertNotIn("secret123", redacted)
        self.assertIn("token=%2A%2A%2A", redacted)

        # Privacy mode ON sets cameraFunction.state = "disable"
        await client.set_privacy_mode(cam, True)
        self.assertEqual(
            fake.requests[6]["json"]["cameraFunction"]["attributes"]["state"],
            "disable",
        )

    async def test_login_limit_and_invalid_user_errors(self):
        fake = _FakeSession(
            [
                _FakeResponse(
                    400,
                    {"code": "ERR_SM_050", "message": ["Login Limit reached"]},
                ),
                _FakeResponse(
                    400,
                    {"code": "ERR_SM_002", "message": ["Invalid user"]},
                ),
            ]
        )
        client = self.api.QuboCloudClient(fake, source_device_id="src-1")
        with self.assertRaises(self.api.QuboLoginLimitError):
            await client.login_with_email("user@example.com", "pass")
        with self.assertRaises(self.api.QuboAuthError) as ctx:
            await client.login_with_email("bad@example.com", "pass")
        self.assertEqual(ctx.exception.code, "ERR_SM_002")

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
