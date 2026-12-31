# Home Assistant — Qubo Smart Camera Integration (`qubo_camera`)

A **fully self-contained** Home Assistant custom integration (`aiohttp` + `paho-mqtt`, zero third-party Qubo library dependency) built directly from protocol analysis of Qubo Android app `v3.3.76` (`com.hero.iot`).

Prioritizes **Bullet / Outdoor cameras (`HCO01`–`HCO07`)** while supporting all **28 Qubo camera and doorbell models** (`HCO`, `HCP`, `HCD`, `HCI`, `HCB`, `HCM`).

## Features

- **Cloud Wowza RTSPS Live Streaming** — native Home Assistant `stream` support with `rtsp_transport=tcp` (required for Wowza port 443) and automatic short-lived token re-minting. See [docs/GO2RTC.md](docs/GO2RTC.md) for optional WebRTC / multi-viewer restreaming.
- **Real-Time MQTT Push Events** (`mqtt.platform.quboworld.com:8883` over TLS) with automatic shadow polling fallback:
  - Motion, Person, Pet, Breach, Obstruction
  - Car Entered / Exited Zone (outdoor cameras)
  - Doorbell Ring & Tamper (`HCD*`), Baby Crying & Out of Cradle (`HCB*`/`HCP18`/`HCP19`)
  - Recognized Face UUID (`ooiService.ooiStateChanged`)
  - Fires `qubo_camera_event` on the HA event bus for custom automations
- **Capability-Driven Controls** (per model from `assets/app/device/*.json`):
  - **Switches**: Privacy Mode, AI Detection & Recording, **Spotlight** (`HCO04`–`HCO07`), **Intruder Alarm**, Recording LED, Rotate Image 180°, **WDR** (`HCO06`/`HCO07`), Audio Boost, Motion Tracking, Baby Monitoring, Tamper Alerts, Doorbell DND & Chime
  - **Selects**: Night Vision (automatically uses `bulletCamNightMode` on `HCO04`–`HCO07` and `mpc_nightMode` on `HCO01`/`HCP*`), Anti-Flicker (`off` / `50hz` / `60hz`)
  - **Buttons**: Restart Camera, Refresh State, Trigger Siren, Stop Siren, Stop Live Stream, Check ONVIF / RTSP Support
  - **Diagnostics**: Online, Wi-Fi SSID/RSSI, LAN IP, SD Card Status/Free/Total MB, Last Event Cause/Timestamp, MQTT Status, ONVIF/RTSP Support
- **Services**: `qubo_camera.play_tts`, `qubo_camera.play_audio`, `qubo_camera.set_spotlight`, `qubo_camera.set_siren`, `qubo_camera.check_onvif`, `qubo_camera.refresh_stream`

## Installation

1. Copy `custom_components/qubo_camera/` into your Home Assistant `config/custom_components/` directory (or add this repo as a custom repository in HACS).
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Qubo Smart Camera**.
4. Sign in with **Email & Password** (strongly recommended — phone OTP accounts expire after ~1 hour). If your primary login uses a phone number, create a secondary email account in the Qubo app and share your cameras to it.

## Optional Headers & Live Verification Note

Protocol endpoints, headers, command envelopes, and MQTT topics were extracted statically from `Qubo_3.3.76_APKPure.xapk` (see [docs/PROTOCOL.md](docs/PROTOCOL.md)). Because Qubo's cloud gateway also declares `Subscriber-Key`, `Token-Type`, and `Source-Device-Id` headers, the Email login step exposes optional overrides for `base_url`, `subscriber_key`, `token_type`, and `user_app_id` if your region/account requires a specific value.

## Testing

```bash
python3 -m unittest discover -s tests -v
```

## Documentation

- [docs/PROTOCOL.md](docs/PROTOCOL.md) — Full reverse-engineered REST, MQTT, streaming, and camera capability reference.
- [docs/GO2RTC.md](docs/GO2RTC.md) — Optional `go2rtc` restreaming template for WebRTC and multiple simultaneous viewers.
