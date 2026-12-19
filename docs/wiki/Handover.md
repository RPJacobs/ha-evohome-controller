# EvoTouch handover and zone overrides

[Wiki home](https://github.com/deWethouder/ha-evohome-controller/wiki) · [Packets](https://github.com/deWethouder/ha-evohome-controller/wiki/Packets) · [Handover](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover) · [Heat demand](https://github.com/deWethouder/ha-evohome-controller/wiki/Heat-demand) · [Nederlands](https://github.com/deWethouder/ha-evohome-controller/wiki/Overdracht)

## When EvoTouch returns

A received controller frame on MQTT or in the packet log makes the active HA controller yield. A gateway echo cannot establish presence. The integration stops local zone broadcasts, cancels the radiator test and clears local overrides and pending local demand. A previously enabled continuous radiator feature may resume after HA takes control again.

The screen can retain previous readings and targets for up to 180 seconds while the first reports arrive. Check the climate attribute `wacht_op_evotouch`. Display values do not become confirmed overrides. Each field is replaced independently.

When an enabled local controller first detects EvoTouch, HA can replay one original `30C9` per unique external RF temperature sensor. It excludes HA's substitute sensor, the controller and echoes, accepts measurements at most 3,900 seconds old and spaces transmissions by at least two seconds. A restart while already following does not repeat the sequence. These are previous readings, not fresh measurements. Check the actual controller display and floor controller separately.

Mode reads use `2349` at least five seconds apart and at least 30 seconds apart per zone. The integration skips zones with an open window and recently confirmed modes with no pending change.

## Returning to HA

- **Local start** requires a loaded RAMSES CC entry, an enabled local transmitter, no recent controller after the applicable cutoff and at least two distinct known RF sources in 420 seconds, or one for a single-zone system.
- **Normal path** probes the first sorted zone after 255 and 345 seconds of silence. Each probe must produce an exact gateway echo. Allow at least 30 seconds between attempts and 15 seconds after the second echo. HA waits for 420 seconds of silence, sufficient independent sources and RF traffic less than 180 seconds old.
- **Fast path** requires two valid requests from the same paired HR92 within 90 seconds, at least five seconds apart, after the last controller sighting and restart boundary. Eligible requests are zone name `0004`, synchronization `1F09`, time `313F` and recognized `0100` queries. Ordinary announcements never count. At least two valid devices must be heard within the short window. After five seconds without a response, HA sends a separate `2349` probe. Takeover can occur 5–15 seconds after its verified echo if the controller remains silent.
- **Abort** on new physical controller traffic. Loss of the RAMSES entry or all known devices resets normal checks. Poor RF reception can delay takeover. Silence alone is insufficient.

## Decoding zone mode 2349

The first byte selects the zone. Two bytes encode the temperature, followed by mode and duration. All examples below represent 19 °C in zone 00.

| Mode | Example payload | Meaning |
| --- | --- | --- |
| 00 | `00076C00FFFFFF` | Follow schedule |
| 01 | `00076C01FFFFFF` | Until next change |
| 02 | `00076C02FFFFFF` | Permanent on EvoTouch |
| 03 | `00076C0300001E` | 30 minutes from frame time |
| 04 | `00076C04FFFFFF1E12010107EE` | Until 18:30 local time on 1 January 2030. Minute, masked hour, day, month and two-byte year. |

While following, HA calls `ramses_cc.set_zone_mode` with `advanced_override` and a setpoint, or `ramses_cc.reset_zone_mode` to resume. The matching RAMSES climate entity must be enabled. An accepted service call is not a radio confirmation. The service timeout is 12 seconds. For 30 seconds the follower filters conflicting replies.

Only fresh, unexpired, confirmed manual modes 01–04 between 5 and 22 °C in half-degree steps can transfer with the window closed. Each ends at **that room's next local schedule change**, even if permanent on EvoTouch. An explicit 5 °C is eligible. A window hold is excluded. An ordinary `2309` cannot establish a manual mode. Holiday and system-off indicators are display values and do not replace the local schedule.

See `follower.py`, `handover.py`, `local_runtime.py` and `tests/test_touch_transfer.py` for the checks.