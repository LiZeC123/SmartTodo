from collections.abc import Sequence
from datetime import datetime, timedelta

import sqlalchemy as sal

from app.algo.tomato_record_stat import calculate_metrics
from app.models.clock import ClockEndReason, ClockKind, ClockPhaseType, ClockRecord
from app.services.clock_service import ClockService
from app.services.item_manager import ItemManager
from app.tools.time import get_hour_str_from, now, today_begin

WorkTimeSecond = 25 * 60
RestTimeSecond = 5 * 60


class TomatoManager:
    """Tomato-specific facade; all clock timing is owned by ClockService."""

    def __init__(self, item_manager: ItemManager, clock_service: ClockService | None = None):
        self.db = item_manager.db
        self.item_manager = item_manager
        self.event_manager = item_manager.event_manager
        self.clock_service = clock_service or ClockService(self.db, self.item_manager, self.event_manager)

    def start_task(self, xid: int, owner: str) -> tuple[dict | None, str]:
        snapshot, message = self.clock_service.start_tomato(owner, xid)
        if snapshot is None:
            return None, message
        active = snapshot["active"]
        if active is None or active["kind"] != ClockKind.Tomato:
            return None, "启动失败"
        return self._to_legacy(active), ""

    def finish_task(self, xid: int, owner: str) -> bool:
        active = self.clock_service.snapshot(owner)["active"]
        if active is None or active["kind"] != ClockKind.Tomato or active["itemId"] != xid:
            return False
        success, _, _ = self.clock_service.finish_tomato(owner, active["id"])
        return success

    def clear_task(self, xid: int, reason: str, owner: str) -> bool:
        active = self.clock_service.snapshot(owner)["active"]
        if active is None or active["kind"] != ClockKind.Tomato or active["itemId"] != xid:
            return False
        success, _, _ = self.clock_service.cancel_tomato(owner, active["id"], reason)
        return success

    def get_task(self, owner: str) -> dict | None:
        active = self.clock_service.snapshot(owner)["active"]
        if active is None or active["kind"] != ClockKind.Tomato:
            return None
        return self._to_legacy(active)

    def has_task(self, owner) -> bool:
        return self.get_task(owner) is not None

    def get_tomato_state(self, owner: str) -> str:
        return self.clock_service.get_tomato_state(owner)

    def record_tomato_session(
        self, owner: str, title: str, started_at: datetime, ended_at: datetime
    ) -> tuple[ClockRecord | None, str]:
        """Record a completed historical tomato without creating a task or clock run."""
        normalized_title = str(title or "").strip()
        if not normalized_title:
            return None, "记录标题不能为空"
        if len(normalized_title) > 80:
            return None, "记录标题不能超过80个字符"
        if ended_at <= started_at:
            return None, "结束时间必须晚于开始时间"
        if ended_at > now():
            return None, "结束时间不能晚于当前时间"
        duration_seconds = (ended_at - started_at).total_seconds()
        if duration_seconds > 24 * 60 * 60:
            return None, "单次补录不能超过24小时"

        started_ms = int(started_at.timestamp() * 1000)
        ended_ms = int(ended_at.timestamp() * 1000)
        record = ClockRecord(
            clock_run_id=None,
            owner=owner,
            kind=ClockKind.Tomato,
            item_id=None,
            title=normalized_title,
            sequence=1,
            round_number=1,
            phase_type=ClockPhaseType.Focus,
            planned_seconds=max(1, int(round(duration_seconds))),
            scheduled_start_ms=started_ms,
            scheduled_end_ms=ended_ms,
            ended_at_ms=ended_ms,
            end_reason=ClockEndReason.Completed,
        )
        self.db.add(record)
        self.db.flush()
        return record, ""

    @staticmethod
    def _to_legacy(active: dict) -> dict:
        start_time = datetime.fromtimestamp(active["phaseStartedAtMs"] / 1000)
        return {
            "itemId": active["itemId"],
            "taskName": active["title"],
            "clockId": active["id"],
            "phase": active["phase"],
            "startTime": start_time.strftime("%Y-%m-%d %H:%M:%S"),
            "finished": False,
        }


class TomatoRecordManager:
    def __init__(self, tomato_manager: TomatoManager):
        self.tomato_manager = tomato_manager
        self.item_manager = tomato_manager.item_manager
        self.db = self.item_manager.db

    def select_record_after(self, owner: str, time: datetime) -> Sequence[ClockRecord]:
        threshold_ms = int(time.timestamp() * 1000)
        stmt = (
            sal.select(ClockRecord)
            .where(
                ClockRecord.owner == owner,
                ClockRecord.kind == ClockKind.Tomato,
                ClockRecord.phase_type == ClockPhaseType.Focus,
                ClockRecord.ended_at_ms.is_not(None),
                ClockRecord.ended_at_ms > threshold_ms,
            )
            .order_by(ClockRecord.id.asc())
        )
        return self.db.execute(stmt).scalars().all()

    def record_tomato_session(
        self, owner: str, title: str, started_at: datetime, ended_at: datetime
    ) -> tuple[dict | None, str]:
        record, message = self.tomato_manager.record_tomato_session(
            owner, title, started_at, ended_at
        )
        if record is None:
            return None, message
        return {
            "id": record.id,
            "title": record.title,
            "startedAt": datetime.fromtimestamp(record.scheduled_start_ms / 1000).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "endedAt": datetime.fromtimestamp(record.ended_at_ms / 1000).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            if record.ended_at_ms is not None
            else None,
            "durationSeconds": record.planned_seconds,
        }, ""

    def get_time_line_summary(self, owner: str):
        """获取今日番茄钟统计信息以及具体的时间轴"""
        record = self.select_record_after(owner, today_begin())
        items = []
        for entry in record:
            if entry.ended_at_ms is None:
                continue
            start_time = datetime.fromtimestamp(entry.scheduled_start_ms / 1000)
            finish_time = datetime.fromtimestamp(entry.ended_at_ms / 1000)
            items.append(
                {
                    "start": get_hour_str_from(start_time),
                    "finish": get_hour_str_from(finish_time),
                    "title": entry.title,
                }
            )
        return {"counter": self.__time_line_stat(record), "items": items}

    @staticmethod
    def __time_line_stat(data: Sequence[ClockRecord]) -> dict:
        total_seconds = sum(
            max(0, (record.ended_at_ms or record.scheduled_end_ms) - record.scheduled_start_ms) / 1000
            for record in data
        )
        return {"tomatoCounts": len(data), "totalMinutes": int(total_seconds / 60)}

    def get_long_term_stat(self, owner: str):
        start_time = today_begin() - timedelta(days=20)
        records = self.select_record_after(owner, start_time)
        return calculate_metrics(records)

    @staticmethod
    def is_day_rest_time(now_time: datetime) -> str:
        noon_rest_start = datetime(now_time.year, now_time.month, now_time.day, 11, 30, 0)
        noon_rest_end = datetime(now_time.year, now_time.month, now_time.day, 14, 30, 0)
        evening_start = datetime(now_time.year, now_time.month, now_time.day, 17, 30, 0)
        evening_end = datetime(now_time.year, now_time.month, now_time.day, 19, 00, 0)
        night_start = datetime(now_time.year, now_time.month, now_time.day, 21, 00, 0)
        if noon_rest_start < now_time < noon_rest_end:
            return "午间休息时间"
        if evening_start < now_time < evening_end:
            return "晚间休息时间"
        if now_time > night_start:
            return "深夜休息时间"
        return ""

    def get_tomato_state(self, owner: str) -> str:
        return self.tomato_manager.get_tomato_state(owner)
