import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "sqlite:///./study_lamp.db",
)

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database — auto-creates tables for SQLite, verifies connection for MySQL."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            conn.commit()
        # Auto-create tables for SQLite (MySQL uses Alembic)
        if DATABASE_URL.startswith("sqlite"):
            Base.metadata.create_all(bind=engine)
        print(f"Database connected: {'SQLite' if DATABASE_URL.startswith('sqlite') else 'MySQL'}")
    except Exception as e:
        print(f"Database connection failed: {e}")
        raise
