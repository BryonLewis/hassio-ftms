# UREVO SpaceWalk E1L compatibility

## Bluetooth control point write mode

Some FTMS machines, including URTM041, advertise only Write Without Response on the Fitness Machine Control Point. The standard pyftms 0.4.10 client requests acknowledged writes unconditionally, and these devices reject that request with GATT error 3.

The integration supplies a compatible Bleak client for pyftms connections. It uses an unacknowledged write only when the control point advertises that capability and lacks standard Write. Devices supporting Write continue to use acknowledged writes. The FTMS control-point indication is still awaited to determine the result.

No changes to the installed pyftms package are required. Restart Home Assistant after installing this custom integration. If a different fitness app is connected to the treadmill, disconnect it before pairing in Home Assistant.

Upstream report: [hassio-ftms issue #62](https://github.com/dudanov/hassio-ftms/issues/62).

## Live telemetry on URTM041

The E1L exposes standard FTMS services and a UREVO vendor service. On the tested firmware (software 4.0.4, hardware 1.0.1), the standard treadmill-data subscription did not emit workout packets. The integration discovers service FFF0, identifies model URTM041, subscribes to FFF1 and requests the status stream by writing `02 51 0B 03` to FFF2. It validates status packet checksums and derives speed, elapsed time, distance and step count from the recorded data layout. Values are converted to the existing pyftms units and delivered through the normal FTMS coordinator.

During reconnection, the device sometimes broadcasts the FTMS service UUID without service data. For an existing URTM041 config entry, the integration retains its confirmed treadmill type so setup can reconnect and read the model again.

References:
- [TreadSpan E1L captures](https://github.com/blak3r/treadspan/tree/main/protocol-analysis/urevo-E1L)
- [Trot URTM041 frame and checksum analysis](https://github.com/marcuspuchalla/trot/blob/main/crates/trot-core/src/drivers/urevo.rs)

## Motor controls on URTM041

The E1L can acknowledge standard FTMS commands without moving the belt. For a confirmed URTM041 with the vendor service enabled, the integration uses command frames captured from the UREVO mobile app and waits for the matching acknowledgement over FFF1. Commands are serialized, and a rejected or missing acknowledgement is reported to Home Assistant.

| Action | Vendor command family |
| --- | --- |
| Start from standby | `0x53 / 0x01` |
| Resume from pause | `0x53 / 0x09` |
| Set speed | `0x53 / 0x02` (tenths of mph) |
| Pause | `0x53 / 0x0A` |
| Stop | `0x53 / 0x03` |

The Start action is tested against the physical URTM041 and produces the start countdown and approximately 0.6 mph belt speed. Resume, pause, stop and speed frames were derived from the same model's capture, and each acknowledgement path was tested against the recorded frames; physical testing is recommended for each control. The hardware power switch and a dedicated standby wake command are separate device behaviors. Standard FTMS devices continue through the original controller.

Capture source: [UREVO mobile-app Bluetooth recording](https://github.com/blak3r/treadspan/blob/main/protocol-analysis/urevo-E1L/urevo-with-urevo-mobile-app.pcapng).

## Speed units and additional sensors

For the URTM041 the target-speed number uses 0.6–4.0 mph in 0.1 mph steps. Values are converted to the existing pyftms km/h interface before the vendor motor command is generated. The existing speed sensor can display mph based on Home Assistant's unit settings.

The integration also exposes the vendor belt state (standby, starting, running, pausing, paused, stopped and sleeping), Bluetooth signal strength, and an advertised power-output sensor. Power output is unknown until the treadmill supplies a value. Missing sensor data remains unknown rather than silently becoming zero. The calorie value is interpreted as tenths of a kilocalorie based on a related UREVO firmware capture; verify it against the URTM041 console before relying on calorie totals.

Daily and monthly workout aggregation belongs in Home Assistant helpers or another recording application. The integration supplies current-session counters, which can reset when a new workout starts. For multiple workouts, accumulate increases and handle counter resets, then calculate time-weighted average speed as recorded distance divided by total recorded walking time.

Related calorie-field reference: [Underfoot protocol notes](https://github.com/TechHQUSA/underfoot/blob/main/PROTOCOL.md).

## Live workout tiles

Set the Distance tile's state content to `distance_miles` and the Elapsed time tile's to `elapsed_hms`. Replace the example entity IDs with yours.

```yaml
type: horizontal-stack
cards:
  - type: tile
    entity: sensor.treadmill_distance_total
    name: Distance
    state_content: distance_miles
  - type: tile
    entity: sensor.treadmill_time_elapsed
    name: Elapsed time
    state_content: elapsed_hms
```

The tiles show values such as `1.48 mi` and `00:31:41`. Keep using the numeric sensor states for history, automations and totals.
