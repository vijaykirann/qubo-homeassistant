"""Switch platform for Qubo Smart Camera controls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import QuboCloudClient, QuboDevice
from .const import DOMAIN
from .coordinator import CameraRuntimeState, QuboDataUpdateCoordinator
from .entity import QuboEntity
from .models import CameraCapabilities


@dataclass(frozen=True, kw_only=True)
class QuboSwitchDescription(SwitchEntityDescription):
    """Describe a capability-gated Qubo camera switch."""

    supported_fn: Callable[[CameraCapabilities], bool]
    value_fn: Callable[[CameraRuntimeState], bool | None]
    set_fn: Callable[[QuboCloudClient, QuboDevice, bool], Awaitable[Any]]
    optimistic_fn: Callable[[CameraRuntimeState, bool], None] | None = None


def _set_state_optimistic(
    service: str, attr: str, true_val: str = "enable", false_val: str = "disable"
) -> Callable[[CameraRuntimeState, bool], None]:
    def _apply(state: CameraRuntimeState, val: bool) -> None:
        reported = state.shadow.setdefault("reported", {})
        svc = reported.setdefault(service, {})
        attrs = svc.setdefault("attributes", {})
        attrs[attr] = true_val if val else false_val

    return _apply


def _set_spotlight_optimistic(state: CameraRuntimeState, val: bool) -> None:
    state.spotlight_on = val


SWITCH_DESCRIPTIONS: tuple[QuboSwitchDescription, ...] = (
    QuboSwitchDescription(
        key="privacy_mode",
        name="Privacy mode",
        icon="mdi:eye-off",
        supported_fn=lambda c: c.privacy_mode,
        value_fn=lambda s: (
            None
            if s.attr_bool("cameraFunction", "state") is None
            else not s.attr_bool("cameraFunction", "state")
        ),
        set_fn=lambda cl, dev, v: cl.set_privacy_mode(dev, v),
        optimistic_fn=_set_state_optimistic("cameraFunction", "state", "disable", "enable"),
    ),
    QuboSwitchDescription(
        key="ai_detection",
        name="AI detection & recording",
        icon="mdi:motion-sensor",
        supported_fn=lambda c: c.ai_detection,
        value_fn=lambda s: s.attr_bool(
            "aisettingvdb" if s.device.capabilities.is_doorbell else "aisetting",
            "state",
        ),
        set_fn=lambda cl, dev, v: cl.set_ai_detection(dev, v),
    ),
    QuboSwitchDescription(
        key="spotlight",
        name="Spotlight",
        icon="mdi:spotlight-beam",
        supported_fn=lambda c: c.spotlight,
        value_fn=lambda s: s.spotlight_on,
        set_fn=lambda cl, dev, v: cl.set_spotlight(dev, v),
        optimistic_fn=_set_spotlight_optimistic,
    ),
    QuboSwitchDescription(
        key="intruder_alarm",
        name="Intruder alarm",
        icon="mdi:alarm-light",
        supported_fn=lambda c: c.intruder_alarm,
        value_fn=lambda s: s.attr_bool("intruderAlarmControl", "intruderAlarm"),
        set_fn=lambda cl, dev, v: cl.set_intruder_alarm(dev, v),
        optimistic_fn=_set_state_optimistic("intruderAlarmControl", "intruderAlarm"),
    ),
    QuboSwitchDescription(
        key="recording_led",
        name="Recording LED",
        icon="mdi:led-on",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.recording_led,
        value_fn=lambda s: s.attr_bool("recordingConfig", "LEDState"),
        set_fn=lambda cl, dev, v: cl.set_recording_led(dev, v),
        optimistic_fn=_set_state_optimistic("recordingConfig", "LEDState"),
    ),
    QuboSwitchDescription(
        key="rotate_image",
        name="Rotate image 180°",
        icon="mdi:rotate-180",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.rotate_image,
        value_fn=lambda s: (str(s.attr("videoRotation", "rotation")) == "180")
        if s.attr("videoRotation", "rotation") is not None
        else None,
        set_fn=lambda cl, dev, v: cl.set_rotation(dev, v),
        optimistic_fn=_set_state_optimistic("videoRotation", "rotation", "180", "0"),
    ),
    QuboSwitchDescription(
        key="wdr",
        name="WDR",
        icon="mdi:contrast-circle",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.wdr,
        value_fn=lambda s: s.attr_bool("wdrModeState", "state"),
        set_fn=lambda cl, dev, v: cl.set_wdr(dev, v),
        optimistic_fn=_set_state_optimistic("wdrModeState", "state"),
    ),
    QuboSwitchDescription(
        key="audio_boost",
        name="Audio boost",
        icon="mdi:volume-high",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.audio_boost,
        value_fn=lambda s: s.attr_bool("audioBoost", "audioBoost"),
        set_fn=lambda cl, dev, v: cl.set_audio_boost(dev, v),
        optimistic_fn=_set_state_optimistic("audioBoost", "audioBoost"),
    ),
    QuboSwitchDescription(
        key="motion_tracking",
        name="Motion tracking",
        icon="mdi:target-account",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.motion_tracking,
        value_fn=lambda s: s.attr_bool("motionTracking", "enabled"),
        set_fn=lambda cl, dev, v: cl.set_motion_tracking(dev, v),
        optimistic_fn=_set_state_optimistic("motionTracking", "enabled", "true", "false"),
    ),
    QuboSwitchDescription(
        key="baby_monitoring",
        name="Baby crying detection",
        icon="mdi:baby-face-outline",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.baby_monitoring,
        value_fn=lambda s: s.attr_bool("babyMonitoring", "state"),
        set_fn=lambda cl, dev, v: cl.set_baby_monitoring(dev, v),
        optimistic_fn=_set_state_optimistic("babyMonitoring", "state"),
    ),
    QuboSwitchDescription(
        key="tamper_alerts",
        name="Tamper alerts",
        icon="mdi:shield-alert",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.tamper_alerts,
        value_fn=lambda s: s.attr_bool("tamperMonitoring", "enabled"),
        set_fn=lambda cl, dev, v: cl.set_tamper_alerts(dev, v),
        optimistic_fn=_set_state_optimistic("tamperMonitoring", "enabled", "true", "false"),
    ),
    QuboSwitchDescription(
        key="doorbell_dnd",
        name="Doorbell DND",
        icon="mdi:bell-off",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.doorbell_dnd,
        value_fn=lambda s: s.attr_bool("doorbell", "dndEnabled"),
        set_fn=lambda cl, dev, v: cl.set_doorbell_dnd(dev, v),
        optimistic_fn=_set_state_optimistic("doorbell", "dndEnabled", "true", "false"),
    ),
    QuboSwitchDescription(
        key="doorbell_chime",
        name="Doorbell chime",
        icon="mdi:bell-ring",
        entity_category=EntityCategory.CONFIG,
        supported_fn=lambda c: c.doorbell_dnd,
        value_fn=lambda s: s.attr_bool("doorbell", "dndConfigChimeBellEnabled"),
        set_fn=lambda cl, dev, v: cl.set_doorbell_chime(dev, v),
        optimistic_fn=_set_state_optimistic(
            "doorbell", "dndConfigChimeBellEnabled", "true", "false"
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: QuboDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[QuboSwitchEntity] = []
    for dev_uuid, state in coordinator.states.items():
        for desc in SWITCH_DESCRIPTIONS:
            if desc.supported_fn(state.device.capabilities):
                entities.append(QuboSwitchEntity(coordinator, dev_uuid, desc))
    async_add_entities(entities)


class QuboSwitchEntity(QuboEntity, SwitchEntity):
    """Generic capability-driven Qubo camera switch."""

    entity_description: QuboSwitchDescription

    def __init__(
        self,
        coordinator: QuboDataUpdateCoordinator,
        device_uuid: str,
        description: QuboSwitchDescription,
    ) -> None:
        super().__init__(coordinator, device_uuid, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.runtime)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.entity_description.set_fn(
            self.coordinator.client, self.runtime.device, True
        )
        if self.entity_description.optimistic_fn:
            self.entity_description.optimistic_fn(self.runtime, True)
            self.coordinator.async_set_updated_data(self.coordinator.states)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.entity_description.set_fn(
            self.coordinator.client, self.runtime.device, False
        )
        if self.entity_description.optimistic_fn:
            self.entity_description.optimistic_fn(self.runtime, False)
            self.coordinator.async_set_updated_data(self.coordinator.states)
