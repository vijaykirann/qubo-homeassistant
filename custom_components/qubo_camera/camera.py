"""Camera platform for Qubo Smart Cameras (Cloud Wowza RTSPS)."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import QuboApiError, build_debug_stream_url
from .const import DOMAIN
from .coordinator import QuboDataUpdateCoordinator
from .entity import QuboEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: QuboDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        QuboCameraEntity(coordinator, dev_uuid)
        for dev_uuid in coordinator.states
    )


class QuboCameraEntity(QuboEntity, Camera):
    """Home Assistant camera entity backed by Qubo's cloud Wowza RTSPS relay."""

    _attr_name = None
    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_use_stream_for_stills = False

    def __init__(
        self,
        coordinator: QuboDataUpdateCoordinator,
        device_uuid: str,
    ) -> None:
        QuboEntity.__init__(self, coordinator, device_uuid, "camera")
        Camera.__init__(self)
        self._last_image: bytes | None = None
        # Qubo Wowza relay on port 443 requires TCP interleaved RTSP transport
        self.stream_options["rtsp_transport"] = "tcp"

    @property
    def is_on(self) -> bool:
        """Return True when cameraFunction.state is enabled (privacy mode OFF)."""
        cam_enabled = self.runtime.attr_bool("cameraFunction", "state")
        if cam_enabled is None:
            return True
        return cam_enabled

    @property
    def is_streaming(self) -> bool:
        session = self.runtime.stream_session
        return session is not None and not session.is_expired()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.runtime
        attrs: dict[str, Any] = {
            "model_code": state.device.model_code,
            "product_name": state.device.capabilities.product_name,
            "stream_device_type": state.device.capabilities.device_type,
            "rtsp_transport": "tcp",
            "stream_quality": self.coordinator.stream_quality,
            "last_event_cause": state.last_event_cause,
            "last_event_time": (
                state.last_event_time.isoformat() if state.last_event_time else None
            ),
            "onvif_ui_visible": state.device.capabilities.onvif_visible,
        }
        if state.stream_session:
            attrs["stream_url_redacted"] = build_debug_stream_url(
                state.stream_session.url
            )
            attrs["stream_expired"] = state.stream_session.is_expired()
        if state.onvif_support:
            attrs["rtsp_support_response"] = state.onvif_support
        return attrs

    async def stream_source(self) -> str | None:
        """Return an authenticated Wowza RTSPS URL for HA's stream worker."""
        try:
            url = await self.coordinator.async_get_stream_url(self.device_uuid)
            _LOGGER.debug(
                "Serving stream for %s: %s",
                self.runtime.device.name,
                build_debug_stream_url(url),
            )
            return url
        except QuboApiError as err:
            _LOGGER.error(
                "Failed to start Qubo stream for %s: %s",
                self.runtime.device.name,
                err,
            )
            return None

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """Return the latest event snapshot bytes if available."""
        state = self.runtime
        if state.last_snapshot_url or state.last_transaction_id:
            image = await self.coordinator.client.fetch_snapshot_bytes(
                state.device,
                transaction_id=state.last_transaction_id,
                url=state.last_snapshot_url,
            )
            if image:
                self._last_image = image
        return self._last_image

    async def async_turn_on(self) -> None:
        """Disable privacy mode to turn camera feed on."""
        await self.coordinator.client.set_privacy_mode(self.runtime.device, False)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self) -> None:
        """Enable privacy mode and tear down active stream."""
        await self.coordinator.async_stop_stream(self.device_uuid)
        await self.coordinator.client.set_privacy_mode(self.runtime.device, True)
        await self.coordinator.async_request_refresh()
