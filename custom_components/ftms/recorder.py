"""Checkpoint UREVO telemetry independently of the enabled sensors."""

from homeassistant.helpers.storage import Store
from homeassistant.util.dt import utcnow
from pyftms.client.backends.event import UpdateEvent

from .history import History


class WorkoutRecorder:
    def __init__(self):
        self.history = None
        self.pending = []
        self.closed = False
        self.scheduled = False

    async def async_start(self, hass, entry):
        self.store = Store(hass, 1, f"ftms.workouts.{entry.entry_id}")
        self.history = History(await self.store.async_load())
        for now, values in self.pending:
            self._apply(now, values)
        self.pending.clear()

    def receive(self, event):
        if self.closed or not isinstance(event, UpdateEvent):
            return
        now = utcnow()
        if self.history is None:
            self.pending.append((now, event.event_data))
        else:
            self._apply(now, event.event_data)

    def _apply(self, now, values):
        assert self.history is not None
        before = self.history.current
        self.history.update(now, **values)
        if before is not self.history.current:
            self.store.async_delay_save(self._snapshot, 1)
            self.scheduled = True
        elif before and not self.scheduled:
            self.store.async_delay_save(self._snapshot, 30)
            self.scheduled = True

    def _snapshot(self):
        assert self.history is not None
        self.scheduled = False
        return self.history.dump()

    async def async_close(self):
        self.closed = True
        if self.history and self.scheduled:
            await self.store.async_save(self._snapshot())
