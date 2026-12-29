from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ClockKind:
    Tomato = "tomato"
    Rhythm = "rhythm"
    Exercise = "exercise"


class ClockPhaseType:
    Focus = "focus"
    Rest = "rest"


class ClockEndReason:
    Completed = "completed"
    Stopped = "stopped"


class ClockRun(Base):
    """一次完整的番茄钟、节律时钟或运动计时运行。

    计划在创建时冻结，前端只负责表现时间，服务端根据计划阶段结算。
    运动的计时是正向（countup）、没有计划阶段，因此它在快照里走单独分支，
    也不会创建 ClockRecord。三种活动共用 owner 上的部分唯一索引互斥。
    """

    __tablename__ = "clock_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner: Mapped[str] = mapped_column(String(15), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("item.id", ondelete="SET NULL"), nullable=True, default=None)
    exercise_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("exercise_record.id", ondelete="SET NULL"), nullable=True, default=None
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    focus_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    rest_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ended_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True, default=None)
    end_reason: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (
        CheckConstraint("kind IN ('tomato', 'rhythm', 'exercise')", name="ck_clock_run_kind"),
        CheckConstraint(
            "(kind = 'exercise' AND focus_seconds = 0 AND rest_seconds = 0) "
            "OR (kind IN ('tomato', 'rhythm') AND focus_seconds > 0 AND rest_seconds > 0)",
            name="ck_clock_run_durations",
        ),
        CheckConstraint(
            "(kind = 'exercise' AND planned_rounds = 1) "
            "OR (kind IN ('tomato', 'rhythm') AND planned_rounds > 0)",
            name="ck_clock_run_rounds",
        ),
        CheckConstraint(
            "(ended_at_ms IS NULL AND end_reason IS NULL) OR "
            "(ended_at_ms IS NOT NULL AND end_reason IN ('completed', 'stopped'))",
            name="ck_clock_run_end_state",
        ),
        Index(
            "uq_clock_run_active_owner",
            "owner",
            unique=True,
            sqlite_where=text("ended_at_ms IS NULL"),
        ),
        Index("idx_clock_run_owner_started", "owner", "started_at_ms"),
        Index("idx_clock_run_owner_kind_ended", "owner", "kind", "ended_at_ms"),
        UniqueConstraint("exercise_record_id", name="uq_clock_run_exercise_record"),
    )


class ClockRecord(Base):
    """唯一的时钟时段记录表，同时承载当前计划、结算结果和历史分析。

    ``owner``、``kind``、``title`` 等字段是有意保存的快照：这样时间统计、
    历史检索和旧番茄记录迁移后的数据分析只需要读取这一张表。``clock_run``
    只负责一次运行的计划和状态，不是第二张完成记录表。
    """

    __tablename__ = "clock_record"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clock_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("clock_run.id", ondelete="SET NULL"), nullable=True, default=None
    )
    owner: Mapped[str] = mapped_column(String(15), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("item.id", ondelete="SET NULL"), nullable=True, default=None
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    phase_type: Mapped[str] = mapped_column(String(16), nullable=False)
    planned_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    scheduled_start_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    scheduled_end_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ended_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True, default=None)
    end_reason: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)
    legacy_tomato_record_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("clock_run_id", "sequence", name="uq_clock_record_run_sequence"),
        UniqueConstraint("legacy_tomato_record_id", name="uq_clock_record_legacy_tomato"),
        CheckConstraint("kind IN ('tomato', 'rhythm')", name="ck_clock_record_kind"),
        CheckConstraint("phase_type IN ('focus', 'rest')", name="ck_clock_record_type"),
        CheckConstraint(
            "scheduled_end_ms > scheduled_start_ms OR clock_run_id IS NULL",
            name="ck_clock_record_time_range",
        ),
        CheckConstraint(
            "legacy_tomato_record_id IS NULL OR (kind = 'tomato' AND phase_type = 'focus')",
            name="ck_clock_record_legacy_kind",
        ),
        CheckConstraint(
            "(ended_at_ms IS NULL AND end_reason IS NULL) OR "
            "(ended_at_ms IS NOT NULL AND end_reason IN ('completed', 'stopped'))",
            name="ck_clock_record_end_state",
        ),
        Index(
            "idx_clock_record_due",
            "clock_run_id",
            "ended_at_ms",
            "scheduled_end_ms",
        ),
        Index(
            "idx_clock_record_analysis",
            "owner",
            "kind",
            "phase_type",
            "ended_at_ms",
        ),
    )
