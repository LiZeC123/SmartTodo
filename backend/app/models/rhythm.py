from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RhythmPhaseType:
    Activity = "activity"
    Rest = "rest"


class RhythmEndReason:
    Completed = "completed"
    Stopped = "stopped"


class RhythmSession(Base):
    __tablename__ = "rhythm_session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner: Mapped[str] = mapped_column(String(15), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    activity_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    rest_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    planned_ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    end_reason: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)

    __table_args__ = (
        Index(
            "uq_rhythm_session_active_owner",
            "owner",
            unique=True,
            sqlite_where=text("ended_at IS NULL"),
        ),
        Index("idx_rhythm_session_owner_started", "owner", "started_at"),
    )


class RhythmPhase(Base):
    __tablename__ = "rhythm_phase"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("rhythm_session.id"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    phase_type: Mapped[str] = mapped_column(String(16), nullable=False)
    planned_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    end_reason: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)

    __table_args__ = (
        Index("uq_rhythm_phase_session_sequence", "session_id", "sequence", unique=True),
        Index("idx_rhythm_phase_session_started", "session_id", "started_at"),
    )
