"""Self-contained TLS MQTT client for real-time Qubo camera events."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import ssl
from typing import Any, Callable
import uuid

import paho.mqtt.client as mqtt

from .const import (
    ALL_EVENT_CAUSES,
    DEFAULT_MQTT_HOST,
    DEFAULT_MQTT_PORT,
    MQTT_MONITOR_TOPIC,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class QuboMqttEvent:
    """Normalized real-time event parsed from a Qubo MQTT message."""

    topic: str
    unit_uuid: str | None = None
    device_uuid: str | None = None
    service_name: str | None = None
    event_name: str | None = None
    cause: str | None = None
    event_type: str | None = None
    recognized_uuid: str | None = None
    attribute_updates: dict[str, dict[str, Any]] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


def parse_mqtt_message(topic: str, payload: bytes | str) -> QuboMqttEvent | None:
    """Parse a raw Qubo MQTT payload into a normalized QuboMqttEvent.

    Handles topic shape: /monitor/{unit_uuid}/{device_uuid}[/...]
    and payload shapes seen in Qubo v3.3.76 native libraries & triggers JSON:
      - {"serviceName": "recordingControl", "eventName": "stateChanged",
         "parameters": {"cause": "MOTION_DETECTED", ...}}
      - {"serviceName": "ooiService", "eventName": "ooiStateChanged",
         "parameters": {"recognizedUUID": "...", "lastActivity": "Inert"}}
      - {"serviceName": "tamperMonitoring", "eventName": "tampered", ...}
      - Shadow delta dicts: {"cameraFunction": {"attributes": {"state": "enable"}}}
    """
    try:
        text = payload.decode("utf-8", errors="replace") if isinstance(payload, bytes) else payload
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    parts = [p for p in topic.split("/") if p]
    unit_uuid: str | None = None
    device_uuid: str | None = None
    if len(parts) >= 3 and parts[0] == "monitor":
        unit_uuid = parts[1]
        device_uuid = parts[2]

    unit_uuid = str(data.get("unitUUID") or data.get("unitUuid") or unit_uuid or "") or None
    device_uuid = (
        str(data.get("deviceUUID") or data.get("deviceUuid") or device_uuid or "") or None
    )

    service_name = data.get("serviceName") or data.get("service")
    event_name = data.get("eventName") or data.get("event")
    params = data.get("parameters") or data.get("params") or data.get("attributes") or {}
    if not isinstance(params, dict):
        params = {}

    cause = params.get("cause") or data.get("cause")
    cause_str = str(cause) if cause is not None else None
    event_type = ALL_EVENT_CAUSES.get(cause_str) if cause_str else None

    recognized_uuid = params.get("recognizedUUID") or data.get("recognizedUUID")
    if service_name == "tamperMonitoring" and (event_name == "tampered" or not event_type):
        event_type = "tamper"
    elif service_name == "ooiService" and recognized_uuid:
        event_type = "face_recognized"
    elif service_name == "ooiService" and params.get("objectTypeFirst") == "Pet":
        event_type = "pet"

    # Extract shadow attribute updates if present
    attribute_updates: dict[str, dict[str, Any]] = {}
    if service_name and isinstance(data.get("attributes"), dict):
        attribute_updates[str(service_name)] = dict(data["attributes"])
    else:
        for key, val in data.items():
            if isinstance(val, dict) and isinstance(val.get("attributes"), dict):
                attribute_updates[key] = dict(val["attributes"])
            elif isinstance(val, dict) and key in (
                "cameraFunction",
                "aisetting",
                "aisettingvdb",
                "recordingConfig",
                "nightModeControl",
                "motionTracking",
                "videoRotation",
                "wdrModeState",
                "antiFlickerControl",
                "audioBoost",
                "intruderAlarmControl",
                "babyMonitoring",
                "tamperMonitoring",
                "doorbell",
                "spotLight",
            ):
                attribute_updates[key] = dict(val)

    return QuboMqttEvent(
        topic=topic,
        unit_uuid=unit_uuid,
        device_uuid=device_uuid,
        service_name=str(service_name) if service_name else None,
        event_name=str(event_name) if event_name else None,
        cause=cause_str,
        event_type=event_type,
        recognized_uuid=str(recognized_uuid) if recognized_uuid else None,
        attribute_updates=attribute_updates,
        raw=data,
    )


class QuboMqttClient:
    """Thread-backed TLS MQTT subscriber for Qubo real-time camera telemetry."""

    def __init__(
        self,
        *,
        host: str = DEFAULT_MQTT_HOST,
        port: int = DEFAULT_MQTT_PORT,
        username: str | None = None,
        password: str | None = None,
        client_id: str | None = None,
        subscriptions: list[tuple[str, str]] | None = None,
        on_event: Callable[[QuboMqttEvent], None] | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._client_id = client_id or f"ha-qubo-{uuid.uuid4().hex[:12]}"
        self._subscriptions = subscriptions or []
        self._on_event = on_event
        self._connected = False
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=self._client_id,
            protocol=mqtt.MQTTv311,
        )
        if self._username:
            self._client.username_pw_set(self._username, self._password)
        if ssl_context is not None:
            self._client.tls_set_context(ssl_context)
        else:
            self._client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
        self._client.reconnect_delay_set(min_delay=2, max_delay=60)
        self._client.on_connect = self._handle_connect
        self._client.on_disconnect = self._handle_disconnect
        self._client.on_message = self._handle_message

    @property
    def connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        """Connect asynchronously and run MQTT network loop on background thread."""
        _LOGGER.debug("Connecting to Qubo MQTT broker %s:%s", self._host, self._port)
        self._client.connect_async(self._host, self._port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        """Disconnect cleanly and stop the background loop."""
        try:
            self._client.disconnect()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._client.loop_stop()
        except Exception:  # noqa: BLE001
            pass
        self._connected = False

    def _handle_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        if getattr(reason_code, "is_failure", False) or (
            isinstance(reason_code, int) and reason_code != 0
        ):
            _LOGGER.warning("Qubo MQTT connection failed: %s", reason_code)
            self._connected = False
            return
        self._connected = True
        _LOGGER.info("Connected to Qubo MQTT broker %s:%s", self._host, self._port)
        for unit_uuid, device_uuid in self._subscriptions:
            topic = MQTT_MONITOR_TOPIC.format(
                unit_uuid=unit_uuid, device_uuid=device_uuid
            )
            client.subscribe(topic, qos=1)
            _LOGGER.debug("Subscribed to Qubo MQTT topic %s", topic)

    def _handle_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        self._connected = False
        _LOGGER.debug("Disconnected from Qubo MQTT broker: %s", reason_code)

    def _handle_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        event = parse_mqtt_message(msg.topic, msg.payload)
        if event is None:
            return
        if self._on_event:
            self._on_event(event)
