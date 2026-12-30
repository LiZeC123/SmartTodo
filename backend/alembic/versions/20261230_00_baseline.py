"""Mark the schema that predates note versioning.

Revision ID: 20261230_00
Revises:
"""

revision = "20261230_00"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # This is an adoption baseline. Legacy databases are converted by
    # app.database_migrations before this revision is stamped.
    pass


def downgrade() -> None:
    pass
