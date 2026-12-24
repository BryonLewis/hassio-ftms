"""UREVO session boundaries and persistence."""

from datetime import UTC, datetime, timedelta

from ftms.history import History

START = datetime(2026, 1, 1, 23, 59, tzinfo=UTC)


def history():
    return History()


def test_completed_workout():
    log = history()
    log.update(START, belt_state="running", time_elapsed=0)
    log.update(
        START + timedelta(seconds=90),
        time_elapsed=90,
        step_count=130,
        distance_total=120,
        energy_total=7.2,
        speed_instant=5.1,
    )
    log.update(START + timedelta(seconds=91), belt_state="stopped", time_elapsed=0)
    log.update(START + timedelta(seconds=92), belt_state="sleeping")
    (record,) = log.records
    assert record.start == START
    assert record.end == START + timedelta(seconds=91)
    assert record.seconds == 90
    assert (record.steps, record.metres, record.kcal, record.peak) == (
        130,
        120,
        7.2,
        5.1,
    )
    assert record.uid


def test_pause_stop_and_short_sessions():
    log = history()
    log.update(START, belt_state="running", time_elapsed=3)
    log.update(START + timedelta(seconds=5), belt_state="standby")
    assert not log.records
    log.update(START + timedelta(seconds=10), belt_state="running", time_elapsed=0)
    log.update(START + timedelta(seconds=50), belt_state="pausing", time_elapsed=40)
    log.update(START + timedelta(seconds=51), belt_state="paused")
    log.update(START + timedelta(seconds=150), belt_state="starting")
    log.update(START + timedelta(seconds=151), belt_state="running", time_elapsed=40)
    log.update(START + timedelta(seconds=190), time_elapsed=79)
    log.update(START + timedelta(seconds=191), belt_state="paused")
    log.update(START + timedelta(seconds=240), belt_state="sleeping")
    (record,) = log.records
    assert record.seconds == 79
    assert record.end == START + timedelta(seconds=191)


def test_reset_splits_running_sessions():
    log = history()
    log.update(START, belt_state="running", time_elapsed=80, step_count=150)
    log.update(START + timedelta(seconds=2), time_elapsed=1, step_count=1)
    log.update(START + timedelta(seconds=50), time_elapsed=49, step_count=78)
    log.update(START + timedelta(seconds=51), belt_state="stopped")
    assert [r.steps for r in log.records] == [150, 78]
    assert log.records[0].start == START - timedelta(seconds=80)
    assert log.records[0].uid != log.records[1].uid


def test_checkpoint_reconnect_and_stale_disconnect():
    import json

    log = history()
    log.update(START, belt_state="running", time_elapsed=70, step_count=102)
    uid = log.current.uid
    assert hasattr(log, "dump")
    restored = type(log)(json.loads(json.dumps(log.dump())))
    restored.update(
        START + timedelta(seconds=20), belt_state="running", time_elapsed=90
    )
    assert restored.current.uid == uid
    restored.update(START + timedelta(hours=2), belt_state="sleeping")
    again = type(log)(json.loads(json.dumps(restored.dump())))
    (record,) = again.records
    assert record.uid == uid and record.steps == 102
    assert record.end == START + timedelta(seconds=20)
    assert again.current is None


def test_long_pause_resumes_same_workout():
    log = history()
    log.update(START, belt_state="running", time_elapsed=120)
    log.update(START, belt_state="paused")
    log.update(START + timedelta(minutes=15), belt_state="starting")
    log.update(START + timedelta(minutes=16), belt_state="running", time_elapsed=121)
    log.update(START + timedelta(minutes=17), belt_state="stopped")
    assert len(log.records) == 1


def test_reconnect_continuous_elapsed():
    log = history()
    log.update(START, belt_state="running", time_elapsed=120)
    log.update(START + timedelta(minutes=11), belt_state="running", time_elapsed=780)
    log.update(START + timedelta(minutes=12), belt_state="stopped")
    assert [r.seconds for r in log.records] == [780]
