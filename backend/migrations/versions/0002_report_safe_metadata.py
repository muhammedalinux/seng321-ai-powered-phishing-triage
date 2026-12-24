"""Persist bounded, non-content email metadata and extraction provenance."""

from alembic import op
import sqlalchemy as sa

revision = "0002_report_safe_metadata"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "reports",
        sa.Column("safe_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade() -> None:
    op.drop_column("reports", "safe_metadata")
