"""SQLAlchemy engine/session. SQLite by default; any SQLAlchemy URL (e.g.
postgresql+psycopg://...) works because models only use portable types."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal: sessionmaker | None = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        url = get_settings().resolved_database_url
        kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
        _engine = create_engine(url, future=True, **kwargs)
        if url.startswith("sqlite"):

            @event.listens_for(_engine, "connect")
            def _pragmas(dbapi_conn, _):  # pragma: no cover - trivial
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA foreign_keys=ON")
                cur.close()

        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def reset_engine() -> None:
    """Used by tests to point the app at a fresh database."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine, _SessionLocal = None, None


def init_db() -> None:
    from app.models import orm  # noqa: F401  (register tables)

    Base.metadata.create_all(get_engine())
    _add_missing_columns()


def _add_missing_columns() -> None:
    """Upgrade a database created by an earlier version. Columns added since
    then are nullable, so existing rows stay valid; nothing is dropped."""
    import uuid

    from app.models.orm import UserAccount

    engine = get_engine()
    for table in Base.metadata.sorted_tables:
        have = {c["name"] for c in inspect(engine).get_columns(table.name)}
        for col in [c for c in table.columns if c.name not in have]:
            with engine.begin() as con:
                name = engine.dialect.identifier_preparer.quote(col.name)
                con.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {name} {col.type.compile(engine.dialect)}"))
                if col.unique:
                    con.execute(text(f"CREATE UNIQUE INDEX uq_{table.name}_{col.name} ON {table.name} ({name})"))
    with session_scope() as s:
        for a in s.query(UserAccount).filter(UserAccount.uid.is_(None)):
            a.uid = uuid.uuid4().hex


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    with session_scope() as s:
        yield s
