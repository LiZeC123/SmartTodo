from datetime import datetime, timedelta

import sqlalchemy as sal

from app.models.exercise import ExerciseRecord, ExerciseStatus
from app.tools.time import get_str_from_datetime, now, today_begin

MAX_ACTIVITY_LENGTH = 80
MAX_QUERY_DAYS = 365
MAX_QUERY_RECORDS = 50


class ExerciseManager:
    def __init__(self, db):
        self.db = db

    def start_exercise(self, activity: str, owner: str) -> tuple[ExerciseRecord | None, str]:
        try:
            normalized_activity = self._normalize_activity(activity)
        except ValueError as e:
            return None, str(e)

        active = self.get_active(owner)
        if active is not None:
            return None, f"启动失败: 已有进行中的运动[{active.activity}]"

        record = ExerciseRecord(
            owner=owner,
            activity=normalized_activity,
            start_time=now(),
            status=ExerciseStatus.Active,
        )
        self.db.add(record)
        self.db.flush()
        return record, ""

    def finish_exercise(
        self,
        owner: str,
        record_id: int | None = None,
        *,
        ended_at: datetime | None = None,
        ended_minutes_ago: int | None = None,
        duration_minutes: int | None = None,
    ) -> tuple[ExerciseRecord | None, str]:
        try:
            ended_minutes_ago = self._optional_int(ended_minutes_ago, "距结束分钟数", allow_zero=True)
            duration_minutes = self._optional_int(duration_minutes, "运动时长")
            self._check_single_time_adjustment((ended_at, ended_minutes_ago, duration_minutes))
        except ValueError as e:
            return None, str(e)

        record, message = self._get_record(owner, record_id, active_only=True)
        if record is None:
            return None, message

        current_time = now()
        if ended_at is not None:
            end_time = ended_at
        elif ended_minutes_ago is not None:
            end_time = current_time - timedelta(minutes=ended_minutes_ago)
        elif duration_minutes is not None:
            end_time = record.start_time + timedelta(minutes=duration_minutes)
        else:
            end_time = current_time

        try:
            self._validate_time_range(record.start_time, end_time, current_time)
        except ValueError as e:
            return None, str(e)

        record.end_time = end_time
        record.duration_seconds = int((end_time - record.start_time).total_seconds())
        record.status = ExerciseStatus.Completed
        self.db.flush()
        return record, ""

    def correct_exercise(
        self,
        owner: str,
        record_id: int,
        *,
        activity: str | None = None,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
        duration_minutes=None,
    ) -> tuple[ExerciseRecord | None, str]:
        try:
            record_id = self._required_int(record_id, "记录ID")
            duration_minutes = self._optional_int(duration_minutes, "运动时长")
            if activity is not None:
                activity = self._normalize_activity(activity)
            if duration_minutes is not None and ended_at is not None:
                raise ValueError("不能同时提供实际时长和结束时间")
        except ValueError as e:
            return None, str(e)

        record = self.db.scalar(
            sal.select(ExerciseRecord).where(ExerciseRecord.id == record_id, ExerciseRecord.owner == owner)
        )
        if record is None:
            return None, "未找到对应的运动记录"
        if record.status != ExerciseStatus.Completed:
            return None, "进行中的运动记录请使用结束工具"
        if activity is None and started_at is None and ended_at is None and duration_minutes is None:
            return None, "没有提供需要修正的内容"

        new_start = started_at if started_at is not None else record.start_time
        if duration_minutes is not None:
            new_end = new_start + timedelta(minutes=duration_minutes)
        elif ended_at is not None:
            new_end = ended_at
        else:
            new_end = record.end_time

        if new_end is None:
            return None, "运动记录缺少结束时间"
        try:
            self._validate_time_range(new_start, new_end, now())
        except ValueError as e:
            return None, str(e)

        if activity is not None:
            record.activity = activity
        record.start_time = new_start
        record.end_time = new_end
        record.duration_seconds = int((new_end - new_start).total_seconds())
        self.db.flush()
        return record, ""

    def record_exercise(
        self,
        owner: str,
        activity: str,
        *,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
        duration_minutes=None,
    ) -> tuple[ExerciseRecord | None, str]:
        try:
            activity = self._normalize_activity(activity)
            duration_minutes = self._optional_int(duration_minutes, "运动时长")
            if started_at is not None and ended_at is not None and duration_minutes is not None:
                raise ValueError("开始时间、结束时间和时长不能同时提供")
        except ValueError as e:
            return None, str(e)

        current_time = now()
        if started_at is not None:
            start_time = started_at
            if ended_at is not None:
                end_time = ended_at
            elif duration_minutes is not None:
                end_time = start_time + timedelta(minutes=duration_minutes)
            else:
                end_time = current_time
        elif duration_minutes is not None:
            end_time = ended_at if ended_at is not None else current_time
            start_time = end_time - timedelta(minutes=duration_minutes)
        else:
            return None, "补录需要提供开始时间或运动时长"

        try:
            self._validate_time_range(start_time, end_time, current_time)
        except ValueError as e:
            return None, str(e)

        record = ExerciseRecord(
            owner=owner,
            activity=activity,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=int((end_time - start_time).total_seconds()),
            status=ExerciseStatus.Completed,
        )
        self.db.add(record)
        self.db.flush()
        return record, ""

    def query_exercise(self, owner: str, days=7) -> tuple[dict | None, str]:
        try:
            days = self._required_int(days, "查询天数")
        except ValueError as e:
            return None, str(e)
        if days > MAX_QUERY_DAYS:
            return None, f"查询天数不能超过{MAX_QUERY_DAYS}天"

        current_time = now()
        start_time = today_begin() - timedelta(days=days - 1)
        stmt = (
            sal.select(ExerciseRecord)
            .where(
                ExerciseRecord.owner == owner,
                ExerciseRecord.status == ExerciseStatus.Completed,
                ExerciseRecord.start_time >= start_time,
            )
            .order_by(ExerciseRecord.start_time.desc(), ExerciseRecord.id.desc())
        )
        records = self.db.execute(stmt).scalars().all()
        active = self.get_active(owner)
        return {
            "days": days,
            "from": get_str_from_datetime(start_time),
            "to": get_str_from_datetime(current_time),
            "totalCount": len(records),
            "totalDurationSeconds": sum(r.duration_seconds or 0 for r in records),
            "active": self.to_dict(active) if active is not None else None,
            "records": [self.to_dict(record) for record in records[:MAX_QUERY_RECORDS]],
        }, ""

    def get_active(self, owner: str) -> ExerciseRecord | None:
        stmt = sal.select(ExerciseRecord).where(
            ExerciseRecord.owner == owner,
            ExerciseRecord.status == ExerciseStatus.Active,
        )
        return self.db.scalar(stmt)

    def _get_record(
        self, owner: str, record_id: int | None, *, active_only: bool = False
    ) -> tuple[ExerciseRecord | None, str]:
        if record_id is not None:
            try:
                record_id = self._required_int(record_id, "记录ID")
            except ValueError as e:
                return None, str(e)
            record = self.db.scalar(
                sal.select(ExerciseRecord).where(ExerciseRecord.id == record_id, ExerciseRecord.owner == owner)
            )
            if record is None:
                return None, "未找到对应的运动记录"
            if active_only and record.status != ExerciseStatus.Active:
                return None, "该运动记录已经结束"
            return record, ""

        active = self.get_active(owner)
        if active is None:
            return None, "当前没有进行中的运动记录"
        return active, ""

    @staticmethod
    def to_dict(record: ExerciseRecord) -> dict:
        duration_seconds = record.duration_seconds
        return {
            "id": record.id,
            "activity": record.activity,
            "status": record.status,
            "startTime": get_str_from_datetime(record.start_time),
            "endTime": get_str_from_datetime(record.end_time) if record.end_time else None,
            "durationSeconds": duration_seconds,
            "durationMinutes": round(duration_seconds / 60, 1) if duration_seconds is not None else None,
            "note": record.note,
        }

    @staticmethod
    def _normalize_activity(activity) -> str:
        if not isinstance(activity, str):
            raise ValueError("运动类型必须为文本")
        normalized = " ".join(activity.split())
        if not normalized:
            raise ValueError("运动类型不能为空")
        if len(normalized) > MAX_ACTIVITY_LENGTH:
            raise ValueError(f"运动类型不能超过{MAX_ACTIVITY_LENGTH}个字符")
        return normalized

    @staticmethod
    def _optional_int(value, label: str, *, allow_zero: bool = False) -> int | None:
        if value is None:
            return None
        return ExerciseManager._required_int(value, label, allow_zero=allow_zero)

    @staticmethod
    def _required_int(value, label: str, *, allow_zero: bool = False) -> int:
        if isinstance(value, bool):
            raise ValueError(f"{label}必须为整数")
        try:
            result = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label}必须为整数") from None
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"{label}必须为整数")
        if result < 0 or (result == 0 and not allow_zero):
            raise ValueError(f"{label}必须为正整数")
        return result

    @staticmethod
    def _check_single_time_adjustment(values: tuple) -> None:
        if sum(value is not None for value in values) > 1:
            raise ValueError("一次只能提供一种时间修正方式")

    @staticmethod
    def _validate_time_range(start_time: datetime, end_time: datetime, current_time: datetime) -> None:
        if end_time <= start_time:
            raise ValueError("结束时间必须晚于开始时间")
        if end_time > current_time:
            raise ValueError("结束时间不能晚于当前时间")
