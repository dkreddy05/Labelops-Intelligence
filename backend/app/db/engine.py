"""Database engine creation, schema initialization, and append-only enforcement."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, Engine, create_engine, event, text

from app.db.models import Base

APPEND_ONLY_TABLES: tuple[str, ...] = (
    "manifests",
    "manifest_entries",
    "validation_reports",
    "link_reviews",
    "eco_lifecycle",
    "ccb_decisions",
    "impact_runs",
    "impact_findings",
    "finding_decisions",
    "audit_events",
)

_PG_TRIGGER_FN = """
CREATE OR REPLACE FUNCTION labelops_prevent_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Table % is append-only; % is prohibited (ADR-0002)', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql
"""


def create_db_engine(database_url: str, *, echo: bool = False) -> Engine:
    """Create a SQLAlchemy engine for PostgreSQL (or SQLite in unit tests)."""
    engine = create_engine(database_url, echo=echo, future=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

    return engine


def ensure_append_only_triggers_on_conn(conn: Connection) -> None:
    """Install append-only triggers directly on an active Connection (or Alembic MockConnection)."""
    dialect = conn.dialect.name
    if dialect == "postgresql":
        conn.execute(text(_PG_TRIGGER_FN))
        for table in APPEND_ONLY_TABLES:
            conn.execute(text(f"DROP TRIGGER IF EXISTS trg_{table}_no_update ON {table}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER trg_{table}_no_update "
                    f"BEFORE UPDATE OR DELETE ON {table} "
                    f"FOR EACH ROW EXECUTE FUNCTION labelops_prevent_mutation()"
                )
            )
    elif dialect == "sqlite":
        for table in APPEND_ONLY_TABLES:
            conn.execute(
                text(
                    f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_update "
                    f"BEFORE UPDATE ON {table} "
                    f"BEGIN SELECT RAISE(ABORT, 'Table {table} is append-only (ADR-0002)'); END;"
                )
            )
            conn.execute(
                text(
                    f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_delete "
                    f"BEFORE DELETE ON {table} "
                    f"BEGIN SELECT RAISE(ABORT, 'Table {table} is append-only (ADR-0002)'); END;"
                )
            )


def ensure_append_only_triggers(engine: Engine) -> None:
    """Install database triggers blocking UPDATE and DELETE on append-only tables."""
    with engine.begin() as conn:
        ensure_append_only_triggers_on_conn(conn)


def init_schema_on_conn(conn: Connection) -> None:
    """Create pgvector extension (PostgreSQL), all tables, and triggers on one Connection."""
    if conn.dialect.name == "postgresql":
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=conn)
    ensure_append_only_triggers_on_conn(conn)


def init_schema(engine: Engine) -> None:
    """Create pgvector extension (PostgreSQL), all tables, and append-only triggers."""
    with engine.begin() as conn:
        init_schema_on_conn(conn)
