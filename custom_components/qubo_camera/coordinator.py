"""Coordinator combining REST shadow polling and real-time MQTT push."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import ssl
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    QuboApiError,
    QuboAuthError,
    QuboCloudClient,
    QuboDevice,
    QuboStreamSession,
    _extract_attr,
    _parse_bool,
)
from .const import (
    CONF_ENABLE_MQTT,
    CONF_MOTION_HOLD_SECONDS,
    CONF_MQTT_HOST,
    CONF_MQTT_PASSWORD,
    CONF_MQTT_PORT,
    CONF_MQTT_USERNAME,
    CONF_POLL_INTERVAL,
    CONF_STREAM_QUALITY,
    CONF_STREAM_TYPE_OVERRIDE,
    DEFAULT_ENABLE_MQTT,
    DEFAULT_MOTION_HOLD_SECONDS,
    DEFAULT_MQTT_HOST,
    DEFAULT_MQTT_PORT,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_STREAM_QUALITY,
    DOMAIN,
    EVENT_QUBO_CAMERA,
)
from .mqtt import QuboMqttClient, QuboMqttEvent

_LOGGER = logging.getLogger(__name__)


@dataclass
class CameraRuntimeState:
    """Mutable live state maintained per discovered camera."""

    device: QuboDevice
    shadow: dict[str, Any] = field(default_factory=dict)
    storage: dict[str, Any] = field(default_factory=dict)
    onvif_support: dict[str, Any] = field(default_factory=dict)
    stream_session: QuboStreamSession | None = None
    active_events: dict[str, bool] = field(default_factory=dict)
    event_timers: dict[str, CALLBACK_TYPE] = field(default_factory=dict)
    last_event_cause: str | None = None
    last_event_time: datetime | None = None
    last_recognized_uuid: str | None = None
    last_snapshot_url: str | None = None
    last_transaction_id: str | None = None
    spotlight_on: bool = False
    siren_on: bool = False

    def attr(self, service: str, attr_name: str) -> Any:
        return _extract_attr(self.shadow, service, attr_name)

    def attr_bool(self, service: str, attr_name: str, default: bool | None = None) -> bool | None:
        val = self.attr(service, attr_name)
        parsed = _parse_bool(val)
        return default if parsed is None else parsed


class QuboDataUpdateCoordinator(DataUpdateCoordinator[dict[str, CameraRuntimeState]]):
    """Coordinates REST polling, MQTT push updates, and stream lifecycles."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: QuboCloudClient,
    ) -> None:
        self.entry = entry
        self.client = client
        self.states: dict[str, CameraRuntimeState] = {}
        self._mqtt: QuboMqttClient | None = None
        poll_interval = int(
            entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=max(15, poll_interval)),
        )

    @property
    def stream_quality(self) -> str:
        return str(self.entry.options.get(CONF_STREAM_QUALITY, DEFAULT_STREAM_QUALITY))

    @property
    def motion_hold_seconds(self) -> int:
        return int(
            self.entry.options.get(CONF_MOTION_HOLD_SECONDS, DEFAULT_MOTION_HOLD_SECONDS)
        )

    @property
    def stream_type_override(self) -> str | None:
        val = self.entry.options.get(CONF_STREAM_TYPE_OVERRIDE)
        return str(val).strip() if val else None

    @property
    def mqtt_connected(self) -> bool:
        return self._mqtt.connected if self._mqtt else False

    async def _async_update_data(self) -> dict[str, CameraRuntimeState]:
        """Discover cameras and refresh shadows/storage diagnostics."""
        try:
            devices = await self.client.discover_cameras()
        except QuboAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except QuboApiError as err:
            raise UpdateFailed(f"Error discovering Qubo cameras: {err}") from err

        seen_uuids: set[str] = set()
        for dev in devices:
            seen_uuids.add(dev.device_uuid)
            state = self.states.get(dev.device_uuid)
            if state is None:
                state = CameraRuntimeState(device=dev, shadow=dict(dev.reported_state))
                self.states[dev.device_uuid] = state
            else:
                state.device = dev
                if not state.shadow and dev.reported_state:
                    state.shadow = dict(dev.reported_state)

            try:
                shadow = await self.client.get_device_shadow(dev)
                if shadow:
                    state.shadow = shadow
                    online_attr = _parse_bool(
                        _extract_attr(shadow, "deviceStatus", "online")
                        or _extract_attr(shadow, "connectivity", "online")
                    )
                    if online_attr is not None:
                        dev.online = online_attr
            except QuboAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except QuboApiError as err:
                _LOGGER.debug("Shadow refresh failed for %s: %s", dev.name, err)

            try:
                storage = await self.client.get_storage_info(dev)
                if storage:
                    state.storage = storage
            except QuboApiError as err:
                _LOGGER.debug("Storage refresh failed for %s: %s", dev.name, err)

        # Ensure removed cameras stop timers
        for removed in set(self.states) - seen_uuids:
            self._cancel_state_timers(self.states.pop(removed))

        return self.states

    async def async_start_mqtt(self) -> None:
        """Start TLS MQTT listener using user_uuid + JWT access_token."""
        if not self.entry.options.get(CONF_ENABLE_MQTT, DEFAULT_ENABLE_MQTT):
            return
        if not self.states:
            return
        if self._mqtt is not None:
            return

        if self.client.tokens and self.client.tokens.is_expiring():
            try:
                await self.client.refresh_access_token()
            except QuboApiError as err:
                _LOGGER.warning("Token refresh before MQTT connect failed: %s", err)

        username = (
            self.entry.data.get(CONF_MQTT_USERNAME)
            or (self.client.tokens.user_uuid if self.client.tokens else None)
        )
        # Verified against Qubo MQTT broker: password is the account JWT access token
        password = (
            self.entry.data.get(CONF_MQTT_PASSWORD)
            or (self.client.tokens.access_token if self.client.tokens else None)
        )
        if not username or not password:
            _LOGGER.warning(
                "MQTT credentials unavailable; continuing with REST polling only"
            )
            return

        subs = [(s.device.unit_uuid, s.device.device_uuid) for s in self.states.values()]
        host = str(self.entry.data.get(CONF_MQTT_HOST, DEFAULT_MQTT_HOST))
        port = int(self.entry.data.get(CONF_MQTT_PORT, DEFAULT_MQTT_PORT))
        ssl_ctx = await self.hass.async_add_executor_job(ssl.create_default_context)

        def _on_mqtt_event(event: QuboMqttEvent) -> None:
            self.hass.loop.call_soon_threadsafe(self._process_mqtt_event, event)

        self._mqtt = QuboMqttClient(
            host=host,
            port=port,
            username=username,
            password=password,
            subscriptions=subs,
            on_event=_on_mqtt_event,
            ssl_context=ssl_ctx,
        )
        self._mqtt.start()

    @callback
    def _process_mqtt_event(self, event: QuboMqttEvent) -> None:
        """Apply incoming MQTT event on HA's event loop."""
        if not event.device_uuid or event.device_uuid not in self.states:
            return
        state = self.states[event.device_uuid]
        updated = False

        # Apply shadow attribute updates
        if event.attribute_updates:
            reported = state.shadow.setdefault("reported", {})
            for svc, attrs in event.attribute_updates.items():
                svc_bucket = reported.setdefault(svc, {})
                if isinstance(svc_bucket, dict):
                    attr_bucket = svc_bucket.setdefault("attributes", {})
                    if isinstance(attr_bucket, dict):
                        attr_bucket.update(attrs)
                        updated = True

        # Handle trigger events (motion, person, pet, baby crying, doorbell, etc.)
        if event.event_type:
            state.active_events[event.event_type] = True
            state.last_event_cause = event.cause or event.event_type
            state.last_event_time = datetime.now(timezone.utc)
            if event.recognized_uuid:
                state.last_recognized_uuid = event.recognized_uuid
            params = event.raw.get("parameters") or {}
            if isinstance(params, dict):
                snap = params.get("snapshotUrl") or params.get("thumbnailUrl")
                if snap:
                    state.last_snapshot_url = str(snap)
                tx = params.get("transactionId") or params.get("txId")
                if tx:
                    state.last_transaction_id = str(tx)
            self._schedule_event_clear(state, event.event_type)
            updated = True

            # Fire Home Assistant event bus notification
            self.hass.bus.async_fire(
                EVENT_QUBO_CAMERA,
                {
                    "device_uuid": event.device_uuid,
                    "device_name": state.device.name,
                    "model_code": state.device.model_code,
                    "service": event.service_name,
                    "event_name": event.event_name,
                    "cause": event.cause,
                    "event_type": event.event_type,
                    "recognized_uuid": event.recognized_uuid,
                },
            )

        if updated:
            self.async_set_updated_data(self.states)

    @callback
    def _schedule_event_clear(
        self, state: CameraRuntimeState, event_type: str
    ) -> None:
        existing = state.event_timers.pop(event_type, None)
        if existing:
            existing()

        @callback
        def _clear(_now: Any) -> None:
            state.event_timers.pop(event_type, None)
            state.active_events[event_type] = False
            self.async_set_updated_data(self.states)

        state.event_timers[event_type] = async_call_later(
            self.hass, max(5, self.motion_hold_seconds), _clear
        )

    @callback
    def _cancel_state_timers(self, state: CameraRuntimeState) -> None:
        for cancel in list(state.event_timers.values()):
            cancel()
        state.event_timers.clear()

    async def async_get_stream_url(
        self, device_uuid: str, *, force_refresh: bool = False
    ) -> str:
        """Return an active Wowza RTSPS URL, minting a new one if expired."""
        state = self.states[device_uuid]
        if (
            not force_refresh
            and state.stream_session is not None
            and not state.stream_session.is_expired()
        ):
            return state.stream_session.url
        if state.stream_session is not None:
            await self.client.stop_stream(state.device, state.stream_session)
        session = await self.client.start_stream(
            state.device,
            quality=self.stream_quality,
            stream_type_override=self.stream_type_override,
        )
        state.stream_session = session
        self.async_set_updated_data(self.states)
        return session.url

    async def async_stop_stream(self, device_uuid: str) -> None:
        state = self.states.get(device_uuid)
        if not state or not state.stream_session:
            return
        await self.client.stop_stream(state.device, state.stream_session)
        state.stream_session = None
        self.async_set_updated_data(self.states)

    async def async_check_onvif(self, device_uuid: str) -> dict[str, Any]:
        """Check firmware RTSP/ONVIF support for the camera's unit."""
        state = self.states[device_uuid]
        result = await self.client.get_rtsp_support(
            state.device.unit_uuid, state.device.device_uuid
        )
        state.onvif_support = result
        self.async_set_updated_data(self.states)
        return result

    async def async_shutdown(self) -> None:
        """Cleanly stop MQTT, timers, and active RTSPS streams."""
        if self._mqtt is not None:
            self._mqtt.stop()
            self._mqtt = None
        for state in self.states.values():
            self._cancel_state_timers(state)
            if state.stream_session is not None:
                await self.client.stop_stream(state.device, state.stream_session)
                state.stream_session = None
