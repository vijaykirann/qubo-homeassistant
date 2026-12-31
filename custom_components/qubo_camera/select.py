"""Select platform for Qubo Smart Camera settings (night vision, anti-flicker)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ANTI_FLICKER_OPTIONS,
    ANTI_FLICKER_REVERSE,
    DOMAIN,
    NIGHT_MODE_OPTIONS,
)
from .coordinator import QuboDataUpdateCoordinator
from .entity import QuboEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: QuboDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SelectEntity] = []
    for dev_uuid, state in coordinator.states.items():
        caps = state.device.capabilities
        if caps.night_mode_attr:
            entities.append(QuboNightVisionSelect(coordinator, dev_uuid))
        if caps.anti_flicker:
            entities.append(QuboAntiFlickerSelect(coordinator, dev_uuid))
    async_add_entities(entities)


class QuboNightVisionSelect(QuboEntity, SelectEntity):
    """Select night vision mode (bulletCamNightMode or mpc_nightMode)."""

    _attr_name = "Night vision"
    _attr_icon = "mdi:weather-night"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = NIGHT_MODE_OPTIONS

    def __init__(
        self, coordinator: QuboDataUpdateCoordinator, device_uuid: str
    ) -> None:
        super().__init__(coordinator, device_uuid, "night_vision")

    @property
    def current_option(self) -> str | None:
        attr = self.runtime.device.capabilities.night_mode_attr or "bulletCamNightMode"
        val = self.runtime.attr("nightModeControl", attr)
        if val is None:
            return None
        low = str(val).strip().lower()
        if low in ("auto", "2"):
            return "auto"
        if low in ("true", "on", "enable", "1", "ir", "night"):
            return "on"
        if low in ("false", "off", "disable", "0", "day"):
            return "off"
        return low if low in NIGHT_MODE_OPTIONS else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.client.set_night_mode(self.runtime.device, option)
        attr = self.runtime.device.capabilities.night_mode_attr or "bulletCamNightMode"
        self.runtime.shadow.setdefault("reported", {}).setdefault(
            "nightModeControl", {}
        ).setdefault("attributes", {})[attr] = option
        self.coordinator.async_set_updated_data(self.coordinator.states)


class QuboAntiFlickerSelect(QuboEntity, SelectEntity):
    """Select anti-flicker frequency (off / 50Hz / 60Hz)."""

    _attr_name = "Anti-flicker"
    _attr_icon = "mdi:sine-wave"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(ANTI_FLICKER_OPTIONS.values())

    def __init__(
        self, coordinator: QuboDataUpdateCoordinator, device_uuid: str
    ) -> None:
        super().__init__(coordinator, device_uuid, "anti_flicker")

    @property
    def current_option(self) -> str | None:
        val = self.runtime.attr("antiFlickerControl", "configValue")
        if val is None:
            return None
        return ANTI_FLICKER_OPTIONS.get(str(val).strip())

    async def async_select_option(self, option: str) -> None:
        code = ANTI_FLICKER_REVERSE[option]
        await self.coordinator.client.set_anti_flicker(self.runtime.device, code)
        self.runtime.shadow.setdefault("reported", {}).setdefault(
            "antiFlickerControl", {}
        ).setdefault("attributes", {})["configValue"] = code
        self.coordinator.async_set_updated_data(self.coordinator.states)
