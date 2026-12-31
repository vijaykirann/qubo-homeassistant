"""Camera model capability registry derived from Qubo APK v3.3.76 assets.

Covers all 28 camera models from assets/app/device/*_Device.json and
assets/app/services-configuration/*_Services.json, with Bullet / Outdoor
cameras (HCO01–HCO07) configured as first-class profiles.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CameraCapabilities:
    """Feature capability flags for a Qubo camera model."""

    model_code: str
    product_name: str
    display_name: str
    device_type: str  # Stream manager query param: OSC, MPC, BMC, ptzCamera
    is_outdoor: bool = False
    is_bullet: bool = False
    is_ptz: bool = False
    is_doorbell: bool = False
    is_baby: bool = False
    is_4g: bool = False
    privacy_mode: bool = True
    ai_detection: bool = True
    recording_led: bool = True
    rotate_image: bool = True
    night_mode_attr: str | None = None  # "bulletCamNightMode" or "mpc_nightMode"
    spotlight: bool = False
    intruder_alarm: bool = False
    siren: bool = True
    tts: bool = True
    wdr: bool = False
    anti_flicker: bool = False
    audio_boost: bool = False
    motion_tracking: bool = False
    baby_monitoring: bool = False
    tamper_alerts: bool = False
    doorbell_dnd: bool = False
    onvif_visible: bool = False
    reboot: bool = True


# First-class Bullet / Outdoor camera profiles (HCO01–HCO07)
# Source: assets/app/device/HCO*_Device.json & services-configuration/HCO*_Services.json
_OUTDOOR_MODELS: dict[str, CameraCapabilities] = {
    "HCO01": CameraCapabilities(
        model_code="HCO01",
        product_name="outdoorCamera",
        display_name="Outdoor Camera",
        device_type="OSC",
        is_outdoor=True,
        night_mode_attr="mpc_nightMode",
        audio_boost=True,
        onvif_visible=True,
    ),
    "HCO04": CameraCapabilities(
        model_code="HCO04",
        product_name="bulletOutdoorCamera",
        display_name="Outdoor Camera Q200",
        device_type="OSC",
        is_outdoor=True,
        is_bullet=True,
        night_mode_attr="bulletCamNightMode",
        spotlight=True,
        intruder_alarm=True,
        audio_boost=False,
        onvif_visible=False,
    ),
    "HCO05": CameraCapabilities(
        # Commissioning/UI assets exist without HCO05_Device.json in v3.3.76;
        # inherit the closest bullet outdoor profile (HCO04).
        model_code="HCO05",
        product_name="bulletOutdoorCamera",
        display_name="Outdoor Bullet Camera (HCO05)",
        device_type="OSC",
        is_outdoor=True,
        is_bullet=True,
        night_mode_attr="bulletCamNightMode",
        spotlight=True,
        intruder_alarm=True,
        onvif_visible=False,
    ),
    "HCO06": CameraCapabilities(
        model_code="HCO06",
        product_name="bulletcam2K4MP",
        display_name="Bullet Cam 2K",
        device_type="OSC",
        is_outdoor=True,
        is_bullet=True,
        recording_led=False,
        night_mode_attr="bulletCamNightMode",
        spotlight=True,
        intruder_alarm=True,
        wdr=True,
        anti_flicker=True,
        onvif_visible=False,
    ),
    "HCO07": CameraCapabilities(
        model_code="HCO07",
        product_name="bulletcamPan2K4MP",
        display_name="Bullet Cam Pan 2K",
        device_type="OSC",
        is_outdoor=True,
        is_bullet=True,
        is_ptz=True,
        recording_led=False,
        night_mode_attr="bulletCamNightMode",
        spotlight=True,
        intruder_alarm=True,
        wdr=True,
        anti_flicker=True,
        onvif_visible=False,
    ),
}

# Indoor, Baby, Multipurpose cameras
_INDOOR_MODELS: dict[str, CameraCapabilities] = {
    "HCB01": CameraCapabilities(
        model_code="HCB01",
        product_name="babyMonitoringCamera",
        display_name="Baby Monitoring Camera",
        device_type="BMC",
        is_baby=True,
        baby_monitoring=True,
        onvif_visible=True,
    ),
    "HCI01": CameraCapabilities(
        model_code="HCI01",
        product_name="indoorCamera",
        display_name="Indoor Camera",
        device_type="MPC",
        rotate_image=False,
        baby_monitoring=True,
    ),
    "HCM01": CameraCapabilities(
        model_code="HCM01",
        product_name="multipurposeCamera",
        display_name="Home Security Camera",
        device_type="MPC",
        night_mode_attr="mpc_nightMode",
        audio_boost=True,
        onvif_visible=True,
    ),
}

# Video Doorbells (HCD01, HCD04, HCD05)
_DOORBELL_MODELS: dict[str, CameraCapabilities] = {
    "HCD01": CameraCapabilities(
        model_code="HCD01",
        product_name="videoDoorbell",
        display_name="Video Doorbell",
        device_type="MPC",
        is_doorbell=True,
        rotate_image=False,
        recording_led=False,
        doorbell_dnd=True,
        tamper_alerts=True,
    ),
    "HCD04": CameraCapabilities(
        model_code="HCD04",
        product_name="videoDoorbellPro",
        display_name="Video Doorbell Pro",
        device_type="MPC",
        is_doorbell=True,
        rotate_image=False,
        recording_led=False,
        doorbell_dnd=True,
        tamper_alerts=True,
    ),
    "HCD05": CameraCapabilities(
        model_code="HCD05",
        product_name="videoDoorbellProWifi",
        display_name="Video Doorbell 2025",
        device_type="MPC",
        is_doorbell=True,
        rotate_image=False,
        recording_led=False,
        doorbell_dnd=True,
        tamper_alerts=True,
    ),
}


def _ptz_profile(
    model_code: str,
    product_name: str,
    display_name: str,
    *,
    is_outdoor: bool = False,
    is_bullet: bool = False,
    is_baby: bool = False,
    is_4g: bool = False,
    pro: bool = False,
) -> CameraCapabilities:
    return CameraCapabilities(
        model_code=model_code,
        product_name=product_name,
        display_name=display_name,
        device_type="OSC" if is_outdoor else ("BMC" if is_baby else "ptzCamera"),
        is_outdoor=is_outdoor,
        is_bullet=is_bullet,
        is_ptz=True,
        is_baby=is_baby,
        is_4g=is_4g,
        night_mode_attr="mpc_nightMode",
        intruder_alarm=pro,
        wdr=pro,
        anti_flicker=pro,
        audio_boost=True,
        motion_tracking=True,
        baby_monitoring=is_baby,
        onvif_visible=True,
    )


_PTZ_MODELS: dict[str, CameraCapabilities] = {
    "HCP01": _ptz_profile("HCP01", "ptzCamera", "Cam 360"),
    "HCP02": _ptz_profile("HCP02", "ptzeCamera", "Cam 360 Ultra"),
    "HCP03": _ptz_profile("HCP03", "ptzSkirtCamera", "Cam 360 Q100"),
    "HCP04": _ptz_profile("HCP04", "ptze2kCamera", "Cam 360 2K"),
    "HCP05": _ptz_profile("HCP05", "ptzCamera", "Cam 360"),
    "HCP06": _ptz_profile("HCP06", "ptzCamera3MP", "Cam 360 3MP"),
    "HCP07": _ptz_profile("HCP07", "ptzCameraQ1003MP", "Cam 360 Q100 3MP"),
    "HCP10": _ptz_profile("HCP10", "cam3602K4MP", "Cam 360 Pro 2K", pro=True),
    "HCP11": _ptz_profile(
        "HCP11", "outdoorCam3602K4MP", "Outdoor Cam 360", is_outdoor=True, pro=True
    ),
    "HCP12": _ptz_profile("HCP12", "ptzCamera3MP", "Cam 360 2K Prime"),
    "HCP14": _ptz_profile("HCP14", "ptzCamera3MP", "Cam 360 3MP", pro=True),
    "HCP15": _ptz_profile("HCP15", "ptzCamera3MP", "Cam 360 2K Prime", pro=True),
    "HCP16": _ptz_profile("HCP16", "ptzCameraQ1003MP", "Cam 360 Q100 3MP", pro=True),
    "HCP17": _ptz_profile("HCP17", "ptzCamera3MP", "Cam 360 3MP", pro=True),
    "HCP18": _ptz_profile(
        "HCP18", "cam360BabyMonitoring", "Cam 360 Baby Cam", is_baby=True, pro=True
    ),
    "HCP19": _ptz_profile(
        "HCP19", "cam360BabyMonitoring", "Cam 360 Baby Cam", is_baby=True, pro=True
    ),
    "HCP21": _ptz_profile(
        "HCP21",
        "outdoorCam360Pro4G",
        "Outdoor Cam 360 Pro 4G",
        is_outdoor=True,
        is_4g=True,
        pro=True,
    ),
    "HCP22": _ptz_profile(
        "HCP22",
        "bulletCamPro1804G",
        "Bullet Cam Pro 180 4G",
        is_outdoor=True,
        is_bullet=True,
        is_4g=True,
        pro=True,
    ),
}

CAMERA_MODELS: dict[str, CameraCapabilities] = {
    **_OUTDOOR_MODELS,
    **_INDOOR_MODELS,
    **_DOORBELL_MODELS,
    **_PTZ_MODELS,
}

CAMERA_MODEL_PREFIXES = ("HCO", "HCP", "HCD", "HCI", "HCB", "HCM")


def is_camera_model(model_code: str | None) -> bool:
    """Return True if the model code identifies a Qubo camera or doorbell."""
    if not model_code:
        return False
    upper = model_code.strip().upper()
    return upper in CAMERA_MODELS or upper.startswith(CAMERA_MODEL_PREFIXES)


def get_capabilities(model_code: str | None) -> CameraCapabilities:
    """Look up camera capabilities with sensible fallback by prefix."""
    upper = (model_code or "").strip().upper()
    if upper in CAMERA_MODELS:
        return CAMERA_MODELS[upper]
    if upper.startswith("HCO"):
        return CameraCapabilities(
            model_code=upper or "HCO",
            product_name="bulletOutdoorCamera",
            display_name=f"Qubo Outdoor Camera ({upper})",
            device_type="OSC",
            is_outdoor=True,
            is_bullet=True,
            night_mode_attr="bulletCamNightMode",
            spotlight=True,
            intruder_alarm=True,
        )
    if upper.startswith("HCP"):
        return _ptz_profile(upper, "ptzCamera", f"Qubo Cam 360 ({upper})", pro=True)
    if upper.startswith("HCD"):
        return CameraCapabilities(
            model_code=upper,
            product_name="videoDoorbell",
            display_name=f"Qubo Video Doorbell ({upper})",
            device_type="MPC",
            is_doorbell=True,
            rotate_image=False,
            recording_led=False,
            doorbell_dnd=True,
            tamper_alerts=True,
        )
    return CameraCapabilities(
        model_code=upper or "UNKNOWN",
        product_name="camera",
        display_name=f"Qubo Camera ({upper or 'Unknown'})",
        device_type="OSC",
        night_mode_attr="mpc_nightMode",
    )
