"""Completed URTM041 workouts from vendor telemetry (SI units)."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from uuid import uuid4


@dataclass
class Workout:
    uid: str
    start: datetime
    end: datetime
    seconds: int = 0
    steps: int = 0
    metres: int = 0
    kcal: float = 0
    peak: float = 0

    @classmethod
    def load(cls, data):
        return cls(
            **{
                **data,
                "start": datetime.fromisoformat(data["start"]),
                "end": datetime.fromisoformat(data["end"]),
            }
        )

    def dump(self):
        return {
            **asdict(self),
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
        }


TIMEOUT = timedelta(minutes=10)


class History:
    def __init__(self, data=None):
        data = data or {}
        self.paused = data.get("paused", False)
        self.records = [Workout.load(item) for item in data.get("records", [])]
        self.current = Workout.load(data["current"]) if data.get("current") else None

    def dump(self):
        return {
            "records": [r.dump() for r in self.records],
            "paused": self.paused,
            "current": self.current.dump() if self.current else None,
        }

    def expire(self, now):
        if self.current and now - self.current.end >= TIMEOUT:
            self.finish()

    def finish(self):
        if (work := self.current) and work.seconds >= 30:
            self.records.append(work)
        self.current = None

    def update(
        self,
        now,
        *,
        belt_state=None,
        time_elapsed=None,
        step_count=0,
        distance_total=0,
        energy_total=0,
        speed_instant=0,
        **unused,
    ):
        # A reconnect can deliver the same counters even after a long gap.
        continuous = (
            self.current
            and time_elapsed is not None
            and time_elapsed >= self.current.seconds
            and time_elapsed > (now - self.current.end).total_seconds()
        )
        if not self.paused and not continuous:
            self.expire(now)
        if (
            self.current
            and time_elapsed is not None
            and time_elapsed < self.current.seconds
            and (belt_state == "running" or (not belt_state and not self.paused))
        ):
            self.finish()
            belt_state = "running"
        if not self.current and belt_state == "running":
            self.current = Workout(
                uuid4().hex, now - timedelta(seconds=time_elapsed or 0), now
            )
        if not (work := self.current):
            return
        work.seconds = max(work.seconds, time_elapsed or 0)
        work.steps = max(work.steps, step_count)
        work.metres = max(work.metres, distance_total)
        work.kcal = max(work.kcal, energy_total)
        work.peak = max(work.peak, speed_instant)
        if belt_state == "running":
            self.paused = False
        if not self.paused:
            work.end = now
        if belt_state == "paused":
            self.paused = True
        if belt_state in ("stopped", "sleeping", "standby"):
            self.finish()
