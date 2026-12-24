"""Native calendar projection using Home Assistant Core."""

import asyncio
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from types import SimpleNamespace

from ftms.history import History
from homeassistant.components.calendar import CalendarEntity
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM


def test_calendar():
    assert find_spec("ftms.calendar")
    from ftms.calendar import WorkoutCalendar

    start = datetime(2026, 1, 1, 23, 59, tzinfo=UTC)
    end = start + timedelta(minutes=30)
    log = History()
    log.update(
        end,
        belt_state="running",
        time_elapsed=1800,
        distance_total=1609,
        step_count=2300,
        energy_total=75.5,
        speed_instant=4.83,
    )
    log.update(end, belt_state="stopped")
    data = SimpleNamespace(unique_id="abc", device_info={}, history=log)
    calendar = WorkoutCalendar(data)
    assert isinstance(calendar, CalendarEntity)
    assert calendar.unique_id == "abc-workouts"
    assert not calendar.supported_features and calendar.event is None
    hass = SimpleNamespace(config=SimpleNamespace(units=US_CUSTOMARY_SYSTEM))

    def query(a, b):
        return asyncio.run(calendar.async_get_events(hass, a, b))

    assert not query(end, end + timedelta(days=1))
    assert not query(start - timedelta(days=1), start)
    (event,) = query(start + timedelta(minutes=2), end)
    assert event.uid == log.records[0].uid
    assert (event.start, event.end) == (start, end)
    for value in ("1.00 mi", "2.0 mph", "3.0 mph", "2300", "75.5 kcal", "0:30:00"):
        assert value in event.description
    hass.config.units = METRIC_SYSTEM
    assert "1.61 km" in query(start, end)[0].description


def test_platform():
    from ftms import calendar

    assert hasattr(calendar, "async_setup_entry")
    entities = []
    data = SimpleNamespace(unique_id="dev", device_info={}, history=None)
    entry = SimpleNamespace(runtime_data=data)
    asyncio.run(calendar.async_setup_entry(None, entry, entities.extend))
    assert not entities
    data.history = History()
    asyncio.run(calendar.async_setup_entry(None, entry, entities.extend))
    assert [entity.unique_id for entity in entities] == ["dev-workouts"]
