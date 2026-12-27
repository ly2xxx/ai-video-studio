"""The tables. What is searched has a column; the whole object is the JSON in `body`."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Connection,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Body = dict[str, Any]


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012  # SQLAlchemy reads this off the class
        Body: JSON().with_variant(JSONB(), "postgresql"),
        datetime: DateTime(timezone=True),
        str: Text(),
    }


class RunRow(Base):
    __tablename__ = "runs"
    __table_args__ = (Index(None, "created_at", "id"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime]
    body: Mapped[Body]


class ScriptRow(Base):
    __tablename__ = "scripts"

    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[Body]


class EvidenceRow(Base):
    __tablename__ = "evidence"

    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[Body]


class PolicyDecisionRow(Base):
    __tablename__ = "policy_decisions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    script_version: Mapped[int]
    body: Mapped[Body]


class ReviewCommandRow(Base):
    __tablename__ = "review_commands"

    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    script_version: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[Body]


class ApprovalRow(Base):
    __tablename__ = "approvals"

    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    script_version: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[Body]


class RenderJobRow(Base):
    __tablename__ = "render_jobs"

    id: Mapped[str] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    scene_id: Mapped[str]
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    revision: Mapped[int]
    body: Mapped[Body]


class RenderResultRow(Base):
    __tablename__ = "render_results"

    job_id: Mapped[str] = mapped_column(ForeignKey("render_jobs.id"), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    body: Mapped[Body]


class CompensationTaskRow(Base):
    __tablename__ = "compensation_tasks"

    id: Mapped[str] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    body: Mapped[Body]


class AuditEventRow(Base):
    __tablename__ = "audit_events"
    __table_args__ = (UniqueConstraint("run_id", "sequence"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    sequence: Mapped[int]
    body: Mapped[Body]


class RunSpanRow(Base):
    """One step of a trace. It has no foreign key: a trace may come late, or not at all, and nothing depends on it."""

    __tablename__ = "run_spans"

    run_id: Mapped[str] = mapped_column(primary_key=True)
    id: Mapped[str] = mapped_column(primary_key=True)
    started_at: Mapped[datetime]
    body: Mapped[Body]


AUDIT_GUARD = {
    "postgresql": (
        """
        CREATE FUNCTION refuse_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'audit events are never changed or deleted'; END $$
        """,
        """
        CREATE TRIGGER audit_events_only_grow BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION refuse_audit_change()
        """,
    ),
    "sqlite": (
        """
        CREATE TRIGGER audit_events_no_update BEFORE UPDATE ON audit_events
        BEGIN SELECT RAISE(ABORT, 'audit events are never changed or deleted'); END
        """,
        """
        CREATE TRIGGER audit_events_no_delete BEFORE DELETE ON audit_events
        BEGIN SELECT RAISE(ABORT, 'audit events are never changed or deleted'); END
        """,
    ),
}


@event.listens_for(AuditEventRow.__table__, "after_create")
def _guard_audit_events(_table: Table, connection: Connection, **_options: object) -> None:
    """The database itself refuses to rewrite history, whoever asks: the studio, a script or a person at a prompt."""
    for statement in AUDIT_GUARD[connection.dialect.name]:
        connection.exec_driver_sql(statement)
