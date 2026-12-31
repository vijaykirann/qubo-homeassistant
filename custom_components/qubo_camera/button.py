"""Button platform for Qubo Smart Camera actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import QuboDataUpdateCoordinator
from .entity import QuboEntity


@dataclass(frozen=True, kw_only=True)
class QuboButtonDescription(ButtonEntityDescription):
    """Describe an action button for a Qubo camera."""

    press_fn: Callable[[QuboDataUpdateCoordinator, str], Awaitable[Any]]


BUTTON_DESCRIPTIONS: tuple[QuboButtonDescription, ...] = (
    QuboButtonDescription(
        key="reboot",
        name="Restart camera",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda coord, uuid: coord.client.reboot_device(
            coord.states[uuid].device
        ),
    ),
    QuboButtonDescription(
        key="refresh",
        name="Refresh state",
        icon="mdi:refresh",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda coord, _uuid: coord.async_request_refresh(),
    ),
    QuboButtonDescription(
        key="trigger_siren",
        name="Trigger siren",
        icon="mdi:bullhorn",
        press_fn=lambda coord, uuid: coord.client.set_siren(
            coord.states[uuid].device, True
        ),
    ),
    QuboButtonDescription(
        key="stop_siren",
        name="Stop siren",
        icon="mdi:volume-off",
        press_fn=lambda coord, uuid: coord.client.set_siren(
            coord.states[uuid].device, False
        ),
    ),
    QuboButtonDescription(
        key="stop_stream",
        name="Stop live stream",
        icon="mdi:video-off",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda coord, uuid: coord.async_stop_stream(uuid),
    ),
    QuboButtonDescription(
        key="check_onvif",
        name="Check ONVIF / RTSP support",
        icon="mdi:cctv",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda coord, uuid: coord.async_check_onvif(uuid),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: QuboDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[QuboButtonEntity] = []
    for dev_uuid in coordinator.states:
        for desc in BUTTON_DESCRIPTIONS:
            entities.append(QuboButtonEntity(coordinator, dev_uuid, desc))
    async_add_entities(entities)


class QuboButtonEntity(QuboEntity, ButtonEntity):
    """Action button for a Qubo camera."""

    entity_description: QuboButtonDescription

    def __init__(
        self,
        coordinator: QuboDataUpdateCoordinator,
        device_uuid: str,
        description: QuboButtonDescription,
    ) -> None:
        super().__init__(coordinator, device_uuid, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        await self.entity_description.press_fn(self.coordinator, self.device_uuid)
