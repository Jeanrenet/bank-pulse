"""SQLite database engine and session management."""

from collections.abc import Generator
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


def _make_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    eng = create_engine(database_url, connect_args=connect_args, future=True)

    if database_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return eng


engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(target_engine=None) -> None:
    """Create all tables if they do not exist and apply lightweight SQLite column migrations."""
    import app.models  # noqa: F401 - ensure models are registered on Base.metadata

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)

    if str(eng.url).startswith("sqlite"):
        with eng.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(wealth_assets)")).fetchall()
            }
            if cols and "cash_balance" not in cols:
                conn.execute(
                    text("ALTER TABLE wealth_assets ADD COLUMN cash_balance FLOAT NOT NULL DEFAULT 0.0")
                )
            if cols and "source" not in cols:
                conn.execute(
                    text("ALTER TABLE wealth_assets ADD COLUMN source VARCHAR(32) NOT NULL DEFAULT 'manual'")
                )
            if cols and "external_uid" not in cols:
                conn.execute(
                    text("ALTER TABLE wealth_assets ADD COLUMN external_uid VARCHAR(255)")
                )
