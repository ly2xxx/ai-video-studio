"""Runs, scripts, decisions, renders and the audit trail that only grows."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TIME = sa.DateTime(timezone=True)


def _run_id(*, primary_key: bool = False) -> sa.Column[str]:
    return sa.Column("run_id", sa.Text, sa.ForeignKey("runs.id"), primary_key=primary_key, nullable=False)


def _body() -> sa.Column[object]:
    return sa.Column("body", JSONB, nullable=False)


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", TIME, nullable=False),
        _body(),
    )
    op.create_index("ix_runs_status", "runs", ["status"])
    op.create_index("ix_runs_created_at_id", "runs", ["created_at", "id"])

    op.create_table(
        "scripts",
        _run_id(primary_key=True),
        sa.Column("version", sa.Integer, primary_key=True, autoincrement=False),
        _body(),
    )
    op.create_table(
        "policy_decisions",
        sa.Column("id", sa.Integer, primary_key=True),
        _run_id(),
        sa.Column("script_version", sa.Integer, nullable=False),
        _body(),
    )
    op.create_index("ix_policy_decisions_run_id", "policy_decisions", ["run_id"])
    op.create_table(
        "approvals",
        _run_id(primary_key=True),
        sa.Column("script_version", sa.Integer, primary_key=True, autoincrement=False),
        _body(),
    )

    op.create_table(
        "render_jobs",
        sa.Column("id", sa.Text, primary_key=True),
        _run_id(),
        sa.Column("scene_id", sa.Text, nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False, unique=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        _body(),
    )
    op.create_index("ix_render_jobs_run_id", "render_jobs", ["run_id"])
    op.create_index("ix_render_jobs_status", "render_jobs", ["status"])
    op.create_table(
        "render_results",
        sa.Column("job_id", sa.Text, sa.ForeignKey("render_jobs.id"), primary_key=True),
        _run_id(),
        _body(),
    )
    op.create_index("ix_render_results_run_id", "render_results", ["run_id"])
    op.create_table(
        "compensation_tasks",
        sa.Column("id", sa.Text, primary_key=True),
        _run_id(),
        sa.Column("status", sa.String(32), nullable=False),
        _body(),
    )
    op.create_index("ix_compensation_tasks_run_id", "compensation_tasks", ["run_id"])
    op.create_index("ix_compensation_tasks_status", "compensation_tasks", ["status"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Text, primary_key=True),
        _run_id(),
        sa.Column("sequence", sa.Integer, nullable=False),
        _body(),
        sa.UniqueConstraint("run_id", "sequence"),
    )
    op.execute(
        """
        CREATE FUNCTION refuse_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'audit events are never changed or deleted'; END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_events_only_grow BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION refuse_audit_change()
        """
    )


def downgrade() -> None:
    for table in (
        "audit_events",
        "compensation_tasks",
        "render_results",
        "render_jobs",
        "approvals",
        "policy_decisions",
        "scripts",
        "runs",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION refuse_audit_change")
