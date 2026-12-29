"""Account-scoped clock state and server-side time settlement.

The database stores plans and effective times, not a continuously running
timer.  Every read or command first settles all phases whose scheduled end is
already in the past.  This makes navigation, background tabs and browser sleep
irrelevant to the correctness of the clock.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timedelta

import sqlalchemy as sal
from sqlalchemy.exc import IntegrityError

from app.models.clock import ClockEndReason, ClockKind, ClockPhaseType, ClockRecord, ClockRun
from app.models.exercise import ExerciseRecord, ExerciseStatus
from app.models.item import Item
from app.services.event_log_manager import EventManager
from app.services.item_manager import ItemManager
from app.tools.time import format_timedelta

TOMATO_FOCUS_SECONDS = 25 * 60
TOMATO_REST_SECONDS = 5 * 60
DEFAULT_ACTIVITY_MINUTES = 45
DEFAULT_REST_MINUTES = 10
DEFAULT_ROUNDS = 2
MAX_ACTIVITY_MINUTES = 240
MAX_REST_MINUTES = 120
MAX_ROUNDS = 12
MAX_TOTAL_SECONDS = 24 * 60 * 60
MAX_TITLE_LENGTH = 80
RECENT_NAME_LIMIT = 8


def current_time_ms() -> int:
    return time.time_ns() // 1_000_000


class ClockService:
    def __init__(
        self,
        db,
        item_manager: ItemManager | None = None,
        event_manager: EventManager | None = None,
        time_ms: Callable[[], int] = current_time_ms,
    ) -> None:
        self.db = db
        self.item_manager = item_manager
        self.event_manager = event_manager
        self.time_ms = time_ms

    # ------------------------------------------------------------------
    # Reads and time settlement
    # ------------------------------------------------------------------

    def _active_run(self, owner: str) -> ClockRun | None:
        stmt = (
            sal.select(ClockRun)
            .where(ClockRun.owner == owner, ClockRun.ended_at_ms.is_(None))
            .order_by(ClockRun.id.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(stmt)

    def _records(self, run_id: int) -> list[ClockRecord]:
        stmt = (
            sal.select(ClockRecord)
            .where(ClockRecord.clock_run_id == run_id)
            .order_by(ClockRecord.sequence.asc())
            .execution_options(populate_existing=True)
        )
        return list(self.db.execute(stmt).scalars().all())

    def snapshot(self, owner: str, at_ms: int | None = None) -> dict:
        """Return the canonical read model after settling due phases."""
        now_ms = self.time_ms() if at_ms is None else at_ms
        self.reconcile(owner, now_ms)
        run = self._active_run(owner)
        result: dict = {"serverNowMs": now_ms, "active": None}
        if run is None:
            return result

        # 运动是正向计时（countup）：没有预先计划的阶段，也没有终点。
        # 其开始时间就是 ExerciseRecord.start_time，由服务端统一换算已运动时长。
        if run.kind == ClockKind.Exercise:
            if not self._exercise_clock_still_active(run, owner):
                self._end_run(run, now_ms, ClockEndReason.Completed)
                self.db.expire_all()
                return result
            result["active"] = {
                "id": run.id,
                "kind": ClockKind.Exercise,
                "mode": "countup",
                "title": run.title,
                "exerciseRecordId": run.exercise_record_id,
                "startedAtMs": run.started_at_ms,
                "elapsedMs": max(0, now_ms - run.started_at_ms),
                "revision": run.revision,
            }
            return result

        record = self._current_record(run.id, now_ms)
        if record is None:
            # A defensively settled run without a current phase must not keep
            # holding the account's single active-clock slot.
            self._end_run(run, now_ms, ClockEndReason.Completed)
            self.db.expire_all()
            return result

        phases = self._records(run.id)
        clock_ends_at = max(p.scheduled_end_ms for p in phases)
        result["active"] = {
            "id": run.id,
            "kind": run.kind,
            "title": run.title,
            "itemId": run.item_id,
            "phaseId": record.id,
            "phase": record.phase_type,
            "round": record.round_number,
            "totalRounds": run.planned_rounds,
            "focusSeconds": run.focus_seconds,
            "restSeconds": run.rest_seconds,
            "phaseSeconds": record.planned_seconds,
            "phaseStartedAtMs": record.scheduled_start_ms,
            "phaseEndsAtMs": record.scheduled_end_ms,
            "clockEndsAtMs": clock_ends_at,
            "remainingMs": max(0, record.scheduled_end_ms - now_ms),
            "revision": run.revision,
        }
        return result

    def _exercise_clock_still_active(self, run: ClockRun, owner: str) -> bool:
        if run.kind != ClockKind.Exercise or run.exercise_record_id is None:
            return False
        record = self.db.get(ExerciseRecord, run.exercise_record_id)
        return (
            record is not None
            and record.owner == owner
            and record.status == ExerciseStatus.Active
        )

    def _current_record(self, run_id: int, now_ms: int) -> ClockRecord | None:
        stmt = (
            sal.select(ClockRecord)
            .where(
                ClockRecord.clock_run_id == run_id,
                ClockRecord.ended_at_ms.is_(None),
                ClockRecord.scheduled_start_ms <= now_ms,
                ClockRecord.scheduled_end_ms > now_ms,
            )
            .order_by(ClockRecord.sequence.asc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def reconcile(self, owner: str, at_ms: int | None = None) -> None:
        """Settle every phase that is due according to server time.

        Claims use a conditional UPDATE on ``ended_at_ms IS NULL`` so two
        requests cannot apply the tomato completion effect for one record
        twice.  A completed focus remains in ``clock_record`` as its record.
        """
        now_ms = self.time_ms() if at_ms is None else at_ms
        run = self._active_run(owner)
        if run is None:
            return

        # 运动计时不按阶段结算，只做业务记录一致性兜底，绝不自动结束。
        if run.kind == ClockKind.Exercise:
            if not self._exercise_clock_still_active(run, owner):
                self._end_run(run, now_ms, ClockEndReason.Completed)
                self.db.expire_all()
            return

        phases = self._records(run.id)
        changed = False
        for phase in phases:
            if phase.ended_at_ms is not None or phase.scheduled_end_ms > now_ms:
                continue

            if run.kind == ClockKind.Tomato and phase.phase_type == ClockPhaseType.Focus:
                if not self._can_count_focus(run):
                    self._claim_record(phase, now_ms, ClockEndReason.Stopped)
                    self._end_run(run, now_ms, ClockEndReason.Stopped)
                    changed = True
                    break

            if not self._claim_record(phase, phase.scheduled_end_ms, ClockEndReason.Completed):
                continue
            changed = True
            if run.kind == ClockKind.Tomato and phase.phase_type == ClockPhaseType.Focus:
                self._apply_focus_completion(run)

        # A focus clock whose task was completed or deleted elsewhere must not
        # keep occupying the active-clock slot until its originally planned
        # boundary.  A rest phase is still allowed to finish normally.
        if run.kind == ClockKind.Tomato:
            current = self._current_record(run.id, now_ms)
            if (
                current is not None
                and current.phase_type == ClockPhaseType.Focus
                and current.ended_at_ms is None
                and not self._can_count_focus(run)
            ):
                self._claim_record(current, now_ms, ClockEndReason.Stopped)
                self._end_run(run, now_ms, ClockEndReason.Stopped)
                changed = True

        if changed:
            self._bump_revision(run, now_ms)

        # If every planned phase has been settled, close the run at the last
        # scheduled boundary rather than at the time this request happened.
        remaining = self.db.scalar(
            sal.select(sal.func.count(ClockRecord.id)).where(
                ClockRecord.clock_run_id == run.id,
                ClockRecord.ended_at_ms.is_(None),
            )
        )
        if remaining == 0:
            last_phase = phases[-1]
            self._end_run(run, last_phase.scheduled_end_ms, ClockEndReason.Completed)
        self.db.expire_all()

    def _claim_record(self, record: ClockRecord, ended_at_ms: int, reason: str) -> bool:
        result = self.db.execute(
            sal.update(ClockRecord)
            .where(ClockRecord.id == record.id, ClockRecord.ended_at_ms.is_(None))
            .values(ended_at_ms=ended_at_ms, end_reason=reason)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def _bump_revision(self, run: ClockRun, at_ms: int) -> None:
        self.db.execute(
            sal.update(ClockRun)
            .where(ClockRun.id == run.id)
            .values(revision=ClockRun.revision + 1, updated_at_ms=at_ms)
            .execution_options(synchronize_session=False)
        )

    def _end_run(self, run: ClockRun, at_ms: int, reason: str) -> None:
        result = self.db.execute(
            sal.update(ClockRun)
            .where(ClockRun.id == run.id, ClockRun.ended_at_ms.is_(None))
            .values(
                ended_at_ms=at_ms,
                end_reason=reason,
                revision=ClockRun.revision + 1,
                updated_at_ms=at_ms,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount:
            run.ended_at_ms = at_ms
            run.end_reason = reason
            run.updated_at_ms = at_ms

    def _can_count_focus(self, run: ClockRun) -> bool:
        if run.item_id is None or self.item_manager is None:
            return False
        item = self.db.get(Item, run.item_id)
        return item is not None and item.owner == run.owner and item.used_tomato < item.expected_tomato

    def _apply_focus_completion(self, run: ClockRun) -> None:
        if run.item_id is None:
            return
        if self.item_manager is None:
            return
        item = self.db.get(Item, run.item_id)
        if item is None or item.owner != run.owner:
            return
        if not self.item_manager.increase_used_tomato(run.item_id, run.owner):
            return

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    def start_tomato(self, owner: str, item_id: int) -> tuple[dict | None, str]:
        now_ms = self.time_ms()
        self.reconcile(owner, now_ms)
        current = self._active_run(owner)
        if current is not None:
            if current.kind == ClockKind.Rhythm:
                return None, "启动失败: 当前存在进行中的节律时钟"
            if current.kind == ClockKind.Exercise:
                return None, "启动失败: 当前存在进行中的运动"
            return None, "启动失败: 当前存在正在执行的番茄钟"

        item = self.db.scalar(sal.select(Item).where(Item.id == item_id, Item.owner == owner))
        if item is None:
            return None, "启动失败: 待办不存在"
        if item.used_tomato >= item.expected_tomato:
            return None, "启动失败: 当前任务已完成全部番茄钟"

        rounds = item.expected_tomato - item.used_tomato
        try:
            run = self._new_run(
                owner=owner,
                kind=ClockKind.Tomato,
                title=item.name,
                focus_seconds=TOMATO_FOCUS_SECONDS,
                rest_seconds=TOMATO_REST_SECONDS,
                rounds=rounds,
                started_at_ms=now_ms,
                item_id=item.id,
            )
            self._create_records(run, now_ms)
            self.db.flush()
        except IntegrityError:
            # Another tab/device inserted the one active clock first.
            self.db.rollback()
            return None, self._active_clock_message(owner)
        return self.snapshot(owner, now_ms), ""

    def start_rhythm(
        self,
        owner: str,
        title,
        activity_minutes=DEFAULT_ACTIVITY_MINUTES,
        rest_minutes=DEFAULT_REST_MINUTES,
        rounds=DEFAULT_ROUNDS,
    ) -> tuple[dict | None, str]:
        try:
            title = self._normalize_title(title)
            activity_minutes = self._parse_int(activity_minutes, "活动时长", MAX_ACTIVITY_MINUTES)
            rest_minutes = self._parse_int(rest_minutes, "休息时长", MAX_REST_MINUTES)
            rounds = self._parse_int(rounds, "轮数", MAX_ROUNDS)
        except ValueError as exc:
            return None, f"启动失败: {exc}"

        total_seconds = (activity_minutes + rest_minutes) * rounds * 60
        if total_seconds > MAX_TOTAL_SECONDS:
            return None, "启动失败: 本次总时长不能超过24小时"

        now_ms = self.time_ms()
        self.reconcile(owner, now_ms)
        current = self._active_run(owner)
        if current is not None:
            if current.kind == ClockKind.Tomato:
                return None, "启动失败: 当前存在进行中的番茄钟"
            if current.kind == ClockKind.Exercise:
                return None, "启动失败: 当前存在进行中的运动"
            return None, "启动失败: 当前存在进行中的节律时钟"

        try:
            run = self._new_run(
                owner=owner,
                kind=ClockKind.Rhythm,
                title=title,
                focus_seconds=activity_minutes * 60,
                rest_seconds=rest_minutes * 60,
                rounds=rounds,
                started_at_ms=now_ms,
                item_id=None,
            )
            self._create_records(run, now_ms)
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            return None, self._active_clock_message(owner)
        return self.snapshot(owner, now_ms), ""

    def _active_clock_message(self, owner: str) -> str:
        current = self._active_run(owner)
        if current is not None and current.kind == ClockKind.Rhythm:
            return "启动失败: 当前存在进行中的节律时钟"
        if current is not None and current.kind == ClockKind.Exercise:
            return "启动失败: 当前存在进行中的运动"
        if current is not None:
            return "启动失败: 当前存在正在执行的番茄钟"
        return "启动失败: 时钟状态已变化，请重试"

    def create_exercise_run(
        self,
        owner: str,
        title: str,
        exercise_record_id: int,
        started_at_ms: int,
    ) -> ClockRun:
        """Create the count-up clock row after ExerciseManager has checked conflicts.

        The database's per-owner active-clock unique index is still the final
        arbiter.  The caller must let IntegrityError propagate so its enclosing
        savepoint rolls back the newly created exercise record as well.
        """
        run = self._new_run(
            owner=owner,
            kind=ClockKind.Exercise,
            title=title,
            focus_seconds=0,
            rest_seconds=0,
            rounds=1,
            started_at_ms=started_at_ms,
            item_id=None,
        )
        run.exercise_record_id = exercise_record_id
        self.db.flush()
        return run

    def finish_exercise_clock(self, owner: str, exercise_record_id: int, ended_at_ms: int) -> None:
        run = self._active_run(owner)
        if (
            run is None
            or run.kind != ClockKind.Exercise
            or run.exercise_record_id != exercise_record_id
        ):
            return
        self._end_run(run, ended_at_ms, ClockEndReason.Completed)
        self.db.expire_all()

    def _new_run(
        self,
        owner: str,
        kind: str,
        title: str,
        focus_seconds: int,
        rest_seconds: int,
        rounds: int,
        started_at_ms: int,
        item_id: int | None,
    ) -> ClockRun:
        run = ClockRun(
            owner=owner,
            kind=kind,
            item_id=item_id,
            title=title,
            focus_seconds=focus_seconds,
            rest_seconds=rest_seconds,
            planned_rounds=rounds,
            started_at_ms=started_at_ms,
            revision=1,
            created_at_ms=started_at_ms,
            updated_at_ms=started_at_ms,
        )
        self.db.add(run)
        self.db.flush()
        return run

    def _create_records(self, run: ClockRun, start_ms: int) -> None:
        cursor = start_ms
        records: list[ClockRecord] = []
        sequence = 0
        for round_number in range(1, run.planned_rounds + 1):
            for phase_type, duration in (
                (ClockPhaseType.Focus, run.focus_seconds),
                (ClockPhaseType.Rest, run.rest_seconds),
            ):
                sequence += 1
                end_ms = cursor + duration * 1000
                records.append(
                    ClockRecord(
                        clock_run_id=run.id,
                        owner=run.owner,
                        kind=run.kind,
                        item_id=run.item_id,
                        title=run.title,
                        sequence=sequence,
                        round_number=round_number,
                        phase_type=phase_type,
                        planned_seconds=duration,
                        scheduled_start_ms=cursor,
                        scheduled_end_ms=end_ms,
                    )
                )
                cursor = end_ms
        self.db.add_all(records)

    def finish_tomato(self, owner: str, clock_id: int | None = None) -> tuple[bool, str, dict | None]:
        now_ms = self.time_ms()
        self.reconcile(owner, now_ms)
        run = self._active_run(owner)
        if run is None or run.kind != ClockKind.Tomato or (clock_id is not None and run.id != clock_id):
            return False, "当前没有进行中的番茄钟", self.snapshot(owner, now_ms)

        phase = self._current_record(run.id, now_ms)
        if phase is not None and phase.phase_type == ClockPhaseType.Focus:
            if self._can_count_focus(run):
                if self._claim_record(phase, now_ms, ClockEndReason.Completed):
                    self._apply_focus_completion(run)
        elif phase is not None:
            # A completed focus phase followed by rest has already been
            # counted.  Ending the clock from rest must not count it again.
            self._claim_record(phase, now_ms, ClockEndReason.Stopped)

        self._end_run(run, now_ms, ClockEndReason.Completed)
        self.db.expire_all()
        return True, "", self.snapshot(owner, now_ms)

    def cancel_tomato(self, owner: str, clock_id: int | None, reason: str) -> tuple[bool, str, dict | None]:
        now_ms = self.time_ms()
        self.reconcile(owner, now_ms)
        run = self._active_run(owner)
        if run is None or run.kind != ClockKind.Tomato or (clock_id is not None and run.id != clock_id):
            return False, "当前没有进行中的番茄钟", self.snapshot(owner, now_ms)

        phase = self._current_record(run.id, now_ms)
        if phase is not None:
            self._claim_record(phase, now_ms, ClockEndReason.Stopped)
        elapsed_minutes = max(0, now_ms - run.started_at_ms) / 60000
        if self.event_manager is not None:
            self.event_manager.add_event_log(
                owner,
                f"用户取消番茄钟任务[{run.title}]的执行, 取消原因是{reason}. "
                f"该任务在取消前已经执行{elapsed_minutes:.2f}分钟.",
            )
        self._end_run(run, now_ms, ClockEndReason.Stopped)
        self.db.expire_all()
        return True, "", self.snapshot(owner, now_ms)

    def stop_rhythm(self, owner: str, clock_id: int | None = None) -> tuple[bool, str, dict | None]:
        now_ms = self.time_ms()
        self.reconcile(owner, now_ms)
        run = self._active_run(owner)
        if run is None or run.kind != ClockKind.Rhythm or (clock_id is not None and run.id != clock_id):
            return False, "当前没有进行中的节律时钟", self.snapshot(owner, now_ms)

        phase = self._current_record(run.id, now_ms)
        if phase is not None:
            self._claim_record(phase, now_ms, ClockEndReason.Stopped)
        if self.event_manager is not None:
            self.event_manager.add_event_log(owner, f"用户已手动结束当前的节律时钟 [{run.title}]")
        self._end_run(run, now_ms, ClockEndReason.Stopped)
        self.db.expire_all()
        return True, "", self.snapshot(owner, now_ms)

    # ------------------------------------------------------------------
    # History and display helpers
    # ------------------------------------------------------------------

    def get_recent_names(self, owner: str, limit: int = RECENT_NAME_LIMIT) -> list[str]:
        limit = max(1, min(limit, RECENT_NAME_LIMIT))
        stmt = (
            sal.select(ClockRun.title)
            .where(ClockRun.owner == owner, ClockRun.kind == ClockKind.Rhythm)
            .order_by(ClockRun.id.desc())
            .limit(limit * 3)
        )
        names = self.db.execute(stmt).scalars().all()
        return list(dict.fromkeys(names))[:limit]

    def get_history(self, owner: str, limit: int = 10) -> list[dict]:
        limit = max(1, min(limit, 50))
        stmt = (
            sal.select(ClockRun)
            .where(
                ClockRun.owner == owner,
                ClockRun.kind == ClockKind.Rhythm,
                ClockRun.ended_at_ms.is_not(None),
            )
            .order_by(ClockRun.ended_at_ms.desc())
            .limit(limit)
        )
        runs = self.db.execute(stmt).scalars().all()
        return [self._serialize_history(run) for run in runs]

    @staticmethod
    def get_legacy_rhythm(active: dict) -> dict:
        """Adapt the canonical snapshot to the pre-refactor rhythm API shape."""
        phase = "activity" if active["phase"] == ClockPhaseType.Focus else "rest"
        return {
            "sessionId": active["id"],
            "phaseId": active["phaseId"],
            "title": active["title"],
            "phase": phase,
            "round": active["round"],
            "totalRounds": active["totalRounds"],
            "activitySeconds": active["focusSeconds"],
            "restSeconds": active["restSeconds"],
            "phaseStartedAt": ClockService._iso(active["phaseStartedAtMs"]),
            "phaseEndsAt": ClockService._iso(active["phaseEndsAtMs"]),
            "sessionEndsAt": ClockService._iso(active["clockEndsAtMs"]),
            "remainingSeconds": max(0, int((active["remainingMs"] + 999) // 1000)),
        }

    def _serialize_history(self, run: ClockRun) -> dict:
        phases = (
            self.db.execute(
                sal.select(ClockRecord)
                .where(ClockRecord.clock_run_id == run.id)
                .order_by(ClockRecord.sequence.asc())
            )
            .scalars()
            .all()
        )
        ended = [phase for phase in phases if phase.ended_at_ms is not None]
        completed_rounds = sum(
            1
            for phase in ended
            if phase.phase_type == ClockPhaseType.Rest and phase.end_reason == ClockEndReason.Completed
        )
        activity_seconds = sum(
            self._effective_duration(phase) for phase in ended if phase.phase_type == ClockPhaseType.Focus
        )
        rest_seconds = sum(
            self._effective_duration(phase) for phase in ended if phase.phase_type == ClockPhaseType.Rest
        )
        return {
            "id": run.id,
            "title": run.title,
            "endReason": run.end_reason,
            "startedAt": self._iso(run.started_at_ms),
            "endedAt": self._iso(run.ended_at_ms or run.started_at_ms),
            "plannedRounds": run.planned_rounds,
            "completedRounds": completed_rounds,
            "activitySeconds": activity_seconds,
            "restSeconds": rest_seconds,
        }

    @staticmethod
    def _effective_duration(phase: ClockRecord) -> int:
        if phase.ended_at_ms is None:
            return 0
        return (
            max(
                0,
                min(phase.ended_at_ms, phase.scheduled_end_ms) - phase.scheduled_start_ms,
            )
            // 1000
        )

    def get_state_text(self, owner: str) -> str:
        snapshot = self.snapshot(owner)
        active = snapshot["active"]
        if active is None or active["kind"] != ClockKind.Rhythm:
            return ""
        phase = "活动中" if active["phase"] == ClockPhaseType.Focus else "休息中"
        period = "活动" if active["phase"] == ClockPhaseType.Focus else "休息"
        remaining = format_timedelta(timedelta(milliseconds=active["remainingMs"]))
        end_time = datetime.fromtimestamp(active["phaseEndsAtMs"] / 1000).strftime("%H:%M")
        return (
            f"{phase}，第{active['round']}/{active['totalRounds']}轮，"
            f"活动[{active['title']}]，本轮{period}剩余{remaining}，预计{end_time}结束"
        )

    def get_tomato_state(self, owner: str) -> str:
        snapshot = self.snapshot(owner)
        active = snapshot["active"]
        if active is not None and active["kind"] == ClockKind.Tomato:
            remaining_minutes = active["remainingMs"] / 60000
            if active["phase"] == ClockPhaseType.Focus:
                return f"工作状态, 番茄钟任务为[{active['title']}], 工作时间剩余{remaining_minutes:.1f}分钟\n"
            return f"休息状态, 休息时间剩余{remaining_minutes:.1f}分钟\n"
        # 只有番茄钟真正在运行时才注入番茄钟信息；节律时钟、运动或无时钟
        # 都不再产生“规划状态 / 休息时间”之类的替代文本。
        return ""

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_title(title) -> str:
        text = str(title or "").strip()
        if not text:
            raise ValueError("请输入活动名称")
        if len(text) > MAX_TITLE_LENGTH:
            raise ValueError(f"活动名称不能超过{MAX_TITLE_LENGTH}个字符")
        return text

    @staticmethod
    def _parse_int(value, label: str, maximum: int) -> int:
        if isinstance(value, bool):
            raise ValueError(f"{label}必须是整数")
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label}必须是整数") from exc
        if number < 1 or number > maximum:
            raise ValueError(f"{label}必须是 1 到 {maximum} 的整数")
        return number

    @staticmethod
    def _iso(value_ms: int) -> str:
        return datetime.fromtimestamp(value_ms / 1000).astimezone().isoformat(timespec="seconds")
