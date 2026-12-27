from datetime import datetime, timedelta

from app.algo.tomato_record_stat import calculate_metrics
from app.models.clock import ClockKind, ClockPhaseType, ClockRecord

owner = "user"
name = "MockItem"


def test_calculate_metrics():
    start_time = datetime(year=2026, month=1, day=1, hour=8)
    finish_time = datetime(year=2026, month=1, day=1, hour=8, minute=30)
    delta = timedelta(hours=7)

    records = []
    for i in range(1, 100):
        records.append(
            ClockRecord(
                id=i,
                owner=owner,
                kind=ClockKind.Tomato,
                title=name,
                sequence=1,
                round_number=1,
                phase_type=ClockPhaseType.Focus,
                planned_seconds=1800,
                scheduled_start_ms=int(start_time.timestamp() * 1000),
                scheduled_end_ms=int(finish_time.timestamp() * 1000),
                ended_at_ms=int(finish_time.timestamp() * 1000),
                end_reason="completed",
            )
        )
        start_time += delta
        finish_time += delta

    stat = calculate_metrics(records)
    assert stat is not None
