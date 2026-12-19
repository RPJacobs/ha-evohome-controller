# RAMSES RF packets and MQTT transport

[Wiki home](https://github.com/deWethouder/ha-evohome-controller/wiki) · [Packets](https://github.com/deWethouder/ha-evohome-controller/wiki/Packets) · [Handover](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover) · [Heat demand](https://github.com/deWethouder/ha-evohome-controller/wiki/Heat-demand) · [Nederlands](https://github.com/deWethouder/ha-evohome-controller/wiki/Pakketten)

## Transport

The base topic is `<mqtt_topic>/<mqtt_hgi_id>` with the trailing slash removed from the configured prefix. HA listens on `/rx` and publishes to `/tx` at QoS 0 without retain. Retained incoming messages are ignored. The JSON `msg` field contains a space-delimited frame. The following fictional exchange asks for the synchronization interval with 100 seconds remaining.

```json
{"msg":"-47 RQ --- 04:900011 01:900001 --:------ 1F09 001 00"}
```

```json
{"msg":"RP --- 01:900001 04:900011 --:------ 1F09 003 0003E8"}
```

## Reading a log

```text
2030-01-01T10:00:00+00:00 -47 I --- 04:900011 --:------ 01:900001 3150 002 0164
2030-01-01T10:00:01+00:00 ... I --- 01:900001 --:------ 01:900001 0008 002 FC64
```

Fields 1–2 hold an ISO timestamp with UTC offset and RSSI (−120 to −1). Three dots indicate an echo. Fields 3–4 are the verb and sequence number. `I` announces, `RQ` requests, `RP` responds and `W` writes. Fields 5–7 are address slots. Check all three because a destination can appear in the third slot. Fields 8–10 contain the code, decimal byte count and hexadecimal payload.

In the table, `zz` is a zone index, `tttt` a big-endian temperature in hundredths of a degree Celsius, and `pp` a demand byte where 200 decimal is 100%. The first line above is therefore a 50% request for zone 01. The second line is a separate echo.

| Code | Source and direction | Interpretation |
| --- | --- | --- |
| `1F09` | Controller → group | `FF073F` announces 185.5 seconds. A known HR92 can request time remaining with `RQ 00`. The reply carries tenths of a second. |
| `2309` | Controller → zones or requester | Repeated `zztttt` setpoints. A setpoint alone does not confirm override mode. |
| `30C9` | Controller → zones | Repeated `zztttt` signed measurements. Follower display range −20 to 55 °C. |
| `30C9` | Sensor → self broadcast | One block. Index 01 for device type 03, otherwise 00. Map the source to the configured zone. |
| `2349` | Gateway ↔ EvoTouch | Query `zz00`. Seven or thirteen bytes in a mode report. See the [mode table](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover). |
| `2E04` | EvoTouch → HA | System mode for display. 0 automatic, 1 heating off, 2 eco/boost, 3 away, 4 holiday, 6 day off, 7 custom. |
| `3150` | HR92 → controller | `zzpp`. Require matching source, zone and third address. |
| `12B0` | HR92 → controller | `zz00xx` closed, `zzC8xx` open, otherwise unknown. |
| `0008` | HCE80 or controller → group | `FCpp` system demand. Local transmission covers radiator demand only. |
| `3EF0` | BDR91 → self broadcast | `0000xx` off, `00C8xx` on. Other second-byte values are unknown. |
| `0004` | Controller → reader | 22 bytes. Zone in byte 1, Latin-1 label in bytes 3–22 up to the first zero. |
| `0004`, `313F`, `0100` | HR92 → controller | Selected requests count toward fast takeover. HA does not answer these requests itself. |

## Example broadcast cycle

```text
I --- 01:900001 --:------ 01:900001 1F09 003 FF073F
I --- 01:900001 --:------ 01:900001 2309 006 0007D0010640
I --- 01:900001 --:------ 01:900001 30C9 003 00079E
```

Zone 00 targets 20 °C and reports 19.50 °C. Zone 01 targets 16 °C with no measurement in this frame. HA plans its next full cycle 185.5 seconds after the start. A changed target can trigger earlier broadcasts. A changed measurement alone waits for the next cycle.

HA checks for the controller before each transmission. It waits up to 24 intervals of 250 ms plus read time for exact echoes. The update timeout is 16 seconds and a failed update delays retry by 60 seconds. A directed sync response requires local control, a known head and more than 1 but at most 186 seconds remaining. Accepted requests from a head must be at least two seconds apart.
