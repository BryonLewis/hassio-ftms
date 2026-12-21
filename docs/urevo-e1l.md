# UREVO SpaceWalk E1L compatibility

## Bluetooth control point write mode

Some FTMS machines, including URTM041, advertise only Write Without Response on the Fitness Machine Control Point. The standard pyftms 0.4.10 client requests acknowledged writes unconditionally, and these devices reject that request with GATT error 3.

The integration supplies a compatible Bleak client for pyftms connections. It uses an unacknowledged write only when the control point advertises that capability and lacks standard Write. Devices supporting Write continue to use acknowledged writes. The FTMS control-point indication is still awaited to determine the result.

No changes to the installed pyftms package are required. Restart Home Assistant after installing this custom integration. If a different fitness app is connected to the treadmill, disconnect it before pairing in Home Assistant.

Upstream report: [hassio-ftms issue #62](https://github.com/dudanov/hassio-ftms/issues/62).
