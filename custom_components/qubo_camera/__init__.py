"""The Qubo Smart Camera integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import aiohttp_client, config_validation as cv, device_registry as dr

from .api import QuboCloudClient, QuboTokens
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_BASE_URL,
    CONF_REFRESH_TOKEN,
    CONF_SOURCE_DEVICE_ID,
    CONF_SUBSCRIBER_KEY,
    CONF_TOKEN_TYPE,
    CONF_USER_APP_ID,
    CONF_USER_UUID,
    DEFAULT_BASE_URL,
    DEFAULT_TOKEN_TYPE,
    DOMAIN,
    PLATFORMS,
    SERVICE_CHECK_ONVIF,
    SERVICE_PLAY_AUDIO,
    SERVICE_PLAY_TTS,
    SERVICE_REFRESH_STREAM,
    SERVICE_SET_SIREN,
    SERVICE_SET_SPOTLIGHT,
)
from .coordinator import QuboDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


def _resolve_device_targets(
    hass: HomeAssistant, call: ServiceCall
) -> list[tuple[QuboDataUpdateCoordinator, str]]:
    """Resolve explicit device_uuid or HA device_id targets to (coordinator, device_uuid)."""
    results: list[tuple[QuboDataUpdateCoordinator, str]] = []
    coordinators: dict[str, QuboDataUpdateCoordinator] = hass.data.get(DOMAIN, {})
    explicit_uuid = call.data.get("device_uuid")
    if explicit_uuid:
        for coord in coordinators.values():
            if explicit_uuid in coord.states:
                results.append((coord, explicit_uuid))
        return results

    device_id = call.data.get("device_id")
    if device_id:
        dev_reg = dr.async_get(hass)
        device = dev_reg.async_get(device_id)
        if device:
            for domain, ident in device.identifiers:
                if domain == DOMAIN:
                    for coord in coordinators.values():
                        if ident in coord.states:
                            results.append((coord, ident))
        return results

    # Fallback: apply to all cameras if no target specified
    for coord in coordinators.values():
        for dev_uuid in coord.states:
            results.append((coord, dev_uuid))
    return results


async def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_PLAY_TTS):
        return

    async def handle_play_tts(call: ServiceCall) -> None:
        message = call.data["message"]
        for coord, dev_uuid in _resolve_device_targets(hass, call):
            await coord.client.play_tts(coord.states[dev_uuid].device, message)

    async def handle_play_audio(call: ServiceCall) -> None:
        sound = call.data["sound"]
        for coord, dev_uuid in _resolve_device_targets(hass, call):
            await coord.client.play_audio(coord.states[dev_uuid].device, sound)

    async def handle_set_spotlight(call: ServiceCall) -> None:
        enabled = bool(call.data["enabled"])
        for coord, dev_uuid in _resolve_device_targets(hass, call):
            state = coord.states[dev_uuid]
            await coord.client.set_spotlight(state.device, enabled)
            state.spotlight_on = enabled
            coord.async_set_updated_data(coord.states)

    async def handle_set_siren(call: ServiceCall) -> None:
        enabled = bool(call.data["enabled"])
        for coord, dev_uuid in _resolve_device_targets(hass, call):
            state = coord.states[dev_uuid]
            await coord.client.set_siren(state.device, enabled)
            state.siren_on = enabled
            coord.async_set_updated_data(coord.states)

    async def handle_check_onvif(call: ServiceCall) -> None:
        for coord, dev_uuid in _resolve_device_targets(hass, call):
            await coord.async_check_onvif(dev_uuid)

    async def handle_refresh_stream(call: ServiceCall) -> None:
        for coord, dev_uuid in _resolve_device_targets(hass, call):
            await coord.async_get_stream_url(dev_uuid, force_refresh=True)

    target_fields: dict[Any, Any] = {
        vol.Optional("device_id"): cv.string,
        vol.Optional("device_uuid"): cv.string,
    }

    hass.services.async_register(
        DOMAIN,
        SERVICE_PLAY_TTS,
        handle_play_tts,
        schema=vol.Schema({**target_fields, vol.Required("message"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PLAY_AUDIO,
        handle_play_audio,
        schema=vol.Schema({**target_fields, vol.Required("sound"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_SPOTLIGHT,
        handle_set_spotlight,
        schema=vol.Schema({**target_fields, vol.Required("enabled"): cv.boolean}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_SIREN,
        handle_set_siren,
        schema=vol.Schema({**target_fields, vol.Required("enabled"): cv.boolean}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CHECK_ONVIF,
        handle_check_onvif,
        schema=vol.Schema(target_fields),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH_STREAM,
        handle_refresh_stream,
        schema=vol.Schema(target_fields),
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Qubo Smart Camera from a config entry."""
    session = aiohttp_client.async_get_clientsession(hass)
    tokens = QuboTokens(
        access_token=entry.data[CONF_ACCESS_TOKEN],
        refresh_token=entry.data.get(CONF_REFRESH_TOKEN),
        user_uuid=entry.data.get(CONF_USER_UUID),
    )
    client = QuboCloudClient(
        session,
        base_url=entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
        subscriber_key=entry.data.get(CONF_SUBSCRIBER_KEY) or None,
        token_type=entry.data.get(CONF_TOKEN_TYPE, DEFAULT_TOKEN_TYPE),
        source_device_id=entry.data.get(CONF_SOURCE_DEVICE_ID),
        user_app_id=entry.data.get(CONF_USER_APP_ID),
        tokens=tokens,
    )

    coordinator = QuboDataUpdateCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    await coordinator.async_start_mqtt()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await _async_register_services(hass)

    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    coordinator: QuboDataUpdateCoordinator | None = hass.data.get(DOMAIN, {}).pop(
        entry.entry_id, None
    )
    if coordinator is not None:
        await coordinator.async_shutdown()
    if not hass.data.get(DOMAIN):
        for svc in (
            SERVICE_PLAY_TTS,
            SERVICE_PLAY_AUDIO,
            SERVICE_SET_SPOTLIGHT,
            SERVICE_SET_SIREN,
            SERVICE_CHECK_ONVIF,
            SERVICE_REFRESH_STREAM,
        ):
            hass.services.async_remove(DOMAIN, svc)
    return unload_ok
