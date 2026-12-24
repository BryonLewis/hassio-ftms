"""Exercise the storage lifecycle without Bluetooth hardware."""

import asyncio
from importlib.util import find_spec
from types import SimpleNamespace

from homeassistant.core import HomeAssistant
from pyftms.client.backends.event import ControlEvent, UpdateEvent


def test_reload(tmp_path):
    assert find_spec("ftms.recorder")
    from ftms.recorder import WorkoutRecorder

    async def exercise():
        hass = HomeAssistant(str(tmp_path))
        entry = SimpleNamespace(entry_id="abc")
        log = WorkoutRecorder()
        log.receive(
            UpdateEvent("update", {"belt_state": "running", "time_elapsed": 65})
        )
        await log.async_start(hass, entry)
        log.receive(UpdateEvent("update", {"step_count": 84}))
        log.receive(ControlEvent("stop", "callback"))
        uid = log.history.current.uid
        await log.async_close()
        restored = WorkoutRecorder()
        await restored.async_start(hass, entry)
        restored.receive(UpdateEvent("update", {"belt_state": "sleeping"}))
        await restored.async_close()
        last = WorkoutRecorder()
        await last.async_start(hass, entry)
        (record,) = last.history.records
        assert record.steps == 84 and record.uid == uid
        assert last.history.current is None
        await last.async_close()
        await hass.async_stop(force=True)

    asyncio.run(exercise())
