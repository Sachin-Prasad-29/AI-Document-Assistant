from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


def _sqlalchemy_url(url: str) -> str:
    # Neon gives "postgresql://..."; SQLAlchemy needs the psycopg (v3) driver spelled out.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


if settings.database_url:
    DATABASE_URL = _sqlalchemy_url(settings.database_url)
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,   # Neon suspends idle compute; this revives dead connections
        pool_recycle=300,     # drop connections older than 5 min
        pool_size=5,
        max_overflow=5,
        # needed if you use Neon's "-pooler" (PgBouncer) host: no server-side prepared statements
        connect_args={"prepare_threshold": None},
    )
else:
    # Local fallback (tests / offline dev)
    DATABASE_URL = f"sqlite:///{settings.data_dir}/app.db"
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)
    _migrate_documents_uploaded_by_role()


def _migrate_documents_uploaded_by_role():
    # create_all never alters existing tables, so add the column by hand on old databases.
    columns = {col["name"] for col in inspect(engine).get_columns("documents")}
    if "uploaded_by_role" in columns:
        return
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE documents "
                "ADD COLUMN uploaded_by_role TEXT NOT NULL DEFAULT 'user'"
            )
        )