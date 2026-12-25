import math
from datetime import datetime, timedelta

import sqlalchemy as sal

from app.models.rhythm import (
    RhythmEndReason,
    RhythmPhase,
    RhythmPhaseType,
    RhythmSession,
)
from app.services.event_log_manager import EventManager
from app.tools.time import format_timedelta, get_str_from_datetime, now

DEFAULT_ACTIVITY_MINUTES = 45
DEFAULT_REST_MINUTES = 10
DEFAULT_ROUNDS = 2
MAX_ACTIVITY_MINUTES = 240
MAX_REST_MINUTES = 120
MAX_ROUNDS = 12
MAX_TOTAL_SECONDS = 24 * 60 * 60
MAX_TITLE_LENGTH = 80
RECENT_NAME_LIMIT = 8


class RhythmManager:
    def __init__(self, db, em: EventManager):
        self.db = db
        self.event_manager = em

    def start_session(
        self,
        owner: str,
        title: str,
        activity_minutes=DEFAULT_ACTIVITY_MINUTES,
        rest_minutes=DEFAULT_REST_MINUTES,
        rounds=DEFAULT_ROUNDS,
    ) -> tuple[dict | None, str]:
        try:
            normalized_title = self._normalize_title(title)
            activity_minutes = self._parse_positive_int(activity_minutes, "活动时长", MAX_ACTIVITY_MINUTES)
            rest_minutes = self._parse_positive_int(rest_minutes, "休息时长", MAX_REST_MINUTES)
            rounds = self._parse_positive_int(rounds, "轮数", MAX_ROUNDS)
        except ValueError as e:
            return None, f"启动失败: {e}"

        if self.get_current(owner) is not None:
            return None, "启动失败: 当前存在进行中的节律时钟"

        activity_seconds = activity_minutes * 60
        rest_seconds = rest_minutes * 60
        total_seconds = (activity_seconds + rest_seconds) * rounds
        if total_seconds > MAX_TOTAL_SECONDS:
            return None, "启动失败: 本次总时长不能超过24小时"

        started_at = now()
        session = RhythmSession(
            owner=owner,
            title=normalized_title,
            activity_seconds=activity_seconds,
            rest_seconds=rest_seconds,
            planned_rounds=rounds,
            started_at=started_at,
            planned_ends_at=started_at + timedelta(seconds=total_seconds),
        )
        self.db.add(session)
        self.db.flush()

        phase = RhythmPhase(
            session_id=session.id,
            sequence=1,
            round_number=1,
            phase_type=RhythmPhaseType.Activity,
            planned_seconds=activity_seconds,
            started_at=started_at,
        )
        self.db.add(phase)
        self.db.flush()
        return self._serialize_current(session, phase, started_at), ""

    def get_current(self, owner: str) -> dict | None:
        session = self._get_active_session(owner)
        if session is None:
            return None

        current_time = now()
        self._sync_session(session, current_time)
        if session.ended_at is not None:
            return None

        phase = self._get_open_phase(session.id)
        if phase is None:
            return None
        return self._serialize_current(session, phase, current_time)

    def stop_session(self, owner: str) -> bool:
        session = self._get_active_session(owner)
        if session is None:
            return False

        current_time = now()
        self._sync_session(session, current_time)
        if session.ended_at is not None:
            return False

        phase = self._get_open_phase(session.id)
        if phase is None:
            return False

        phase.ended_at = current_time
        phase.end_reason = RhythmEndReason.Stopped
        session.ended_at = current_time
        session.end_reason = RhythmEndReason.Stopped
        self.event_manager.add_event_log(owner, f"用户已手动结束当前的节律时钟 [{session.title}]")
        self.db.flush()
        return True

    def get_recent_names(self, owner: str, limit: int = RECENT_NAME_LIMIT) -> list[str]:
        limit = max(1, min(limit, RECENT_NAME_LIMIT))
        stmt = sal.select(RhythmSession.title).where(RhythmSession.owner == owner).order_by(RhythmSession.id.desc())
        names = self.db.execute(stmt).scalars().all()
        return list(dict.fromkeys(names))[:limit]

    def get_history(self, owner: str, limit: int = 10) -> list[dict]:
        limit = max(1, min(limit, 50))
        stmt = (
            sal.select(RhythmSession)
            .where(RhythmSession.owner == owner, RhythmSession.ended_at.is_not(None))
            .order_by(RhythmSession.ended_at.desc())
            .limit(limit)
        )
        sessions = self.db.execute(stmt).scalars().all()
        return [self._serialize_summary(session) for session in sessions]

    def get_state_text(self, owner: str) -> str:
        state = self.get_current(owner)
        if state is None:
            return ""

        if state["phase"] == RhythmPhaseType.Activity:
            phase = "活动中"
            period = "活动"
        else:
            phase = "休息中"
            period = "休息"

        remaining = format_timedelta(timedelta(seconds=state["remainingSeconds"]))
        end_time = state["sessionEndsAt"][11:16]
        return (
            f"{phase}，第{state['round']}/{state['totalRounds']}轮，"
            f"活动[{state['title']}]，本轮{period}剩余{remaining}，预计{end_time}结束"
        )

    def _get_active_session(self, owner: str) -> RhythmSession | None:
        stmt = (
            sal.select(RhythmSession)
            .where(RhythmSession.owner == owner, RhythmSession.ended_at.is_(None))
            .order_by(RhythmSession.id.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def _get_open_phase(self, session_id: int) -> RhythmPhase | None:
        stmt = (
            sal.select(RhythmPhase)
            .where(RhythmPhase.session_id == session_id, RhythmPhase.ended_at.is_(None))
            .order_by(RhythmPhase.sequence.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def _sync_session(self, session: RhythmSession, current_time: datetime) -> None:
        if session.ended_at is not None:
            return

        phase = self._get_open_phase(session.id)
        while phase is not None and phase.ended_at is None:
            phase_end = phase.started_at + timedelta(seconds=phase.planned_seconds)
            if current_time < phase_end:
                break

            phase.ended_at = phase_end
            phase.end_reason = RhythmEndReason.Completed
            if phase.phase_type == RhythmPhaseType.Rest and phase.round_number == session.planned_rounds:
                session.ended_at = phase_end
                session.end_reason = RhythmEndReason.Completed
                break

            if phase.phase_type == RhythmPhaseType.Activity:
                next_type = RhythmPhaseType.Rest
                next_round = phase.round_number
                next_seconds = session.rest_seconds
            else:
                next_type = RhythmPhaseType.Activity
                next_round = phase.round_number + 1
                next_seconds = session.activity_seconds

            phase = RhythmPhase(
                session_id=session.id,
                sequence=phase.sequence + 1,
                round_number=next_round,
                phase_type=next_type,
                planned_seconds=next_seconds,
                started_at=phase_end,
            )
            self.db.add(phase)
            self.db.flush()
        self.db.flush()

    def _serialize_current(self, session: RhythmSession, phase: RhythmPhase, current_time: datetime) -> dict:
        phase_end = phase.started_at + timedelta(seconds=phase.planned_seconds)
        remaining_seconds = max(0, math.ceil((phase_end - current_time).total_seconds()))
        return {
            "sessionId": session.id,
            "phaseId": phase.id,
            "title": session.title,
            "phase": phase.phase_type,
            "round": phase.round_number,
            "totalRounds": session.planned_rounds,
            "activitySeconds": session.activity_seconds,
            "restSeconds": session.rest_seconds,
            "phaseStartedAt": get_str_from_datetime(phase.started_at),
            "phaseEndsAt": get_str_from_datetime(phase_end),
            "sessionEndsAt": get_str_from_datetime(session.planned_ends_at),
            "remainingSeconds": remaining_seconds,
        }

    def _serialize_summary(self, session: RhythmSession) -> dict:
        phases = (
            self.db.execute(
                sal.select(RhythmPhase).where(RhythmPhase.session_id == session.id).order_by(RhythmPhase.sequence)
            )
            .scalars()
            .all()
        )
        activity_seconds = sum(self._phase_duration(p) for p in phases if p.phase_type == RhythmPhaseType.Activity)
        rest_seconds = sum(self._phase_duration(p) for p in phases if p.phase_type == RhythmPhaseType.Rest)
        completed_rounds = sum(
            1 for p in phases if p.phase_type == RhythmPhaseType.Rest and p.end_reason == RhythmEndReason.Completed
        )
        return {
            "id": session.id,
            "title": session.title,
            "endReason": session.end_reason,
            "startedAt": get_str_from_datetime(session.started_at),
            "endedAt": get_str_from_datetime(session.ended_at) if session.ended_at else None,
            "plannedRounds": session.planned_rounds,
            "completedRounds": completed_rounds,
            "activitySeconds": activity_seconds,
            "restSeconds": rest_seconds,
        }

    @staticmethod
    def _phase_duration(phase: RhythmPhase) -> int:
        if phase.ended_at is None:
            return 0
        return int((phase.ended_at - phase.started_at).total_seconds())

    @staticmethod
    def _normalize_title(title) -> str:
        if not isinstance(title, str):
            raise ValueError("活动名称必须为文本")
        normalized = " ".join(title.split())
        if not normalized:
            raise ValueError("活动名称不能为空")
        if len(normalized) > MAX_TITLE_LENGTH:
            raise ValueError(f"活动名称不能超过{MAX_TITLE_LENGTH}个字符")
        return normalized

    @staticmethod
    def _parse_positive_int(value, label: str, maximum: int) -> int:
        if isinstance(value, bool):
            raise ValueError(f"{label}必须为正整数")
        try:
            result = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label}必须为正整数") from None
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"{label}必须为正整数")
        if result < 1 or result > maximum:
            raise ValueError(f"{label}必须在1到{maximum}之间")
        return result
