"""add generation metrics

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03 14:29:27.100679

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "experiment_runs", sa.Column("first_text_ms", sa.Double(), nullable=True)
    )
    op.add_column(
        "experiment_runs",
        sa.Column(
            "estimated_cost_usd", sa.Numeric(precision=24, scale=12), nullable=True
        ),
    )
    op.add_column(
        "experiment_runs", sa.Column("cost_source", sa.String(length=24), nullable=True)
    )
    op.add_column(
        "experiment_runs", sa.Column("error_code", sa.String(length=32), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("experiment_runs", "error_code")
    op.drop_column("experiment_runs", "cost_source")
    op.drop_column("experiment_runs", "estimated_cost_usd")
    op.drop_column("experiment_runs", "first_text_ms")
