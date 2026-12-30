from sqlalchemy import (
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PhoneDockCredential(Base):
    """One generation of a user's PhoneDock upload key.

    Revoked rows are deliberately kept: uploads store the credential that first
    accepted them, so historical data remains traceable to its owner.
    """

    __tablename__ = "phone_dock_credential"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(String(15), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    token_hint: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    revoked_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True, default=None)

    __table_args__ = (
        Index(
            "uq_phone_dock_credential_active_owner",
            "owner",
            unique=True,
            sqlite_where=text("revoked_at_ms IS NULL"),
        ),
        Index("idx_phone_dock_credential_owner", "owner"),
    )


class PhoneDockUpload(Base):
    """Protocol-level receipt and deduplication identity.

    This row is retained even after raw or structured detail is purged so a
    PhoneDock re-upload can never restore deleted detail.
    """

    __tablename__ = "phone_dock_upload"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(String(15), nullable=False)
    credential_id: Mapped[int] = mapped_column(ForeignKey("phone_dock_credential.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    upload_id: Mapped[str] = mapped_column(String(36), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    received_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_deleted_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "owner",
            "kind",
            "upload_id",
            "revision",
            name="uq_phone_dock_upload_identity",
        ),
        Index("idx_phone_dock_upload_owner_received", "owner", "received_at_ms"),
    )


class PhoneDockTrack(Base):
    """Summary of one completed PhoneDock track and its SmartTodo exercise."""

    __tablename__ = "phone_dock_track"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    upload_id: Mapped[int] = mapped_column(
        ForeignKey("phone_dock_upload.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    exercise_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("exercise_record.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    exported_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    algorithm_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_session_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    started_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ended_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    active_duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    distance_m: Mapped[float] = mapped_column(Float, nullable=False)
    average_pace_sec_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_point_count: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_point_count: Mapped[int] = mapped_column(Integer, nullable=False)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False)
    details_deleted_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)


class PhoneDockTrackRawPoint(Base):
    __tablename__ = "phone_dock_track_raw_point"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("phone_dock_track.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    time_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    received_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    elapsed_realtime_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_m: Mapped[float] = mapped_column(Float, nullable=False)
    altitude_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    vertical_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_mps: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_accuracy_mps: Mapped[float | None] = mapped_column(Float, nullable=True)
    bearing_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    bearing_accuracy_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False)

    __table_args__ = (UniqueConstraint("track_id", "seq", name="uq_phone_dock_raw_point_track_seq"),)


class PhoneDockTrackComputedPoint(Base):
    __tablename__ = "phone_dock_track_computed_point"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("phone_dock_track.id", ondelete="CASCADE"), nullable=False)
    raw_index: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    rejection: Mapped[str | None] = mapped_column(String(32), nullable=True)
    segment: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_distance_m: Mapped[float] = mapped_column(Float, nullable=False)
    smoothed_speed_mps: Mapped[float | None] = mapped_column(Float, nullable=True)
    pace_sec_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (UniqueConstraint("track_id", "raw_index", name="uq_phone_dock_computed_point_track_raw"),)


class PhoneDockTrackEvent(Base):
    __tablename__ = "phone_dock_track_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("phone_dock_track.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    time_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    elapsed_realtime_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (UniqueConstraint("track_id", "seq", name="uq_phone_dock_event_track_seq"),)
