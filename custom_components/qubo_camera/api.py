"""Self-contained async REST client for Qubo Smart Cameras (v3.3.76 protocol)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import time
from typing import Any
from urllib.parse import urlencode
import uuid

import aiohttp

from .const import (
    API_CONTENT_EVENTS,
    API_DEVICE_ACCESS_TOKEN,
    API_DEVICE_COMMAND,
    API_DEVICE_EVENTS,
    API_DEVICE_SHADOW,
    API_DEVICE_SHADOW_ALT,
    API_DEVICE_STORAGE,
    API_LOGIN_EMAIL,
    API_LOGIN_PHONE,
    API_MQTT_AGENT,
    API_OOI_EVENTS,
    API_REFRESH_TOKEN,
    API_RTSP_SUPPORT,
    API_SHADOW_ATTRIBUTE,
    API_STREAM_UNIT,
    API_TRANSACTION_SNAPSHOT,
    API_UNITS_SYNC,
    API_VERIFY_PHONE,
    DEFAULT_BASE_URL,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_STREAM_QUALITY,
    DEFAULT_TOKEN_TYPE,
    SERVICE_PROVIDER_UUID,
    TOKEN_REFRESH_BUFFER_SECONDS,
)
from .models import CameraCapabilities, get_capabilities, is_camera_model

_LOGGER = logging.getLogger(__name__)


class QuboApiError(Exception):
    """Base error raised for Qubo REST API failures."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class QuboAuthError(QuboApiError):
    """Raised when login or token refresh fails."""


@dataclass
class QuboTokens:
    """Session tokens for Qubo Cloud API."""

    access_token: str
    refresh_token: str | None = None
    user_uuid: str | None = None
    expires_at: float | None = None
    mqtt_username: str | None = None
    mqtt_password: str | None = None

    def is_expiring(self, buffer_seconds: int = TOKEN_REFRESH_BUFFER_SECONDS) -> bool:
        if self.expires_at is None:
            return False
        return time.time() >= (self.expires_at - buffer_seconds)


@dataclass
class QuboDevice:
    """Discovered Qubo camera device metadata and live shadow state."""

    device_uuid: str
    unit_uuid: str
    entity_uuid: str
    name: str
    model_code: str
    mac_address: str | None = None
    firmware_version: str | None = None
    online: bool | None = None
    capabilities: CameraCapabilities = field(
        default_factory=lambda: get_capabilities(None)
    )
    reported_state: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class QuboStreamSession:
    """Active Wowza RTSPS cloud stream session."""

    url: str
    quality: str
    created_at: float
    ttl_seconds: int = 180
    session_id: str | None = None
    instance_id: int | None = None

    def is_expired(self, buffer_seconds: int = 20) -> bool:
        return time.time() >= (self.created_at + self.ttl_seconds - buffer_seconds)


def _extract_attr(shadow: dict[str, Any], service: str, attr: str) -> Any:
    """Extract attribute value across common Hero IoT shadow shapes."""
    if not shadow:
        return None
    # Shape 1: {"reported": {"<svc>": {"attributes": {"<attr>": val}}}}
    roots = [shadow]
    for key in ("data", "shadow", "state", "reported", "reportedState", "services"):
        nested = shadow.get(key)
        if isinstance(nested, dict):
            roots.append(nested)
            for inner_key in ("reported", "reportedState", "services", "shadow"):
                inner = nested.get(inner_key)
                if isinstance(inner, dict):
                    roots.append(inner)
    for root in roots:
        svc_block = root.get(service)
        if isinstance(svc_block, dict):
            attrs = svc_block.get("attributes")
            if isinstance(attrs, dict) and attr in attrs:
                return attrs[attr]
            if attr in svc_block:
                return svc_block[attr]
        elif svc_block is not None and service == attr:
            return svc_block
    return None


def _parse_bool(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("enable", "enabled", "true", "on", "1", "yes", "active"):
            return True
        if low in ("disable", "disabled", "false", "off", "0", "no", "inactive"):
            return False
    return None


def _find_first(obj: dict[str, Any], *keys: str) -> Any:
    """Return the first present non-None key from obj or nested 'data' dict."""
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
    data = obj.get("data")
    if isinstance(data, dict):
        for key in keys:
            if key in data and data[key] is not None:
                return data[key]
    return None


class QuboCloudClient:
    """Async REST client speaking the Qubo v3.3.76 cloud gateway protocol."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        base_url: str = DEFAULT_BASE_URL,
        sp_uuid: str = SERVICE_PROVIDER_UUID,
        subscriber_key: str | None = None,
        token_type: str = DEFAULT_TOKEN_TYPE,
        source_device_id: str | None = None,
        user_app_id: str | None = None,
        tokens: QuboTokens | None = None,
        timeout: int = DEFAULT_REQUEST_TIMEOUT,
    ) -> None:
        self._session = session
        self.base_url = base_url.rstrip("/")
        self.sp_uuid = sp_uuid
        self.subscriber_key = subscriber_key
        self.token_type = token_type
        self.source_device_id = source_device_id or str(uuid.uuid4())
        self.user_app_id = user_app_id or self.source_device_id
        self.tokens = tokens
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._refresh_lock = asyncio.Lock()

    def _headers(self, *, authenticated: bool = True) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Source-Device-Id": self.source_device_id,
            "Login-Device-Name": "HomeAssistant",
        }
        if self.subscriber_key:
            headers["Subscriber-Key"] = self.subscriber_key
        if authenticated and self.tokens and self.tokens.access_token:
            token = self.tokens.access_token
            if self.token_type and self.token_type.lower() == "bearer":
                headers["Authorization"] = (
                    token if token.lower().startswith("bearer ") else f"Bearer {token}"
                )
            else:
                headers["Authorization"] = token
            if self.token_type:
                headers["Token-Type"] = self.token_type
        return headers

    def _url(self, template: str, **kwargs: Any) -> str:
        path = template.format(sp=self.sp_uuid, **kwargs)
        return f"{self.base_url}{path}"

    async def _request(
        self,
        method: str,
        template: str,
        *,
        authenticated: bool = True,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        retry_on_401: bool = True,
        **path_kwargs: Any,
    ) -> dict[str, Any]:
        if authenticated and self.tokens and self.tokens.is_expiring():
            await self.refresh_access_token()

        url = self._url(template, **path_kwargs)
        headers = self._headers(authenticated=authenticated)
        _LOGGER.debug("Qubo API %s %s", method, url)

        try:
            async with self._session.request(
                method,
                url,
                headers=headers,
                json=json_body,
                params=params,
                timeout=self._timeout,
            ) as resp:
                text = await resp.text()
                if resp.status == 401 and authenticated and retry_on_401:
                    if self.tokens and self.tokens.refresh_token:
                        _LOGGER.debug("Received 401, attempting token refresh")
                        await self.refresh_access_token()
                        return await self._request(
                            method,
                            template,
                            authenticated=True,
                            json_body=json_body,
                            params=params,
                            retry_on_401=False,
                            **path_kwargs,
                        )
                    raise QuboAuthError(
                        f"Unauthorized (401) from {url}: {text[:200]}", status=401
                    )
                if resp.status in (401, 403):
                    raise QuboAuthError(
                        f"Auth failed ({resp.status}) from {url}: {text[:200]}",
                        status=resp.status,
                    )
                if resp.status >= 400:
                    raise QuboApiError(
                        f"HTTP {resp.status} from {url}: {text[:300]}",
                        status=resp.status,
                    )
                if not text:
                    return {}
                try:
                    data = await resp.json(content_type=None)
                except Exception as err:
                    raise QuboApiError(
                        f"Invalid JSON from {url}: {text[:200]}"
                    ) from err
                return data if isinstance(data, dict) else {"data": data}
        except aiohttp.ClientError as err:
            raise QuboApiError(f"Network error calling {url}: {err}") from err

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def _parse_tokens(self, payload: dict[str, Any]) -> QuboTokens:
        access = _find_first(payload, "accessToken", "access_token", "token")
        if not access:
            raise QuboAuthError(
                f"Login response did not contain accessToken (keys={list(payload.keys())})"
            )
        refresh = _find_first(payload, "refreshToken", "refresh_token")
        user_uuid = _find_first(payload, "userUUID", "userUuid", "uuid", "userId")
        expires_in = _find_first(payload, "expiresIn", "expires_in", "expiryTime")
        expires_at: float | None = None
        if isinstance(expires_in, (int, float)):
            # Treat large epoch ms/s values as absolute timestamps
            if expires_in > 1_000_000_000_000:
                expires_at = expires_in / 1000.0
            elif expires_in > 1_000_000_000:
                expires_at = float(expires_in)
            else:
                expires_at = time.time() + float(expires_in)
        else:
            # Default Qubo access token lifetime ~1 hour
            expires_at = time.time() + 3600.0

        mqtt_pwd = _find_first(payload, "mqttPassword", "mqtt_password")
        return QuboTokens(
            access_token=str(access),
            refresh_token=str(refresh) if refresh else None,
            user_uuid=str(user_uuid) if user_uuid else None,
            expires_at=expires_at,
            mqtt_username=str(user_uuid) if user_uuid else None,
            mqtt_password=str(mqtt_pwd) if mqtt_pwd else None,
        )

    async def login_with_email(self, email: str, password: str) -> QuboTokens:
        """Authenticate using email & password (recommended for persistent HA)."""
        body = {
            "email": email.strip(),
            "password": password,
            "deviceId": self.source_device_id,
            "deviceName": "HomeAssistant",
        }
        payload = await self._request(
            "POST", API_LOGIN_EMAIL, authenticated=False, json_body=body
        )
        self.tokens = self._parse_tokens(payload)
        return self.tokens

    async def request_phone_otp(self, phone: str) -> dict[str, Any]:
        """Request SMS OTP for phone-number accounts (1h session limitation)."""
        body = {"phone": phone.strip()}
        return await self._request(
            "POST", API_LOGIN_PHONE, authenticated=False, json_body=body
        )

    async def verify_phone_otp(self, phone: str, otp: str) -> QuboTokens:
        """Verify SMS OTP and store issued session tokens."""
        body = {
            "phone": phone.strip(),
            "otp": otp.strip(),
            "deviceId": self.source_device_id,
            "deviceName": "HomeAssistant",
        }
        payload = await self._request(
            "POST", API_VERIFY_PHONE, authenticated=False, json_body=body
        )
        self.tokens = self._parse_tokens(payload)
        return self.tokens

    async def refresh_access_token(self) -> QuboTokens:
        """Refresh the active access token using the stored refresh token."""
        async with self._refresh_lock:
            if not self.tokens or not self.tokens.refresh_token:
                raise QuboAuthError("No refresh token available; please reauthenticate")
            if not self.tokens.user_uuid:
                raise QuboAuthError("Missing user UUID for token refresh")
            old_refresh = self.tokens.refresh_token
            old_mqtt_pwd = self.tokens.mqtt_password
            body = {"refreshToken": old_refresh}
            payload = await self._request(
                "POST",
                API_REFRESH_TOKEN,
                authenticated=False,
                json_body=body,
                retry_on_401=False,
                user_uuid=self.tokens.user_uuid,
            )
            new_tokens = self._parse_tokens(payload)
            if not new_tokens.refresh_token:
                new_tokens.refresh_token = old_refresh
            if not new_tokens.user_uuid:
                new_tokens.user_uuid = self.tokens.user_uuid
            if not new_tokens.mqtt_password:
                new_tokens.mqtt_password = old_mqtt_pwd
                new_tokens.mqtt_username = new_tokens.user_uuid
            self.tokens = new_tokens
            return new_tokens

    # ------------------------------------------------------------------
    # Discovery & Shadows
    # ------------------------------------------------------------------

    async def discover_cameras(self) -> list[QuboDevice]:
        """Discover all Qubo cameras across all units on the account."""
        payload = await self._request("GET", API_UNITS_SYNC)
        devices: list[QuboDevice] = []
        units = (
            payload.get("units")
            or (payload.get("data", {}).get("units") if isinstance(payload.get("data"), dict) else None)
            or (payload.get("data") if isinstance(payload.get("data"), list) else None)
            or []
        )
        if not isinstance(units, list):
            units = []

        for unit in units:
            if not isinstance(unit, dict):
                continue
            unit_uuid = str(
                unit.get("uuid") or unit.get("unitUUID") or unit.get("unitUuid") or ""
            )
            if not unit_uuid:
                continue
            entities = unit.get("entities") or unit.get("entityList") or []
            # Support direct device lists directly under unit if present
            if not entities and isinstance(unit.get("devices"), list):
                entities = [{"uuid": "", "devices": unit["devices"]}]
            for entity in entities:
                if not isinstance(entity, dict):
                    continue
                entity_uuid = str(
                    entity.get("uuid")
                    or entity.get("entityUUID")
                    or entity.get("entityUuid")
                    or ""
                )
                for dev in entity.get("devices") or []:
                    if not isinstance(dev, dict):
                        continue
                    model_code = str(
                        dev.get("modelNo")
                        or dev.get("model")
                        or dev.get("productCode")
                        or ""
                    ).strip().upper()
                    product_name = str(dev.get("productName") or "")
                    if not is_camera_model(model_code) and "cam" not in product_name.lower() and "doorbell" not in product_name.lower():
                        continue
                    dev_uuid = str(
                        dev.get("uuid")
                        or dev.get("deviceUUID")
                        or dev.get("deviceUuid")
                        or ""
                    )
                    if not dev_uuid:
                        continue
                    name = str(dev.get("name") or dev.get("displayName") or model_code)
                    caps = get_capabilities(model_code)
                    online_val = dev.get("isOnline")
                    if online_val is None:
                        online_val = dev.get("online")
                    devices.append(
                        QuboDevice(
                            device_uuid=dev_uuid,
                            unit_uuid=unit_uuid,
                            entity_uuid=entity_uuid,
                            name=name,
                            model_code=model_code or caps.model_code,
                            mac_address=dev.get("macAddress") or dev.get("mac"),
                            firmware_version=dev.get("firmwareVersion") or dev.get("version"),
                            online=_parse_bool(online_val),
                            capabilities=caps,
                            raw=dev,
                        )
                    )
        return devices

    async def get_device_shadow(self, device: QuboDevice) -> dict[str, Any]:
        """Fetch the device shadow JSON using entity path with fallback."""
        if device.entity_uuid:
            try:
                return await self._request(
                    "GET",
                    API_DEVICE_SHADOW,
                    unit_uuid=device.unit_uuid,
                    entity_uuid=device.entity_uuid,
                    device_uuid=device.device_uuid,
                )
            except QuboApiError as err:
                _LOGGER.debug(
                    "Primary shadow fetch failed for %s (%s), trying fallback",
                    device.device_uuid,
                    err,
                )
        return await self._request(
            "GET", API_DEVICE_SHADOW_ALT, device_uuid=device.device_uuid
        )

    async def get_mqtt_credentials(
        self, unit_uuid: str, device_uuid: str
    ) -> tuple[str | None, str | None]:
        """Fetch MQTT credentials via device-access-token endpoint."""
        try:
            payload = await self._request(
                "GET",
                API_DEVICE_ACCESS_TOKEN,
                unit_uuid=unit_uuid,
                device_uuid=device_uuid,
            )
            password = _find_first(payload, "mqttPassword", "mqtt_password", "password")
            username = _find_first(
                payload, "mqttUsername", "mqtt_username", "username", "userUUID"
            )
            if not username and self.tokens:
                username = self.tokens.user_uuid
            return (
                str(username) if username else None,
                str(password) if password else None,
            )
        except QuboApiError as err:
            _LOGGER.debug("device-access-token unavailable (%s), trying mqtt agent", err)

        try:
            payload = await self._request(
                "GET",
                API_MQTT_AGENT,
                unit_uuid=unit_uuid,
                device_uuid=device_uuid,
            )
            password = _find_first(payload, "mqttPassword", "password", "token")
            username = _find_first(payload, "mqttUsername", "username")
            if not username and self.tokens:
                username = self.tokens.user_uuid
            return (
                str(username) if username else None,
                str(password) if password else None,
            )
        except QuboApiError as err:
            _LOGGER.warning("Could not fetch MQTT credentials: %s", err)
            return None, None

    # ------------------------------------------------------------------
    # Commands & Shadow Attribute Updates
    # ------------------------------------------------------------------

    async def set_shadow_attribute(
        self,
        device: QuboDevice,
        service: str,
        attribute: str,
        value: Any,
        *,
        instance_id: int = 0,
    ) -> dict[str, Any]:
        """Update a writable device shadow attribute."""
        body = {
            service: {
                "instanceId": instance_id,
                "attributes": {attribute: value},
            }
        }
        return await self._request(
            "POST",
            API_SHADOW_ATTRIBUTE,
            json_body=body,
            unit_uuid=device.unit_uuid,
            entity_uuid=device.entity_uuid,
            device_uuid=device.device_uuid,
        )

    async def send_command(
        self,
        device: QuboDevice,
        service: str,
        command: str,
        parameters: dict[str, Any] | None = None,
        *,
        instance_id: int | str = 0,
    ) -> dict[str, Any]:
        """Execute a device command using the exact v3.3.76 envelope."""
        body = {
            service: {
                "commands": {
                    command: {
                        "instanceId": instance_id,
                        "parameters": parameters or {},
                    }
                }
            }
        }
        return await self._request(
            "POST",
            API_DEVICE_COMMAND,
            json_body=body,
            unit_uuid=device.unit_uuid,
            entity_uuid=device.entity_uuid,
            device_uuid=device.device_uuid,
        )

    # Convenience camera controls derived from assets/app/device/*.json
    async def set_privacy_mode(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        # In assets/app/device/*_Device.json, Privacy Mode binds to
        # cameraFunction.state ("enable" / "disable"). Verify polarity against
        # your camera's firmware if toggling behaves inverted.
        return await self.set_shadow_attribute(
            device, "cameraFunction", "state", "enable" if enabled else "disable"
        )

    async def set_ai_detection(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        svc = "aisettingvdb" if device.capabilities.is_doorbell else "aisetting"
        return await self.set_shadow_attribute(
            device, svc, "state", "enable" if enabled else "disable"
        )

    async def set_recording_led(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "recordingConfig", "LEDState", "enable" if enabled else "disable"
        )

    async def set_rotation(self, device: QuboDevice, rotated: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "videoRotation", "rotation", "180" if rotated else "0"
        )

    async def set_night_mode(self, device: QuboDevice, mode: str) -> dict[str, Any]:
        attr = device.capabilities.night_mode_attr or "bulletCamNightMode"
        return await self.set_shadow_attribute(device, "nightModeControl", attr, mode)

    async def set_wdr(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "wdrModeState", "state", "enable" if enabled else "disable"
        )

    async def set_anti_flicker(self, device: QuboDevice, config_value: str) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "antiFlickerControl", "configValue", config_value
        )

    async def set_audio_boost(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "audioBoost", "audioBoost", "enable" if enabled else "disable"
        )

    async def set_motion_tracking(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "motionTracking", "enabled", "true" if enabled else "false"
        )

    async def set_intruder_alarm(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device,
            "intruderAlarmControl",
            "intruderAlarm",
            "enable" if enabled else "disable",
        )

    async def set_spotlight(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        # Exact payload verified from classes2.dex:
        # "spotLight":{"commands":{"manualSpotLight":{"instanceId":0,"parameters":{"value":"..."}}}}
        return await self.send_command(
            device,
            "spotLight",
            "manualSpotLight",
            {"value": "on" if enabled else "off"},
        )

    async def play_audio(self, device: QuboDevice, sound: str = "siren") -> dict[str, Any]:
        # Exact payload verified from classes2.dex:
        # "playAudio":{"commands":{"playAudio":{"instanceId":0,"parameters":{"play":"..."}}}}
        return await self.send_command(
            device,
            "playAudio",
            "playAudio",
            {"play": sound},
        )

    async def set_siren(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.play_audio(device, "siren" if enabled else "stop")

    async def play_tts(self, device: QuboDevice, sentence: str) -> dict[str, Any]:
        # Exact payload from services-configuration/*_Services.json
        return await self.send_command(
            device,
            "textToSpeech",
            "speak",
            {"sentence": sentence},
        )

    async def set_baby_monitoring(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "babyMonitoring", "state", "enable" if enabled else "disable"
        )

    async def set_tamper_alerts(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "tamperMonitoring", "enabled", "true" if enabled else "false"
        )

    async def set_doorbell_dnd(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "doorbell", "dndEnabled", "true" if enabled else "false"
        )

    async def set_doorbell_chime(self, device: QuboDevice, enabled: bool) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device,
            "doorbell",
            "dndConfigChimeBellEnabled",
            "true" if enabled else "false",
        )

    async def reboot_device(self, device: QuboDevice) -> dict[str, Any]:
        return await self.set_shadow_attribute(
            device, "deviceReboot", "commands", "reboot"
        )

    # ------------------------------------------------------------------
    # Streaming (Cloud Wowza RTSPS)
    # ------------------------------------------------------------------

    async def start_stream(
        self,
        device: QuboDevice,
        *,
        quality: str = DEFAULT_STREAM_QUALITY,
        stream_source_camera: int = 0,
        stream_type_override: str | None = None,
    ) -> QuboStreamSession:
        """Start a Wowza RTSPS cloud live stream session."""
        dev_type = stream_type_override or device.capabilities.device_type
        ts = str(int(time.time() * 1000))
        params = {
            "timestamp": ts,
            "type": quality,
            "streamSourceCamera": str(stream_source_camera),
            "deviceType": dev_type,
            "userAppID": self.user_app_id,
        }
        payload = await self._request(
            "POST",
            API_STREAM_UNIT,
            params=params,
            json_body={"userAppID": self.user_app_id},
            unit_uuid=device.unit_uuid,
            device_uuid=device.device_uuid,
        )
        url = _find_first(
            payload, "streamUrl", "streamURL", "rtspUrl", "rtspsUrl", "url"
        )
        if not url:
            raise QuboApiError(
                f"Stream response did not include streamUrl (keys={list(payload.keys())})"
            )
        session_id = _find_first(payload, "appSessionId", "sessionId", "session_id")
        instance_id = _find_first(payload, "instanceId", "instance_id")
        ttl = _find_first(payload, "ttl", "expiresIn", "duration")
        ttl_s = int(ttl) if isinstance(ttl, (int, float)) and 30 <= ttl <= 3600 else 180
        return QuboStreamSession(
            url=str(url),
            quality=quality,
            created_at=time.time(),
            ttl_seconds=ttl_s,
            session_id=str(session_id) if session_id else None,
            instance_id=int(instance_id) if isinstance(instance_id, int) else None,
        )

    async def stop_stream(
        self,
        device: QuboDevice,
        session: QuboStreamSession | None = None,
    ) -> None:
        """Stop an active cloud RTSPS stream session."""
        params: dict[str, Any] = {"userAppID": self.user_app_id}
        if session and session.session_id:
            params["appSessionId"] = session.session_id
        try:
            await self._request(
                "DELETE",
                API_STREAM_UNIT,
                params=params,
                unit_uuid=device.unit_uuid,
                device_uuid=device.device_uuid,
            )
        except QuboApiError as err:
            _LOGGER.debug("Ignoring stop_stream error for %s: %s", device.device_uuid, err)

    # ------------------------------------------------------------------
    # Diagnostics, Storage, Events & ONVIF/RTSP Capability
    # ------------------------------------------------------------------

    async def get_storage_info(self, device: QuboDevice) -> dict[str, Any]:
        """Fetch SD card storage capacity and status."""
        return await self._request(
            "GET",
            API_DEVICE_STORAGE,
            unit_uuid=device.unit_uuid,
            device_uuid=device.device_uuid,
        )

    async def get_rtsp_support(self, unit_uuid: str) -> dict[str, Any]:
        """Query firmware RTSP/ONVIF support for devices in a unit."""
        return await self._request("GET", API_RTSP_SUPPORT, unit_uuid=unit_uuid)

    async def get_recent_events(
        self, device: QuboDevice, *, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Fetch recent cloud DVR/event records (may be empty without cloud plan)."""
        for template, kwargs in (
            (API_CONTENT_EVENTS, {"unit_uuid": device.unit_uuid, "device_uuid": device.device_uuid}),
            (API_DEVICE_EVENTS, {"device_uuid": device.device_uuid}),
            (API_OOI_EVENTS, {"unit_uuid": device.unit_uuid}),
        ):
            try:
                payload = await self._request(
                    "GET", template, params={"limit": limit}, **kwargs
                )
                items = payload.get("events") or payload.get("data") or []
                if isinstance(items, list):
                    return items
            except QuboApiError:
                continue
        return []

    async def fetch_snapshot_bytes(
        self, device: QuboDevice, transaction_id: str | None = None, url: str | None = None
    ) -> bytes | None:
        """Fetch JPEG snapshot bytes from a direct URL or transaction endpoint."""
        target = url
        headers = None
        if not target and transaction_id:
            target = self._url(
                API_TRANSACTION_SNAPSHOT,
                unit_uuid=device.unit_uuid,
                device_uuid=device.device_uuid,
                transaction_id=transaction_id,
            )
            headers = self._headers(authenticated=True)
        if not target:
            return None
        try:
            async with self._session.get(
                target, headers=headers, timeout=self._timeout
            ) as resp:
                if resp.status == 200:
                    return await resp.read()
        except aiohttp.ClientError as err:
            _LOGGER.debug("Snapshot fetch failed for %s: %s", device.device_uuid, err)
        return None


def build_debug_stream_url(url: str) -> str:
    """Redact ephemeral token query values before logging."""
    if "?" not in url:
        return url
    base, query = url.split("?", 1)
    pairs = []
    for part in query.split("&"):
        if "=" in part:
            k, _ = part.split("=", 1)
            pairs.append((k, "***" if "token" in k.lower() else _))
    return f"{base}?{urlencode(pairs)}"


__all__ = [
    "QuboApiError",
    "QuboAuthError",
    "QuboCloudClient",
    "QuboDevice",
    "QuboStreamSession",
    "QuboTokens",
    "_extract_attr",
    "_parse_bool",
    "build_debug_stream_url",
]
