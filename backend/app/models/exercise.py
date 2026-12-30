from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ExerciseStatus:
    Active = "active"
    Completed = "completed"


class ExerciseRecord(Base):
    __tablename__ = "exercise_record"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner: Mapped[str] = mapped_column(String(15), nullable=False)
    activity: Mapped[str] = mapped_column(Text, nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    workload: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=ExerciseStatus.Active)

    __table_args__ = (
        Index(
            "uq_exercise_record_active_owner",
            "owner",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
        Index("idx_exercise_record_owner_start", "owner", "start_time"),
    )
