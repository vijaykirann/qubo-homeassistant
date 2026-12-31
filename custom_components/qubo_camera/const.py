"""Constants for the Qubo Smart Camera integration."""

from __future__ import annotations

DOMAIN = "qubo_camera"

# Qubo Cloud endpoints extracted from com.hero.iot v3.3.76
DEFAULT_BASE_URL = "https://srvcapp.platform.quboworld.com:443"
FALLBACK_BASE_URL = "https://srvc.platform.quboworld.com:443"
SERVICE_PROVIDER_UUID = "d10e4bfb0153496e8e8bb955f7ebe413"

# MQTT broker extracted from classes2.dex
DEFAULT_MQTT_HOST = "mqtt.platform.quboworld.com"
DEFAULT_MQTT_PORT = 8883

# Config / Options keys
CONF_BASE_URL = "base_url"
CONF_SUBSCRIBER_KEY = "subscriber_key"
CONF_TOKEN_TYPE = "token_type"
CONF_AUTH_MODE = "auth_mode"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_PHONE = "phone"
CONF_OTP = "otp"
CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_USER_UUID = "user_uuid"
CONF_UNIT_UUID = "unit_uuid"
CONF_SOURCE_DEVICE_ID = "source_device_id"
CONF_USER_APP_ID = "user_app_id"
CONF_MQTT_USERNAME = "mqtt_username"
CONF_MQTT_PASSWORD = "mqtt_password"
CONF_MQTT_HOST = "mqtt_host"
CONF_MQTT_PORT = "mqtt_port"
CONF_STREAM_QUALITY = "stream_quality"
CONF_POLL_INTERVAL = "poll_interval"
CONF_MOTION_HOLD_SECONDS = "motion_hold_seconds"
CONF_ENABLE_MQTT = "enable_mqtt"
CONF_STREAM_TYPE_OVERRIDE = "stream_type_override"

AUTH_MODE_EMAIL = "email"
AUTH_MODE_PHONE = "phone"

# Defaults
DEFAULT_APP_ID = "com.hero.iot"
DEFAULT_TOKEN_TYPE = "USER"
DEFAULT_STREAM_QUALITY = "HIGH"
STREAM_QUALITIES = ["HIGH", "low"]
DEFAULT_POLL_INTERVAL = 60
DEFAULT_MOTION_HOLD_SECONDS = 30
DEFAULT_ENABLE_MQTT = True
DEFAULT_REQUEST_TIMEOUT = 20

# Token refresh lead time (seconds before expiry)
TOKEN_REFRESH_BUFFER_SECONDS = 300

# API path templates (verified against Qubo v3.3.76 APK & hardware-verified qubopy v0.4.0)
API_LOGIN_EMAIL = "/sms/api/v1/sp/{sp}/user/login?system=CS"
API_LOGIN_EMAIL_PROFILE = "/sms/api/v1/sp/{sp}/user/emailprofile/login"
API_LOGIN_PHONE = "/sms/api/v1/sp/{sp}/user/phone/login"
API_VERIFY_PHONE = "/sms/api/v1/sp/{sp}/user/phone/verify"
API_REFRESH_TOKEN = "/sms/api/v1/sp/{sp}/users/{user_uuid}/auth/refresh"
API_LOGOUT = "/sms/api/v1/sp/{sp}/device/logout"

API_UNITS = "/unit-entity-management/api/v1/sp/{sp}/units"
API_UNIT_DEVICES = "/unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/devices"
API_UNITS_SYNC = "/unit-entity-management/api/v1/sp/{sp}/units/mpc/sync"
API_DEVICE_SHADOW = (
    "/unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/entities/{entity_uuid}"
    "/devices/{device_uuid}/shadow"
)
API_DEVICE_SHADOW_ALT = (
    "/unit-entity-management/api/v2/sp/{sp}/devices/{device_uuid}/deviceshadow"
)
API_UNITS_SHADOW_BULK = "/unit-entity-management/api/v1/sp/{sp}/devices/shadow"
API_SHADOW_ATTRIBUTE = (
    "/unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/entities/{entity_uuid}"
    "/devices/{device_uuid}/shadow/attribute"
)
API_DEVICE_COMMAND = (
    "/unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/entities/{entity_uuid}"
    "/devices/{device_uuid}/command"
)
API_DEVICE_ACCESS_TOKEN = (
    "/unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/device/{device_uuid}"
    "/device-access-token"
)
API_RTSP_SUPPORT = (
    "/unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/devices/rtsp/support"
)
API_MQTT_AGENT = (
    "/unit-entity-management/api/v1/sp/{sp}/agent/device/mqtt/unit/{unit_uuid}"
    "/device/{device_uuid}"
)

API_STREAM_UNIT = (
    "/stream-manager/api/v1/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}"
)
API_STREAM_STOP = (
    "/stream-manager/api/v2/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}"
)
API_STREAM_MEDIA_ASSETS = (
    "/stream-manager/api/v1/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}"
    "/media/asset"
)
API_OOI_EVENTS = "/control-monitor/api/v1/sp/{sp}/unit/{unit_uuid}/ooi-events"
API_DEVICE_STORAGE = (
    "/control-monitor/api/v1/sp/{sp}/unit/{unit_uuid}/device/{device_uuid}/storage"
)
API_DEVICE_EVENTS = (
    "/control-monitor/api/v1/sp/{sp}/device/{device_uuid}/event"
)
API_CONTENT_EVENTS = (
    "/content-manager/api/v1/sp/{sp}/units/{unit_uuid}/devices/{device_uuid}/events"
)
API_LAST_EVENT = "/control-monitor/api/v1/sp/{sp}/lastEvent"
API_TRANSACTION_SNAPSHOT = (
    "/vms/api/v1/sp/{sp}/units/{unit_uuid}/devices/{device_uuid}"
    "/transactions/{transaction_id}/snapshot"
)

# MQTT topics
MQTT_MONITOR_TOPIC = "/monitor/{unit_uuid}/{device_uuid}/#"
MQTT_MONITOR_UNIT_TOPIC = "/monitor/{unit_uuid}/#"
MQTT_CONTROL_TOPIC = "/control/{unit_uuid}/{device_uuid}"

# Real-time MQTT event causes (from assets/app/triggers-configuration/*_Triggers.json)
CAUSE_MOTION = "MOTION_DETECTED"
CAUSE_PERSON = "PERSON_DETECTED"
CAUSE_PET = "PET_DETECTED"
CAUSE_BABY_CRYING = "BABY_CRYING_DETECTED"
CAUSE_BABY_ABSENT = "BABY_IS_NOT_PRESENT"
CAUSE_DOORBELL = "DOORBELL_PRESSED"
CAUSE_BREACH = "BREACH_DETECTED"
CAUSE_OBSTRUCTION = "OBSTRUCTION_DETECTED"
CAUSE_FACE_MASK = "FACE_MASK_NOT_DETECTED"
CAUSE_CAR_ENTERED = "CAR_HAS_ENTERED"
CAUSE_CAR_EXITED = "CAR_HAS_EXITED"
CAUSE_COMMAND = "COMMAND"
CAUSE_NO_RECORDING = "NoRecording"

ALL_EVENT_CAUSES = {
    CAUSE_MOTION: "motion",
    CAUSE_PERSON: "person",
    CAUSE_PET: "pet",
    CAUSE_BABY_CRYING: "baby_crying",
    CAUSE_BABY_ABSENT: "baby_out_of_cradle",
    CAUSE_DOORBELL: "doorbell_ring",
    CAUSE_BREACH: "breach",
    CAUSE_OBSTRUCTION: "obstruction",
    CAUSE_FACE_MASK: "face_mask_missing",
    CAUSE_CAR_ENTERED: "car_entered",
    CAUSE_CAR_EXITED: "car_exited",
}

# Night vision options
NIGHT_MODE_OPTIONS = ["auto", "on", "off"]
ANTI_FLICKER_OPTIONS = {
    "0": "off",
    "1": "50hz",
    "2": "60hz",
}
ANTI_FLICKER_REVERSE = {v: k for k, v in ANTI_FLICKER_OPTIONS.items()}

# Event bus name fired for every MQTT camera event
EVENT_QUBO_CAMERA = f"{DOMAIN}_event"

# HA platforms
PLATFORMS = [
    "camera",
    "binary_sensor",
    "sensor",
    "switch",
    "select",
    "button",
]

# Services
SERVICE_PLAY_TTS = "play_tts"
SERVICE_PLAY_AUDIO = "play_audio"
SERVICE_SET_SPOTLIGHT = "set_spotlight"
SERVICE_SET_SIREN = "set_siren"
SERVICE_CHECK_ONVIF = "check_onvif"
SERVICE_REFRESH_STREAM = "refresh_stream"
