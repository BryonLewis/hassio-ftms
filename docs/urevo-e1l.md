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
