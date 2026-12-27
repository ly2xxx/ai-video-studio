"""What was found for a run, and what people decided about its scripts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table, number in (("evidence", "position"), ("review_commands", "script_version")):
        op.create_table(
            table,
            sa.Column("run_id", sa.Text, sa.ForeignKey("runs.id"), primary_key=True),
            sa.Column(number, sa.Integer, primary_key=True, autoincrement=False),
            sa.Column("body", JSONB, nullable=False),
        )


def downgrade() -> None:
    op.drop_table("review_commands")
    op.drop_table("evidence")
