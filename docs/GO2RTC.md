# Optional `go2rtc` Restreaming Guide

Qubo's cloud Wowza RTSPS relay (`rtsps://...:443/live/...`) has two important characteristics:
1. It requires **TCP interleaved transport** (`-rtsp_transport tcp`).
2. Each stream URL is **single-consumer** and uses a short-lived token.

When Home Assistant's native `stream` integration is enabled, opening a camera card works directly via `camera.stream_source()`. However, if you want **multiple simultaneous viewers**, **WebRTC low-latency dashboard cards**, or **Frigate/NVR ingestion**, place `go2rtc` in front of the RTSPS URL.

## Option 1: Feed an active RTSPS URL from HA into `go2rtc`

Create an automation or use the `qubo_camera.refresh_stream` service to inspect the current `stream_url` attribute (or configure the camera entity directly in HA via WebRTC Camera / Generic Camera pointing at `go2rtc`).

## Option 2: `go2rtc.yaml` template

```yaml
streams:
  qubo_outdoor_1:
    - "ffmpeg:rtsps://wowza.platform.quboworld.com:443/live/<device_id>?token=<ephemeral_token>#video=copy#audio=opus#rtsp_transport=tcp"
```

Because Qubo's cloud tokens expire after a few minutes, re-minting via `qubo_camera.refresh_stream` or calling the `stream_source` endpoint from a helper script that updates `go2rtc`'s dynamic stream API (`PUT http://<go2rtc>:1984/api/streams?src=...&name=qubo_outdoor_1`) keeps WebRTC active continuously.

## Tip for Home Assistant Native Playback

In `configuration.yaml`, ensure `stream:` is enabled (default in `default_config:`):
```yaml
default_config:
```
The integration automatically sets `rtsp_transport=tcp` in the stream options for HA's PyAV / FFmpeg worker.
