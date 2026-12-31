"""Binary sensor platform for real-time Qubo camera events & connectivity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import CameraRuntimeState, QuboDataUpdateCoordinator
from .entity import QuboEntity
from .models import CameraCapabilities


@dataclass(frozen=True, kw_only=True)
class QuboBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a Qubo camera binary sensor."""

    event_key: str | None = None
    supported_fn: Callable[[CameraCapabilities], bool] = lambda _c: True
    value_fn: Callable[[CameraRuntimeState], bool | None] | None = None


BINARY_SENSOR_DESCRIPTIONS: tuple[QuboBinarySensorDescription, ...] = (
    QuboBinarySensorDescription(
        key="online",
        name="Online",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.device.online,
    ),
    QuboBinarySensorDescription(
        key="motion",
        name="Motion",
        device_class=BinarySensorDeviceClass.MOTION,
        event_key="motion",
    ),
    QuboBinarySensorDescription(
        key="person",
        name="Person",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        icon="mdi:human",
        event_key="person",
    ),
    QuboBinarySensorDescription(
        key="pet",
        name="Pet",
        device_class=BinarySensorDeviceClass.MOTION,
        icon="mdi:paw",
        event_key="pet",
    ),
    QuboBinarySensorDescription(
        key="breach",
        name="Breach",
        device_class=BinarySensorDeviceClass.SAFETY,
        icon="mdi:shield-alert",
        event_key="breach",
    ),
    QuboBinarySensorDescription(
        key="obstruction",
        name="Obstruction",
        device_class=BinarySensorDeviceClass.TAMPER,
        event_key="obstruction",
    ),
    QuboBinarySensorDescription(
        key="car_entered",
        name="Car entered zone",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        icon="mdi:car-arrow-right",
        event_key="car_entered",
        supported_fn=lambda c: c.is_outdoor,
    ),
    QuboBinarySensorDescription(
        key="car_exited",
        name="Car exited zone",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        icon="mdi:car-arrow-left",
        event_key="car_exited",
        supported_fn=lambda c: c.is_outdoor,
    ),
    QuboBinarySensorDescription(
        key="doorbell_ring",
        name="Doorbell ring",
        device_class=BinarySensorDeviceClass.SOUND,
        icon="mdi:doorbell-video",
        event_key="doorbell_ring",
        supported_fn=lambda c: c.is_doorbell,
    ),
    QuboBinarySensorDescription(
        key="tamper",
        name="Tamper",
        device_class=BinarySensorDeviceClass.TAMPER,
        event_key="tamper",
        supported_fn=lambda c: c.is_doorbell or c.tamper_alerts,
    ),
    QuboBinarySensorDescription(
        key="baby_crying",
        name="Baby crying",
        device_class=BinarySensorDeviceClass.SOUND,
        icon="mdi:baby-face-outline",
        event_key="baby_crying",
        supported_fn=lambda c: c.is_baby or c.baby_monitoring,
    ),
    QuboBinarySensorDescription(
        key="baby_out_of_cradle",
        name="Baby out of cradle",
        device_class=BinarySensorDeviceClass.SAFETY,
        event_key="baby_out_of_cradle",
        supported_fn=lambda c: c.is_baby or c.baby_monitoring,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: QuboDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[QuboBinarySensorEntity] = []
    for dev_uuid, state in coordinator.states.items():
        for desc in BINARY_SENSOR_DESCRIPTIONS:
            if desc.supported_fn(state.device.capabilities):
                entities.append(QuboBinarySensorEntity(coordinator, dev_uuid, desc))
    async_add_entities(entities)


class QuboBinarySensorEntity(QuboEntity, BinarySensorEntity):
    """Qubo camera binary sensor backed by shadow & MQTT event timers."""

    entity_description: QuboBinarySensorDescription

    def __init__(
        self,
        coordinator: QuboDataUpdateCoordinator,
        device_uuid: str,
        description: QuboBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, device_uuid, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(self.runtime)
        if self.entity_description.event_key:
            return bool(
                self.runtime.active_events.get(self.entity_description.event_key, False)
            )
        return False
