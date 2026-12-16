# Hikvision Intercom (2-Wire) for Home Assistant

A native Home Assistant integration for **Hikvision 2-wire video door stations**
(DS-KIS / DS-KV / DS-KH kits) that expose **no HTTP/ISAPI web server** — where
control is only reachable through Hikvision's binary SDK on port `8000`.

It gives you, on a wall tablet or anywhere in HA:

- 📹 **Live video** of the door camera (RTSP, no SDK needed)
- 🔔 **Ring / call events** — trigger a full-screen popup, TTS, tablet wake-up…
- 🚪 **Door unlock** (one entity per relay)
- ☎️ **Answer / reject / hang up** the call
- 🎙️ **Two-way talk** *(in progress — see roadmap)*

## How it works

These stations speak only Hikvision's SDK protocol, on port `8000`.
[aiohikvision](https://github.com/webysther/aio-hikvision) speaks it in Python, so the
integration talks to the door station itself: no add-on, no SDK libraries, and
any CPU Home Assistant runs on.

```
┌─ Home Assistant ────────────────────────────────────────┐
│  custom_components/hikvision_intercom  (pure Python)     │
│  camera · binary_sensor · button · lock                  │
└───────────────┬──────────────────────────────────────────┘
                │  port 8000 (alarms, ISAPI) + 554 (RTSP)
         ┌──────┴───────┐
         │ Door station │  192.168.x.x
         └──────────────┘
```

Everything stays on your network: no cloud, no MQTT broker.

## Install

Needs Home Assistant 2025.2 or newer.

1. HACS → **Custom repositories** → add
   `https://github.com/TimLuist1/hikvision-intercom`, category *Integration*.
2. Install **Hikvision Intercom (2-Wire)**, restart HA.
3. **Settings → Devices → Add Integration → Hikvision Intercom** and enter:
   - Door station IP (e.g. `192.168.0.38`), username, password
   - SDK port `8000`, RTSP port `554`
   - Number of door relays

### Coming from 0.1.0

Update the integration and restart HA: your entry, entities and automations stay
as they are. Then uninstall the **Hikvision SDK Bridge** add-on and remove this
repository from the add-on store.

## Troubleshooting

Firmwares label their events differently. If a ring or an unlock does not show
up, turn on the debug log, ring once, and open an issue with the lines that say
`Alarm without an entity`:

```yaml
logger:
  logs:
    custom_components.hikvision_intercom: debug
```

## Entities

| Entity | Type | Notes |
|---|---|---|
| `camera.*_live` | camera | RTSP main stream (1080p) |
| `camera.*_live_sd` | camera | RTSP sub stream (disabled by default) |
| `binary_sensor.*_ringing` | binary_sensor | on while the doorbell rings |
| `binary_sensor.*_motion` / `_tamper` / `_door` | binary_sensor | station events |
| `lock.*_door_1` | lock | door opener relay (momentary) |
| `button.*_answer` / `_reject` / `_hangup` | button | call control |
| `button.*_reboot` | button | reboot station (disabled by default) |

### Example: ring → wake the hallway tablet
```yaml
automation:
  - alias: Doorbell popup
    trigger:
      - trigger: state
        entity_id: binary_sensor.turklingel_ringing
        to: "on"
    action:
      - action: media_player.turn_on
        target: { entity_id: media_player.hallway_tablet }
      - action: notify.mobile_app
        data:
          message: "Es klingelt an der Tür"
          data: { channel: doorbell, priority: high }
```

## How it was built

Full port-scan + protocol reverse engineering of the device and the Hik-Connect
APK. Key findings that shaped the design:

- Open ports: `554` RTSP · `5060/udp` SIP(YATE) · `8000` SDK · `8102` · `8200/9010/9020` private · `6666`. **No HTTP/ISAPI (80/443 closed).**
- Video: RTSP `Streaming/Channels/101` = H.264 1080p + G.711µ.
- Unlock: `PUT /ISAPI/AccessControl/RemoteControl/door/<id>` with
  `<RemoteControlDoor><cmd>open</cmd></RemoteControlDoor>` — tunnelled through
  port 8000.
- Call control: `/ISAPI/VideoIntercom/callSignal` + `callerInfo`.
- Ring/motion/door events: the alarm channel of port 8000.
- The app uses `HCNetSDK` via JNA — confirming the SDK path.

See [`docs/PROTOCOL.md`](docs/PROTOCOL.md) for the detailed notes.

## Roadmap

- [ ] Two-way audio (the voice channel of port 8000) exposed via WebRTC/go2rtc
- [ ] `callerInfo` → who is calling (which door/unit)
- [ ] Calibrated event-type map per firmware

## Disclaimer

For use with your own devices. Not affiliated with Hikvision.
