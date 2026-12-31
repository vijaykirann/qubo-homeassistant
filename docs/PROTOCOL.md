# Qubo v3.3.76 Reverse-Engineered Protocol Reference

Extracted statically from `Qubo_3.3.76_APKPure.xapk` (`com.hero.iot`, versionCode `776`, versionName `3.3.76`).

> **Note:** No proprietary keys or user secrets are stored here. Wire-level header values such as `Subscriber-Key` or `Token-Type` are configurable in `const.py` / `api.py` and clearly noted where live HTTP verification against an active account is recommended.

## 1. Cloud Endpoints & Broker

| Purpose | Endpoint |
| --- | --- |
| Primary App REST Gateway | `https://srvcapp.platform.quboworld.com:443` |
| Secondary REST Gateway | `https://srvc.platform.quboworld.com:443` |
| Service Provider UUID (`sp`) | `d10e4bfb0153496e8e8bb955f7ebe413` |
| Cloud MQTT Broker (TLS) | `mqtt.platform.quboworld.com:8883` |
| MQTT Monitor Topic | `/monitor/{unit_uuid}/{device_uuid}/#` |
| MQTT Control Topic | `/control/{unit_uuid}/{device_uuid}` |
| Cloud Streaming Relay | Wowza RTSPS over TCP port `443` (`rtsps://...:443/live/...`) |

### Observed HTTP Headers (`libcore-rest.so` / `classes2.dex`)

- `Content-Type: application/json`
- `Authorization` (access token)
- `Token-Type`
- `Subscriber-Key`
- `Source-Device-Id`
- `Login-Device-Name`

## 2. Authentication & Session Endpoints

- `POST /sms/api/v1/sp/{sp}/user/emailprofile/login` — Email + password login (recommended for 24/7 HA use; yields long-lived refresh token).
- `POST /sms/api/v1/sp/{sp}/user/phone/login` — Request SMS OTP.
- `POST /sms/api/v1/sp/{sp}/user/phone/verify` — Verify SMS OTP.
- `POST /sms/api/v1/sp/{sp}/users/{user_uuid}/auth/refresh` — Refresh expired access token.
- `POST /sms/api/v1/sp/{sp}/device/logout` — Logout mobile device session.

## 3. Discovery, Shadow & Commands

- `GET /unit-entity-management/api/v1/sp/{sp}/units/mpc/sync` — Sync units, entities, and devices.
- `GET /unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/entities/{entity_uuid}/devices/{device_uuid}/shadow` — Full device shadow.
- `GET /unit-entity-management/api/v1/sp/{sp}/devices/{device_uuid}/deviceshadow` — Alternate shadow endpoint.
- `GET /unit-entity-management/api/v1/sp/{sp}/devices/shadow` — Bulk shadow fetch.
- `GET /unit-entity-management/api/v1/sp/{sp}/unit/{unit_uuid}/generic/device/shadow` — Unit generic shadow.
- `POST /unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/entities/{entity_uuid}/devices/{device_uuid}/shadow/attribute` — Update shadow attribute.
- `POST /unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/entities/{entity_uuid}/devices/{device_uuid}/command` — Execute device command.
- `GET /unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/device/{device_uuid}/device-access-token` — Device access token / MQTT password.
- `GET /unit-entity-management/api/v1/sp/{sp}/agent/device/mqtt/unit/{unit_uuid}/device/{device_uuid}` — MQTT agent endpoint.
- `GET /unit-entity-management/api/v1/sp/{sp}/units/{unit_uuid}/devices/rtsp/support` — Query firmware RTSP/ONVIF support.

### Verified Command Payloads (`classes2.dex` / `classes3.dex`)

**Spotlight (HCO04–HCO07):**
```json
{
  "spotLight": {
    "commands": {
      "manualSpotLight": {
        "instanceId": 0,
        "parameters": { "value": "on" }
      }
    }
  }
}
```

**Play Audio / Siren:**
```json
{
  "playAudio": {
    "commands": {
      "playAudio": {
        "instanceId": 0,
        "parameters": { "play": "siren" }
      }
    }
  }
}
```

**Text-to-Speech (TTS):**
```json
{
  "textToSpeech": {
    "commands": {
      "speak": {
        "instanceId": 0,
        "parameters": { "sentence": "Hello" }
      }
    }
  }
}
```

**External Storage (SD Card) Query:**
```json
{
  "systemDiagnosis": {
    "commands": {
      "getExternalStorageStatus": {
        "instanceId": "0",
        "parameters": {}
      }
    }
  }
}
```

## 4. Video Streaming Endpoints

- `GET/POST /stream-manager/api/v1/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}?timestamp={ts}&type={HIGH|low}&streamSourceCamera={src}&deviceType={device_type}` — Start Wowza RTSPS live stream.
  - `deviceType` values seen in `libcore-stream.so`: `OSC` (Outdoor Security Camera), `MPC` (Multipurpose Camera), `BMC` (Baby Monitoring Camera), `ptzCamera`.
- `DELETE /stream-manager/api/v1/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}` — Stop RTSPS stream session.
- `GET /stream-manager/api/v1/sp/{sp}/unit/{unit_uuid}/devices/pp2p/credentials` — Local/STUN/TURN PP2P credentials.
- `GET /stream-manager/api/v1/sp/{sp}/unit/{unit_uuid}/pp2p/tcpcredentials` — PP2P TCP relay credentials.
- `POST /stream-manager/api/v1/sp/{sp}/stream/audiocall/unit/{unit_uuid}/device/{device_uuid}` — Two-way audio call session.
- `GET /stream-manager/api/v1/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}/media/asset` — Cloud media assets.
- `GET /stream-manager/api/v1/sp/{sp}/stream/unit/{unit_uuid}/device/{device_uuid}/s3Files` — Cloud S3 clips.

### Streaming Constraints

1. Qubo's Wowza relay on port `443` requires **TCP interleaved transport** (`-rtsp_transport tcp`).
2. Cloud RTSPS URLs are **single-consumer** with **short-lived ephemeral tokens**.
3. If multiple dashboard clients watch simultaneously, place **go2rtc** in front (see [GO2RTC.md](GO2RTC.md)).

## 5. Events, Storage & Snapshots

- `GET /control-monitor/api/v1/sp/{sp}/unit/{unit_uuid}/ooi-events` — Object-of-interest events.
- `GET /control-monitor/api/v1/sp/{sp}/unit/{unit_uuid}/device/{device_uuid}/storage` — SD card storage metadata.
- `GET /control-monitor/api/v1/sp/{sp}/device/{device_uuid}/event` — Device events.
- `GET /control-monitor/api/v1/sp/{sp}/lastEvent` — Last event summary.
- `GET /content-manager/api/v1/sp/{sp}/units/{unit_uuid}/devices/{device_uuid}/events` — Timeline events.
- `GET /vms/api/v1/sp/{sp}/units/{unit_uuid}/devices/{device_uuid}/transactions/{tx}/snapshot` — Event snapshot.

## 6. Real-Time MQTT Trigger Causes (`assets/app/triggers-configuration/*_Triggers.json`)

| Service | Event | Attribute | Values |
| --- | --- | --- | --- |
| `recordingControl` | `stateChanged` | `cause` | `MOTION_DETECTED`, `PERSON_DETECTED`, `PET_DETECTED`, `BABY_CRYING_DETECTED`, `BABY_IS_NOT_PRESENT`, `DOORBELL_PRESSED`, `BREACH_DETECTED`, `OBSTRUCTION_DETECTED`, `FACE_MASK_NOT_DETECTED`, `CAR_HAS_ENTERED`, `CAR_HAS_EXITED`, `COMMAND`, `NoRecording` |
| `ooiService` | `ooiStateChanged` | `recognizedUUID` | UUID of recognized face |
| `ooiService` | `ooiStateChanged` | `lastActivity` | `Inert` |
| `ooiService` | `objectOverObjectFound` | `objectTypeFirst` | `Pet` |
| `tamperMonitoring` | `tampered` | — | Tamper alert |

## 7. Bullet / Outdoor Camera Feature Matrix (`HCO01`–`HCO07`)

Extracted from `assets/app/device/HCO*_Device.json` and `assets/app/services-configuration/HCO*_Services.json`.

| Feature (Service.Attribute) | HCO01 | HCO04 (Q200) | HCO06 (2K) | HCO07 (Pan 2K) |
| --- | :---: | :---: | :---: | :---: |
| Privacy Mode (`cameraFunction.state`) | ✅ | ✅ | ✅ | ✅ |
| AI Detection (`aisetting.state`) | ✅ | ✅ | ✅ | ✅ |
| Recording LED (`recordingConfig.LEDState`) | ✅ | ✅ | hidden | hidden |
| Rotate Image (`videoRotation.rotation`) | ✅ | ✅ | ✅ | ✅ |
| Night Vision (`nightModeControl.mpc_nightMode`) | ✅ | hidden | hidden | hidden |
| Bullet Night Vision (`nightModeControl.bulletCamNightMode`) | — | ✅ | ✅ | ✅ |
| Spotlight (`spotLight.manualSpotLight`) | — | ✅ | ✅ | ✅ |
| Intruder Alarm (`intruderAlarmControl.intruderAlarm`) | — | ✅ | ✅ | ✅ |
| WDR (`wdrModeState.state`) | — | — | ✅ | ✅ |
| Anti-Flicker (`antiFlickerControl.configValue`) | — | — | ✅ | ✅ |
| Audio Boost (`audioBoost.audioBoost`) | ✅ | hidden | hidden | hidden |
| Siren / Play Audio (`playAudio.playAudio`) | ✅ | ✅ | ✅ | ✅ |
| TTS Speak (`textToSpeech.speak`) | ✅ | ✅ | ✅ | ✅ |
| Restart (`deviceReboot.commands=reboot`) | ✅ | ✅ | ✅ | ✅ |
| ONVIF Info (`onvifInfo.onvifInfo`) | visible | hidden | hidden | hidden |

> Note: `HCO05` exists in commissioning/UI assets only (no separate `HCO05_Device.json` in v3.3.76); it falls back to the generic outdoor bullet profile (`HCO04`-compatible).

## 8. Native Libraries Observed (`config.arm64_v8a.apk`)

- `libcore-main.so`, `libcore-mobile.so`, `libcore-rest.so`, `libcore-stream.so`
- `libP2pClient.so`, `libP2pMedia.so`, `libP2pNet.so`, `libP2pCrypto.so`, `libP2pCommon.so`, `libP2pUtils.so`
- `libpaho-mqtt3as.so`, `libpaho-mqttpp3.so`
- `libijkffmpeg.so`, `libijkplayer.so`, `libijksdl.so`, `libffmpeg.so`
