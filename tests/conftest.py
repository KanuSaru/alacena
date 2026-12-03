"""Shared pytest setup.

The tests use in-memory SQLite and a fake LLM: they need no PostgreSQL,
Docker or API key, and never spend LLM credits.
"""

import os

# Must be set BEFORE the app is imported
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-key-that-is-long-enough-0123456789"
os.environ["APP_ENV"] = "test"
os.environ["OPENROUTER_API_KEY"] = ""

import json  # noqa: E402

import pytest  # noqa: E402

SAMPLE_LLM_RESPONSE = json.dumps(
    {
        "title": "Homemade chicken and rice",
        "ingredients": [
            {"name": "rice", "quantity": "200 g"},
            {"name": "chicken", "quantity": "300 g"},
            {"name": "onion", "quantity": "1 unit"},
        ],
        "steps": [
            "Fry the chopped onion in a pot with oil.",
            "Add the chicken in pieces and brown it.",
            "Add the rice and 400 ml of salted water; cook covered for 20 minutes.",
        ],
        "time_minutes": 40,
        "difficulty": "easy",
    },
    ensure_ascii=False,
)


class FakeLLMService:
    """Stands in for the real LLM in the API tests."""

    model = "fake/model"

    def __init__(self, response: str = SAMPLE_LLM_RESPONSE, error: Exception | None = None):
        self.response = response
        self.error = error
        self.calls = []

    def generate_recipe(self, ingredients, servings=2, meal_type=None):
        from app.services.llm_service import parse_recipe_response

        self.calls.append(
            {"ingredients": [i.name for i in ingredients], "servings": servings, "meal_type": meal_type}
        )
        if self.error:
            raise self.error
        return parse_recipe_response(self.response)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.database import Base, engine
    from app.main import app

    from app.rate_limit import reset_all

    reset_all()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def fake_llm(client):
    from app.main import app
    from app.services.llm_service import get_llm_service

    fake = FakeLLMService()
    app.dependency_overrides[get_llm_service] = lambda: fake
    return fake


def auth_headers(client, username="erick", password="safe-password-123", email=None):
    """Registers a user, signs in and returns the Authorization header."""
    email = email or f"{username}@example.com"
    client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    res = client.post("/api/auth/login", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
