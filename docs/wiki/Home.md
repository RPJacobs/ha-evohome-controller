# Evohome Controller for Home Assistant

**English** · [Nederlands](https://github.com/deWethouder/ha-evohome-controller/wiki/Start-NL) · [Install and configure](https://github.com/deWethouder/ha-evohome-controller#requirements) · [Latest release](https://github.com/deWethouder/ha-evohome-controller/releases/latest)

This guide describes the subset of the Honeywell Evohome RAMSES RF protocol used by this integration. It documents the implementation and observed behavior, not a manufacturer specification. All packet examples are synthetic.

| Question | Read |
| --- | --- |
| What does the gateway send and what does a packet mean? | [MQTT transport and RF packets](https://github.com/deWethouder/ha-evohome-controller/wiki/Packets) |
| Who controls the heating, and what happens to overrides? | [EvoTouch handover](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover) |
| Why does a radiator call for heat with a warm room average? | [Temperature, heat demand and diagnostics](https://github.com/deWethouder/ha-evohome-controller/wiki/Heat-demand) |

## Follow the data

1. **RAMSES CC** supplies the selected controller, zones, sensors, actuators, MQTT settings and packet log location. Pair devices before installing this component.
2. **The integration** reads RF traffic and distinguishes physical transmissions from gateway echoes. HA climate entities display each zone's measured and target temperatures. A measurement and a setpoint are different values.
3. **The active controller** distributes synchronization, targets and available temperatures. While the EvoTouch leads, HA delegates manual changes to it. When HA leads, its local schedule applies.
4. **HR92 heads and the HCE80** determine their own requirements. The optional HA radiator-demand feature forwards eligible radiator demand. The floor controller has a separate path. A BDR91 relay can respond to a system demand.

## What the evidence tells you

| Observation | Check before drawing a conclusion |
| --- | --- |
| Received frame with controller address | Negative RSSI distinguishes reception from a local echo. An address alone does not authenticate a transmitter. |
| Exact gateway echo | Check receiver feedback separately. An echo cannot confirm valve movement. |
| Two unanswered requests | Packet loss can mimic an absent controller. Review the additional [handover checks](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover). |
| Demand followed by a relay change | Check floor demand, boiler state and actual flow independently before attributing the change to one device. |

## Safe testing

Start with transmission disabled. Use offline tests for protocol changes and keep a way to restore physical control. Avoid publishing raw logs or configuration exports. For timing and failure behavior see the [source](https://github.com/deWethouder/ha-evohome-controller/tree/main/custom_components/evohome_controller) and [tests](https://github.com/deWethouder/ha-evohome-controller/tree/main/tests). Timing thresholds below are software decisions. Scheduling, packet loss and logging latency can delay transitions.
