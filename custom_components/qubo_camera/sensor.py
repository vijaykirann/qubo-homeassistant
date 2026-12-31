"""Sensor platform for Qubo Smart Camera diagnostics and event telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, SIGNAL_STRENGTH_DECIBELS_MILLIWATT, UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import CameraRuntimeState, QuboDataUpdateCoordinator
from .entity import QuboEntity


def _storage_val(state: CameraRuntimeState, *keys: str) -> Any:
    data = state.storage.get("data") if isinstance(state.storage.get("data"), dict) else state.storage
    if not isinstance(data, dict):
        return None
    for key in keys:
        if key in data and data[key] is not None:
            return data[key]
    return None


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


@dataclass(frozen=True, kw_only=True)
class QuboSensorDescription(SensorEntityDescription):
    """Describe a Qubo camera diagnostic or telemetry sensor."""

    value_fn: Callable[[CameraRuntimeState, QuboDataUpdateCoordinator], Any]


SENSOR_DESCRIPTIONS: tuple[QuboSensorDescription, ...] = (
    QuboSensorDescription(
        key="last_event_cause",
        name="Last event",
        icon="mdi:bell-badge",
        value_fn=lambda s, _c: s.last_event_cause,
    ),
    QuboSensorDescription(
        key="last_event_time",
        name="Last event time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s, _c: s.last_event_time,
    ),
    QuboSensorDescription(
        key="last_recognized_uuid",
        name="Last recognized face ID",
        icon="mdi:face-recognition",
        value_fn=lambda s, _c: s.last_recognized_uuid,
    ),
    QuboSensorDescription(
        key="wifi_ssid",
        name="Wi-Fi SSID",
        icon="mdi:wifi",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: s.attr("wifiSettings", "SSIDName"),
    ),
    QuboSensorDescription(
        key="wifi_rssi",
        name="Wi-Fi signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: _safe_float(
            s.attr("wifiSettings", "signalStrength")
            or s.attr("wifiSettings", "rssi")
        ),
    ),
    QuboSensorDescription(
        key="lan_ip",
        name="LAN IP address",
        icon="mdi:ip-network",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: (
            s.attr("wifiSettings", "ipAddress")
            or s.attr("deviceInfo", "ipAddress")
            or s.attr("deviceInfo", "lanIp")
        ),
    ),
    QuboSensorDescription(
        key="sd_status",
        name="SD card status",
        icon="mdi:micro-sd",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: _storage_val(s, "status", "sdCardStatus", "state"),
    ),
    QuboSensorDescription(
        key="sd_free_mb",
        name="SD card free",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: _safe_float(
            _storage_val(s, "freeSpace", "freeSpaceMB", "free")
        ),
    ),
    QuboSensorDescription(
        key="sd_total_mb",
        name="SD card total",
        device_class=SensorDeviceClass.DATA_SIZE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfInformation.MEGABYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: _safe_float(
            _storage_val(s, "totalSpace", "totalSpaceMB", "total")
        ),
    ),
    QuboSensorDescription(
        key="mqtt_status",
        name="MQTT status",
        icon="mdi:access-point-network",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda _s, c: "connected" if c.mqtt_connected else "disconnected",
    ),
    QuboSensorDescription(
        key="onvif_support",
        name="ONVIF / RTSP support",
        icon="mdi:cctv",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s, _c: (
            str(s.onvif_support.get("status") or s.onvif_support.get("rtspSupported"))
            if s.onvif_support
            else ("visible_in_app" if s.device.capabilities.onvif_visible else "not_checked")
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: QuboDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[QuboSensorEntity] = []
    for dev_uuid in coordinator.states:
        for desc in SENSOR_DESCRIPTIONS:
            entities.append(QuboSensorEntity(coordinator, dev_uuid, desc))
    async_add_entities(entities)


class QuboSensorEntity(QuboEntity, SensorEntity):
    """Diagnostic or telemetry sensor for a Qubo camera."""

    entity_description: QuboSensorDescription

    def __init__(
        self,
        coordinator: QuboDataUpdateCoordinator,
        device_uuid: str,
        description: QuboSensorDescription,
    ) -> None:
        super().__init__(coordinator, device_uuid, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.runtime, self.coordinator)
