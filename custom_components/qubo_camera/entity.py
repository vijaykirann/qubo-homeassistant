"""Shared base entity for Qubo Smart Camera platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CameraRuntimeState, QuboDataUpdateCoordinator


class QuboEntity(CoordinatorEntity[QuboDataUpdateCoordinator]):
    """Base entity anchored to a discovered Qubo camera device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: QuboDataUpdateCoordinator,
        device_uuid: str,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self.device_uuid = device_uuid
        self._attr_unique_id = f"{device_uuid}_{key}"

    @property
    def runtime(self) -> CameraRuntimeState:
        return self.coordinator.states[self.device_uuid]

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.device_uuid in self.coordinator.states
        )

    @property
    def device_info(self) -> DeviceInfo:
        dev = self.runtime.device
        connections: set[tuple[str, str]] = set()
        if dev.mac_address:
            connections.add((CONNECTION_NETWORK_MAC, dev.mac_address))
        return DeviceInfo(
            identifiers={(DOMAIN, dev.device_uuid)},
            connections=connections,
            name=dev.name,
            manufacturer="Qubo (Hero Electronix)",
            model=f"{dev.capabilities.display_name} ({dev.model_code})",
            sw_version=dev.firmware_version,
        )
