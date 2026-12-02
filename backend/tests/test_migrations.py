"""Valida as migrations contra um MySQL real.

Rode com `make test-mysql` (ou defina TEST_MYSQL_URL apontando para um banco VAZIO e
descartável: o teste executa upgrade e downgrade completos nele).
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.config import get_settings
from app.database import Base

MYSQL_URL = os.environ.get("TEST_MYSQL_URL")
pytestmark = [
    pytest.mark.mysql,
    pytest.mark.skipif(not MYSQL_URL, reason="TEST_MYSQL_URL não definida"),
]

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def alembic_config(monkeypatch: pytest.MonkeyPatch) -> Iterator[Config]:
    assert MYSQL_URL
    monkeypatch.setenv("DATABASE_URL", MYSQL_URL)
    get_settings.cache_clear()
    yield Config(str(BACKEND_DIR / "alembic.ini"))
    get_settings.cache_clear()


def test_upgrade_matches_models_and_downgrades_cleanly(alembic_config: Config) -> None:
    assert MYSQL_URL
    engine = create_engine(MYSQL_URL)
    try:
        command.upgrade(alembic_config, "head")
        with engine.connect() as connection:
            diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
            assert diff == [], f"models e migrations divergem: {diff}"
            assert connection.execute(text("SELECT id FROM app_settings")).scalar_one() == 1

        command.downgrade(alembic_config, "base")
        assert inspect(engine).get_table_names() == ["alembic_version"]
    finally:
        engine.dispose()
