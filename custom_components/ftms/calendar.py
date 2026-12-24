"""Read-only UREVO workout calendar."""

from datetime import timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.const import UnitOfLength


async def async_setup_entry(hass, entry, async_add_entities):
    data = entry.runtime_data
    if data.history is not None:
        async_add_entities([WorkoutCalendar(data)])


class WorkoutCalendar(CalendarEntity):
    """Show completed sessions, never a synthetic current or next event."""

    _attr_has_entity_name = True
    _attr_name = "Workouts"
    _attr_should_poll = False
    _attr_supported_features = 0

    def __init__(self, data):
        self._attr_unique_id = f"{data.unique_id}-workouts"
        self._attr_device_info = data.device_info
        self.history = data.history

    @property
    def event(self) -> None:
        return None

    async def async_get_events(self, hass, start_date, end_date) -> list[CalendarEvent]:
        imperial = hass.config.units.length_unit == UnitOfLength.MILES
        unit, speed, scale = ("mi", "mph", 1.609344) if imperial else ("km", "km/h", 1)
        events = []
        for work in sorted(self.history.records, key=lambda item: item.start):
            if work.end <= start_date or work.start >= end_date:
                continue
            distance = work.metres / 1000 / scale
            average = distance * 3600 / work.seconds
            events.append(
                CalendarEvent(
                    start=work.start,
                    end=work.end,
                    uid=work.uid,
                    summary=f"Treadmill · {distance:.2f} {unit}",
                    description=(
                        f"Active time: {timedelta(seconds=work.seconds)}\n"
                        f"Distance: {distance:.2f} {unit}\n"
                        f"Steps: {work.steps}\nCalories: {work.kcal:.1f} kcal\n"
                        f"Average speed: {average:.1f} {speed}\n"
                        f"Peak speed: {work.peak / scale:.1f} {speed}"
                    ),
                )
            )
        return events
