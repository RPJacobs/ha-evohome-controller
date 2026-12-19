# Honeywell Evohome Controller for Home Assistant

**English** · [Nederlands](README.nl.md) · [Protocol wiki](https://github.com/deWethouder/ha-evohome-controller/wiki) · [Latest release](https://github.com/deWethouder/ha-evohome-controller/releases/latest)

Control a Honeywell Evohome heating system locally with **Home Assistant, RAMSES RF and MQTT**. Adjust individual rooms, edit a weekly schedule, monitor HR92 radiator valves and track heat demand from an HCE80 underfloor heating controller. When the physical EvoTouch is in charge, Home Assistant follows it and forwards temperature changes.

> [!WARNING]
> Experimental integration for an existing, paired heating system. Local control transmits using the controller's RF identity. Start with all three switches off. Never deliberately run two active transmitters with the same controller address. Keep independent frost protection, heating safeguards and a tested way to restore physical control.

![English weekly heating schedule for a simulated living room](docs/images/weekly-schedule.png)

*The real schedule editor with fictional English room names and sample temperatures. No personal installation data is shown.*

## Install with HACS

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=deWethouder&repository=ha-evohome-controller&category=integration)
[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=evohome_controller)

1. Back up Home Assistant. Check the [requirements](#requirements) and confirm that RAMSES CC can see your controller, sensors and actuators.
2. Use the **first button** to open this custom repository in [HACS](https://www.hacs.xyz/). Add it as an **Integration** and download Evohome Controller. If needed, add `https://github.com/deWethouder/ha-evohome-controller` manually under HACS → Custom repositories.
3. Restart Home Assistant. Use the **second button** or go to **Settings → Devices & services → Add integration → Evohome Controller**.
4. Verify the detected controller and zone names. Pick the room that uses the EvoTouch's own temperature sensor and an independent Home Assistant temperature sensor in °C to replace it during local control. Resolve other missing sensors in RAMSES CC first.
5. Check every room and configure your schedule **before enabling transmission**. A new schedule starts at **5 °C every day**. This is a setpoint and can still cause heating.

**Manual installation** — Download the [release source archive](https://github.com/deWethouder/ha-evohome-controller/releases/latest). Copy the complete [evohome_controller](custom_components/evohome_controller) folder to `<config>/custom_components/evohome_controller/`. Check that `manifest.json`, the JavaScript files, `brand/` and `translations/` are directly inside it. Continue from step 3.

## Requirements

The original 1.6.3 installation used Home Assistant Core 2026.12.2, RAMSES CC 0.61.4 and `ramses-rf==0.61.4`. These versions describe the reference setup. A minimum supported version has not been established.

| Component | What to check |
| --- | --- |
| [RAMSES CC](https://github.com/ramses-rf/ramses_cc) | Install the `ramses_cc` integration and configure the existing paired system. The Python library alone is insufficient. Pairing is outside this project. |
| [MQTT](https://www.home-assistant.io/integrations/mqtt/) | A broker, the HA MQTT integration and a bidirectional gateway capable of transmitting with the required source addresses. The gateway must report transmit echoes and distinguish real reception. A receive-only setup cannot take over. |
| RAMSES CC transport | `mqtt_use_ha` enabled, `mqtt_hgi_id` in the form `18:xxxxxx` with six digits and a non-empty `mqtt_topic` without wildcards. The integration appends `/<gateway>/rx` and `/<gateway>/tx`. |
| Packet log | `packet_log.packet_log_path` points to a directory readable by HA containing `packet_log.log`. Relative paths start at the HA configuration directory. Keep the default `packet_log` prefix. Use timezone-aware timestamps, negative RSSI for received frames and `...` for echoes. |
| Zone discovery | The configured and live RAMSES schemas describe a controller of type `01:` with zone indices `00`–`0B`, names, sensors and actuators. Configured values take priority. Mark foreign controllers with `_owner: other`. Each HR92 may occur in only one zone. |
| Optional hardware | One owned `02:` floor controller marked `_owner: me` for floor monitoring. Radiator demand requires HR92 heads and a correctly paired relay in `system.appliance_control`. External window contacts and boiler readings are optional. |
| User interface | The default HA frontend, Lovelace and panel support provide the dashboard. The manifest requires only MQTT and RAMSES CC. No separate daemon, cloud account or extra pip installation is required by this component. |

Restrict publishing to the MQTT transmit topic. Treat packet logs, entity attributes and HA storage as private. Redact IDs and room names before filing an issue.

## Languages

English is the default. Select Dutch in your Home Assistant profile for Dutch cards and configuration dialogs. Shared dashboard titles follow the system language. Existing room names come from your own RAMSES configuration.

## Daily use

- **Without a dashboard** open Settings → Devices & services → Evohome Controller → Configure. Edit a day, copy days, copy a week between zones, replace the temperature sensor or select contacts and boiler readings. Copying replaces the destination schedule.
- **With the dashboard** open `/evohome-lokaal` if that path was available at setup. Drag time blocks, select one to edit its temperature, then save. Editing requires administrator access. The local schedule is separate from the EvoTouch weekly program.
- **Schedules** support 1–8 switch points per day, 5–22 °C in half-degree steps and at least ten minutes between points, including across the week boundary. Verify your HA time zone.
- **Windows** combine HR92 detection with optional `binary_sensor` or `input_boolean` contacts. In local mode one open source reduces the whole zone to 5 °C and excludes its radiator demand. An unavailable contact alone does not count as open.
- **Multiple radiators** use the mean of valid head temperatures and the highest eligible demand. The HCE80 continues to calculate its own demand. The BDR91 may respond to a system demand. A gateway echo alone cannot prove valve travel or boiler operation.

![English window contact and optional boiler settings with demo data](docs/images/settings.png)

## Handover and recovery

1. With transmission disabled, verify RF reception, sensor freshness, MQTT, log rotation and relay feedback. Check the actual water flow path before testing heat demand.
2. For the first supervised test, fully power down the EvoTouch, including battery power. Enable local zone control only. Confirm the active controller, schedule, temperatures and physical response. Transmission may remain gated while recent controller traffic is present.
3. When the EvoTouch returns, HA yields and pauses its own schedule. Confirmed manual overrides can transfer back to HA until each room's next local switch point. See [handover rules](docs/wiki/Handover.md) for timeouts and exclusions.
4. Test optional radiator demand only under supervision. The three-minute test forwards eligible existing demand. Verify relay feedback and any pending zero-demand message after the test.
5. To restore physical control manually, stop radiator demand and the test while the gateway is online. Verify the zero message and actual relay state. Disable local control before restoring EvoTouch power. Check all zones and schedules. If uncertain, isolate the HA transmitter and follow the manufacturer's recovery instructions.

## Documentation and tests

[RF packet formats](docs/wiki/Packets.md) · [Handover](docs/wiki/Handover.md) · [Heat demand and diagnostics](docs/wiki/Heat-demand.md) · [Dutch guide](README.nl.md)

Run `python3 -B -m unittest discover -s tests` from the repository root. Tests use synthetic inputs. They do not prove compatibility with a specific RF gateway, firmware or heating installation.

This distribution targets new installations. Site-specific migration code, private sensor mappings and the original installation's Recorder collector are omitted. No separate open-source licence has been granted.
