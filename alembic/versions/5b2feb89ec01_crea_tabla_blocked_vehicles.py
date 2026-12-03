"""crea tabla blocked_vehicles

Revision ID: 5b2feb89ec01
Revises: 753c114e1173
Create Date: 2026-12-02 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5b2feb89ec01"
down_revision: str | Sequence[str] | None = "753c114e1173"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "blocked_vehicles",
        sa.Column("vehicle_id", sa.String(length=64), nullable=False),
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("vehicle_id"),
    )


def downgrade() -> None:
    op.drop_table("blocked_vehicles")
