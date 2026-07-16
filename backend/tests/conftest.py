import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["LLM_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture(scope="session")
def _engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    yield eng
    eng.dispose()


@pytest.fixture(scope="session", autouse=True)
def _patch_app_engine(_engine):
    """Replace app.database.engine so lifespan + all API use shared test DB."""
    import app.database
    import app.models.study  # noqa: register models before create_all
    original_engine = app.database.engine
    app.database.engine = _engine
    app.database.SessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=_engine,
    )
    app.database.Base.metadata.create_all(bind=_engine)
    yield
    app.database.engine = original_engine


@pytest.fixture(autouse=True)
def _reset_singletons():
    from app.api.ai import ai_service
    from app.services.light_service import light_service
    from app.services.sensor_service import sensor_service

    light_service._current = {
        "mode": "focus_white", "brightness": 180,
        "color": "#ffffff", "effect": "stable",
    }
    light_service._current_source = "rule"
    sensor_service._rule_engine._last_rest_remind.clear()
    ai_service._agent._sessions.clear()
    yield
    light_service._current = {
        "mode": "focus_white", "brightness": 180,
        "color": "#ffffff", "effect": "stable",
    }
    light_service._current_source = "rule"
    sensor_service._rule_engine._last_rest_remind.clear()
    ai_service._agent._sessions.clear()


@pytest.fixture
def db_session(_engine):
    """Direct DB session for test assertions (shares engine with API)."""
    from app.database import Base, SessionLocal
    db = SessionLocal()
    yield db
    db.rollback()
    db.close()


@pytest.fixture
def client(_engine):
    """FastAPI TestClient — API commits go directly to the shared engine."""
    from app.database import get_db
    from main import app

    # Override to use SessionLocal directly (not wrapped in extra transaction)
    def override_get_db():
        from app.database import SessionLocal
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()

    # Clean all tables after each test
    from app.database import Base
    with _engine.connect() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        conn.commit()
