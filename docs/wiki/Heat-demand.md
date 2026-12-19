# Zone temperatures, heat demand and diagnostics

[Wiki home](https://github.com/deWethouder/ha-evohome-controller/wiki) · [Packets](https://github.com/deWethouder/ha-evohome-controller/wiki/Packets) · [Handover](https://github.com/deWethouder/ha-evohome-controller/wiki/Handover) · [Heat demand](https://github.com/deWethouder/ha-evohome-controller/wiki/Heat-demand) · [Nederlands](https://github.com/deWethouder/ha-evohome-controller/wiki/Warmtevraag)

## Measurements and schedules

| Input | Treatment in local control |
| --- | --- |
| HA replacement sensor | Requires °C and an HA report no more than 1,200 seconds old. A repeated report can contain an older physical measurement. |
| RF sensor | Requires a valid `30C9` at most 3,900 seconds old and a reading from −5 to 40 °C. |
| Several HR92 heads | Except in the replacement zone, average valid head readings and round to two decimals. The timestamp is the newest contributing measurement. Check missing heads separately. |
| Window | Any known open source sets a 5 °C local target and suppresses radiator demand for the entire zone. HR92 reports expire after one hour. Extra contacts use their current state. Unknown alone does not block heating. |
| Schedule | Monday is day 0. The last active switch carries across midnight and the week boundary. Nonexistent local times during the spring clock change are skipped. |
| Local adjustment | Requires an active transmitter, a valid measurement and no known open window. Ends at the next schedule change or after four hours, whichever comes first. Resume the schedule to cancel. |

Closing a window can restore a still-valid local override. Pre-closure demand reports cannot immediately restart heating. When EvoTouch controls the system, the local window rule does not enforce a physical hold.

## From HR92 to system demand

HA forwards the **highest eligible radiator demand**. It does not add percentages or merge the independent HCE80 request into the transmitted value. For example, 50% from one head and 75% from another yield 75%. A warm zone average alone does not suppress a valid request from a cooler head.

1. Match the head to its configured zone. Reject missing rooms, absent current temperatures and known open windows.
2. Require a `3150` demand from 0 to 100% less than 1,200 seconds old.
3. For a single head, drop positive demand when the measured temperature reaches the target. For a group, require a valid individual temperature and a request at or after the target change.
4. Discard reports older than a manual adjustment or a relevant restart boundary. No eligible requests yields zero.

## Transmission and feedback

The optional three-minute test requires active local control, a bound relay and radiator heads. It forwards existing eligible demand only. The integration stores a pending flag before positive transmission. Unchanged positive demand repeats after 300 seconds. Changed positive values wait at least 30 seconds between confirmations.

When demand disappears, a pending request triggers zero without the usual positive delay. An exact gateway echo clears the pending zero. The echo check allows 12 waits of 250 ms plus read time. The update timeout is six seconds. A failed echo check can stop forwarding. A shutdown cannot guarantee zero after a crash, lost gateway or returning controller.

| Symptom | Check |
| --- | --- |
| Setpoint without a measurement | Sensor mapping, report age, RF index, missing head samples and °C units |
| Demand visible but not forwarded | Active controller, feature switch, window status, zone byte, third address and last target change |
| Echo received but relay stays off | Binding and independent `3EF0` feedback |
| Confirmed zero but relay stays on | Floor controller demand, other sources and age of relay feedback |
| Paused control | MQTT, RAMSES CC, clock and packet log rotation. Use the [recovery procedure](https://github.com/deWethouder/ha-evohome-controller#handover-and-recovery) if needed. |

A demand percentage is not a measured valve position. Check the relay, boiler, water flow and safe heat delivery independently.