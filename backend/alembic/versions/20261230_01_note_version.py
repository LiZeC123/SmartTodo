"""Add the optimistic document version to notes.

Revision ID: 20261230_01
Revises: 20261230_00
"""

import sqlalchemy as sa

from alembic import op

revision = "20261230_01"
down_revision = "20261230_00"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "note",
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
    )


def downgrade() -> None:
    with op.batch_alter_table("note") as batch:
        batch.drop_column("version")
