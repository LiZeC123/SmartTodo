"""Small, read-only summaries of the canonical activity records."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from datetime import time as datetime_time
from zoneinfo import ZoneInfo

import sqlalchemy as sal

from app.models.clock import ClockEndReason, ClockKind, ClockPhaseType, ClockRecord
from app.models.exercise import ExerciseRecord, ExerciseStatus

ANALYTICS_TIMEZONE = ZoneInfo("Asia/Shanghai")
ALLOWED_DAYS = (7, 30)


def _local_midnight_ms(day: date) -> int:
    local = datetime.combine(day, datetime_time.min, tzinfo=ANALYTICS_TIMEZONE)
    return int(local.timestamp() * 1000)


class AnalyticsManager:
    def __init__(self, db, time_ms: Callable[[], int] | None = None):
        self.db = db
        self.time_ms = time_ms or (lambda: time.time_ns() // 1_000_000)

    def get_overview(self, owner: str, days: int = 7) -> dict:
        if days not in ALLOWED_DAYS:
            raise ValueError("days must be 7 or 30")

        now_ms = self.time_ms()
        today = datetime.fromtimestamp(now_ms / 1000, ANALYTICS_TIMEZONE).date()
        first_day = today - timedelta(days=days - 1)
        dates = [first_day + timedelta(days=offset) for offset in range(days)]
        range_start_ms = _local_midnight_ms(first_day)

        tomato_days = {day.isoformat(): {"completedCount": 0, "focusSeconds": 0} for day in dates}
        rhythm_days = {day.isoformat(): {"activitySeconds": 0, "restSeconds": 0, "completedRounds": 0} for day in dates}
        exercise_days = {day.isoformat(): {"completedCount": 0, "durationSeconds": 0} for day in dates}

        for record in self._clock_records(owner, range_start_ms, now_ms):
            if record.ended_at_ms is None:
                continue
            ended_at_ms = min(record.ended_at_ms, record.scheduled_end_ms, now_ms)
            if ended_at_ms <= record.scheduled_start_ms:
                continue
            if record.kind == ClockKind.Tomato:
                target = tomato_days
                duration_key = "focusSeconds"
            else:
                target = rhythm_days
                duration_key = "activitySeconds" if record.phase_type == ClockPhaseType.Focus else "restSeconds"
            self._add_interval(
                target,
                dates,
                record.scheduled_start_ms,
                ended_at_ms,
                range_start_ms,
                now_ms,
                duration_key,
            )

            if record.kind == ClockKind.Tomato and record.phase_type == ClockPhaseType.Focus:
                if record.end_reason == ClockEndReason.Completed:
                    bucket = self._completion_bucket(tomato_days, dates, ended_at_ms)
                    if bucket is not None:
                        bucket["completedCount"] += 1
            elif record.kind == ClockKind.Rhythm and record.phase_type == ClockPhaseType.Rest:
                if record.end_reason == ClockEndReason.Completed:
                    bucket = self._completion_bucket(rhythm_days, dates, ended_at_ms)
                    if bucket is not None:
                        bucket["completedRounds"] += 1

        for record in self._exercise_records(owner, range_start_ms, now_ms):
            start_ms = self._local_naive_to_ms(record.start_time)
            end_ms = (
                self._local_naive_to_ms(record.end_time)
                if record.end_time is not None
                else start_ms + (record.duration_seconds or 0) * 1000
            )
            end_ms = min(end_ms, now_ms)
            if end_ms <= start_ms:
                continue
            self._add_interval(
                exercise_days,
                dates,
                start_ms,
                end_ms,
                range_start_ms,
                now_ms,
                "durationSeconds",
            )
            bucket = self._completion_bucket(exercise_days, dates, end_ms)
            if bucket is not None:
                bucket["completedCount"] += 1

        return {
            "range": {
                "days": days,
                "from": first_day.isoformat(),
                "to": today.isoformat(),
                "timezone": str(ANALYTICS_TIMEZONE),
            },
            "sources": {
                "tomato": self._source(tomato_days, dates),
                "rhythm": self._source(rhythm_days, dates),
                "exercise": self._source(exercise_days, dates),
            },
        }

    def _clock_records(self, owner: str, range_start_ms: int, range_end_ms: int) -> list[ClockRecord]:
        stmt = (
            sal.select(ClockRecord)
            .where(
                ClockRecord.owner == owner,
                ClockRecord.kind.in_((ClockKind.Tomato, ClockKind.Rhythm)),
                ClockRecord.ended_at_ms.is_not(None),
                ClockRecord.ended_at_ms <= range_end_ms,
                ClockRecord.ended_at_ms > range_start_ms,
                ClockRecord.scheduled_start_ms < range_end_ms,
            )
            .order_by(ClockRecord.id.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def _exercise_records(self, owner: str, range_start_ms: int, range_end_ms: int) -> list[ExerciseRecord]:
        stmt = (
            sal.select(ExerciseRecord)
            .where(
                ExerciseRecord.owner == owner,
                ExerciseRecord.status == ExerciseStatus.Completed,
                ExerciseRecord.start_time < self._ms_to_local_naive(range_end_ms),
            )
            .order_by(ExerciseRecord.id.asc())
        )
        return [
            record
            for record in self.db.execute(stmt).scalars().all()
            if (record.end_time is not None and self._local_naive_to_ms(record.end_time) > range_start_ms)
        ]

    @staticmethod
    def _add_interval(
        buckets: dict[str, dict[str, int]],
        dates: list[date],
        interval_start_ms: int,
        interval_end_ms: int,
        range_start_ms: int,
        range_end_ms: int,
        key: str,
    ) -> None:
        start = max(interval_start_ms, range_start_ms)
        end = min(interval_end_ms, range_end_ms)
        if end <= start:
            return
        for day in dates:
            day_start = _local_midnight_ms(day)
            day_end = _local_midnight_ms(day + timedelta(days=1))
            overlap = max(0, min(end, day_end) - max(start, day_start))
            buckets[day.isoformat()][key] += overlap // 1000

    @staticmethod
    def _completion_bucket(
        buckets: dict[str, dict[str, int]], dates: list[date], ended_at_ms: int
    ) -> dict[str, int] | None:
        ended_day = datetime.fromtimestamp(ended_at_ms / 1000, ANALYTICS_TIMEZONE).date()
        if ended_day not in dates:
            return None
        return buckets.get(ended_day.isoformat())

    @staticmethod
    def _source(buckets: dict[str, dict[str, int]], dates: list[date]) -> dict:
        trend = [{"date": day.isoformat(), **buckets[day.isoformat()]} for day in dates]
        summary = {key: sum(day[key] for day in trend) for key in buckets[dates[0].isoformat()]}
        return {"summary": summary, "trend": trend}

    @staticmethod
    def _local_naive_to_ms(value: datetime) -> int:
        return int(value.replace(tzinfo=ANALYTICS_TIMEZONE).timestamp() * 1000)

    @staticmethod
    def _ms_to_local_naive(value: int) -> datetime:
        return datetime.fromtimestamp(value / 1000, ANALYTICS_TIMEZONE).replace(tzinfo=None)
