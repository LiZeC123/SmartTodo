"""Add PhoneDock track uploads, detail data and exercise workload.

Revision ID: 20261230_02
Revises: 20261230_01
"""

import sqlalchemy as sa

from alembic import op

revision = "20261230_02"
down_revision = "20261230_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exercise_record", sa.Column("workload", sa.Text(), nullable=True))

    op.create_table(
        "phone_dock_credential",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner", sa.String(length=15), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_hint", sa.String(length=12), nullable=False),
        sa.Column("created_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("revoked_at_ms", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "uq_phone_dock_credential_active_owner",
        "phone_dock_credential",
        ["owner"],
        unique=True,
        sqlite_where=sa.text("revoked_at_ms IS NULL"),
    )
    op.create_index("idx_phone_dock_credential_owner", "phone_dock_credential", ["owner"])

    op.create_table(
        "phone_dock_upload",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner", sa.String(length=15), nullable=False),
        sa.Column("credential_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("upload_id", sa.String(length=36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("received_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("raw_json", sa.Text(), nullable=True),
        sa.Column("raw_deleted_at_ms", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["credential_id"], ["phone_dock_credential.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner",
            "kind",
            "upload_id",
            "revision",
            name="uq_phone_dock_upload_identity",
        ),
    )
    op.create_index(
        "idx_phone_dock_upload_owner_received",
        "phone_dock_upload",
        ["owner", "received_at_ms"],
    )

    op.create_table(
        "phone_dock_track",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("upload_id", sa.Integer(), nullable=False),
        sa.Column("exercise_record_id", sa.Integer(), nullable=True),
        sa.Column("exported_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("algorithm_version", sa.Integer(), nullable=False),
        sa.Column("source_session_id", sa.BigInteger(), nullable=False),
        sa.Column("started_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("ended_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("active_duration_ms", sa.BigInteger(), nullable=False),
        sa.Column("distance_m", sa.Float(), nullable=False),
        sa.Column("average_pace_sec_per_km", sa.Float(), nullable=True),
        sa.Column("raw_point_count", sa.Integer(), nullable=False),
        sa.Column("computed_point_count", sa.Integer(), nullable=False),
        sa.Column("event_count", sa.Integer(), nullable=False),
        sa.Column("details_deleted_at_ms", sa.BigInteger(), nullable=True),
        sa.Column("created_at_ms", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["exercise_record_id"], ["exercise_record.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["upload_id"], ["phone_dock_upload.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exercise_record_id"),
        sa.UniqueConstraint("upload_id"),
    )

    op.create_table(
        "phone_dock_track_raw_point",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("time_ms", sa.BigInteger(), nullable=False),
        sa.Column("received_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("elapsed_realtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy_m", sa.Float(), nullable=False),
        sa.Column("altitude_m", sa.Float(), nullable=True),
        sa.Column("vertical_accuracy_m", sa.Float(), nullable=True),
        sa.Column("speed_mps", sa.Float(), nullable=True),
        sa.Column("speed_accuracy_mps", sa.Float(), nullable=True),
        sa.Column("bearing_deg", sa.Float(), nullable=True),
        sa.Column("bearing_accuracy_deg", sa.Float(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("is_mock", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["phone_dock_track.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("track_id", "seq", name="uq_phone_dock_raw_point_track_seq"),
    )

    op.create_table(
        "phone_dock_track_computed_point",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("raw_index", sa.Integer(), nullable=False),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        sa.Column("rejection", sa.String(length=32), nullable=True),
        sa.Column("segment", sa.Integer(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("cumulative_distance_m", sa.Float(), nullable=False),
        sa.Column("smoothed_speed_mps", sa.Float(), nullable=True),
        sa.Column("pace_sec_per_km", sa.Float(), nullable=True),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["phone_dock_track.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("track_id", "raw_index", name="uq_phone_dock_computed_point_track_raw"),
    )

    op.create_table(
        "phone_dock_track_event",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("time_ms", sa.BigInteger(), nullable=False),
        sa.Column("elapsed_realtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(["track_id"], ["phone_dock_track.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("track_id", "seq", name="uq_phone_dock_event_track_seq"),
    )


def downgrade() -> None:
    op.drop_table("phone_dock_track_event")
    op.drop_table("phone_dock_track_computed_point")
    op.drop_table("phone_dock_track_raw_point")
    op.drop_table("phone_dock_track")
    op.drop_index("idx_phone_dock_upload_owner_received", table_name="phone_dock_upload")
    op.drop_table("phone_dock_upload")
    op.drop_index("idx_phone_dock_credential_owner", table_name="phone_dock_credential")
    op.drop_index("uq_phone_dock_credential_active_owner", table_name="phone_dock_credential")
    op.drop_table("phone_dock_credential")
    with op.batch_alter_table("exercise_record") as batch:
        batch.drop_column("workload")
