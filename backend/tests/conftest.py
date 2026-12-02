import os

# Define o ambiente ANTES de importar a aplicação: os testes nunca usam o banco do .env.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ADMIN_SECRET"] = "segredo-de-teste-com-mais-de-24-caracteres"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def db() -> Session:  # type: ignore[misc]
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        yield session
    Base.metadata.drop_all(engine)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
