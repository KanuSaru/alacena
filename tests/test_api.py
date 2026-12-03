"""Tests for the API endpoints (in-memory SQLite + fake LLM)."""

from app.services.llm_service import LLMServiceError
from tests.conftest import auth_headers


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_and_login_return_a_jwt(client):
    res = client.post(
        "/api/auth/register",
        json={"username": "erick", "email": "Erick@Example.com", "password": "safe-password-123"},
    )
    assert res.status_code == 201
    assert res.json()["email"] == "erick@example.com"
    assert "password" not in res.json() and "hashed_password" not in res.json()

    res = client.post("/api/auth/login", data={"username": "erick", "password": "safe-password-123"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    assert res.json()["token_type"] == "bearer"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["username"] == "erick"


def test_duplicate_registration_and_wrong_login(client):
    auth_headers(client)
    dup = client.post(
        "/api/auth/register",
        json={"username": "erick", "email": "other@example.com", "password": "safe-password-123"},
    )
    assert dup.status_code == 409
    bad = client.post("/api/auth/login", data={"username": "erick", "password": "wrong-password"})
    assert bad.status_code == 401


def test_protected_endpoints_need_a_token(client):
    assert client.get("/api/ingredients").status_code == 401
    assert client.post("/api/recipes/generate").status_code == 401
    bad = client.get("/api/recipes", headers={"Authorization": "Bearer fake-token"})
    assert bad.status_code == 401


def test_ingredient_crud(client):
    headers = auth_headers(client)

    res = client.post("/api/ingredients", json={"name": "Rice", "quantity": 500, "unit": "g"}, headers=headers)
    assert res.status_code == 201
    ingredient = res.json()
    assert ingredient["name"] == "rice"

    dup = client.post("/api/ingredients", json={"name": "rice", "quantity": 1, "unit": "kg"}, headers=headers)
    assert dup.status_code == 409

    invalid = client.post("/api/ingredients", json={"name": "123", "quantity": -1}, headers=headers)
    assert invalid.status_code == 422

    res = client.put(f"/api/ingredients/{ingredient['id']}", json={"quantity": 250}, headers=headers)
    assert res.status_code == 200
    assert res.json()["quantity"] == 250 and res.json()["unit"] == "g"

    assert len(client.get("/api/ingredients", headers=headers).json()) == 1
    assert client.delete(f"/api/ingredients/{ingredient['id']}", headers=headers).status_code == 204
    assert client.get("/api/ingredients", headers=headers).json() == []


def test_generating_with_an_empty_pantry_returns_400(client, fake_llm):
    headers = auth_headers(client)
    res = client.post("/api/recipes/generate", json={}, headers=headers)
    assert res.status_code == 400
    assert fake_llm.calls == []


def test_a_generated_recipe_is_saved_in_the_history(client, fake_llm):
    headers = auth_headers(client)
    for name in ("rice", "chicken", "onion"):
        client.post("/api/ingredients", json={"name": name, "quantity": 1, "unit": "unit"}, headers=headers)

    res = client.post("/api/recipes/generate", json={"servings": 4, "meal_type": "lunch"}, headers=headers)
    assert res.status_code == 201
    recipe = res.json()
    assert recipe["title"] == "Homemade chicken and rice"
    assert recipe["servings"] == 4
    assert recipe["difficulty"] == "easy"
    assert recipe["time_minutes"] == 40
    assert recipe["ingredients"][0] == {"name": "rice", "quantity": "200 g"}
    assert recipe["rating"] is None

    # The service got the user's pantry and the options
    assert sorted(fake_llm.calls[0]["ingredients"]) == ["chicken", "onion", "rice"]
    assert fake_llm.calls[0]["servings"] == 4 and fake_llm.calls[0]["meal_type"] == "lunch"

    history = client.get("/api/recipes", headers=headers).json()
    assert [r["id"] for r in history] == [recipe["id"]]


def test_an_llm_error_returns_502_and_saves_nothing(client, fake_llm):
    headers = auth_headers(client)
    client.post("/api/ingredients", json={"name": "rice", "quantity": 1, "unit": "kg"}, headers=headers)
    fake_llm.error = LLMServiceError("The model's reply is not valid JSON")

    res = client.post("/api/recipes/generate", json={}, headers=headers)
    assert res.status_code == 502
    assert client.get("/api/recipes", headers=headers).json() == []


def test_rate_and_delete_a_recipe(client, fake_llm):
    headers = auth_headers(client)
    client.post("/api/ingredients", json={"name": "rice", "quantity": 1, "unit": "kg"}, headers=headers)
    recipe_id = client.post("/api/recipes/generate", json={}, headers=headers).json()["id"]

    assert client.put(f"/api/recipes/{recipe_id}/rating", json={"stars": 6}, headers=headers).status_code == 422
    assert client.put(f"/api/recipes/{recipe_id}/rating", json={"stars": 0}, headers=headers).status_code == 422

    res = client.put(f"/api/recipes/{recipe_id}/rating", json={"stars": 4}, headers=headers)
    assert res.status_code == 200 and res.json() == {"recipe_id": recipe_id, "stars": 4}
    client.put(f"/api/recipes/{recipe_id}/rating", json={"stars": 5}, headers=headers)
    assert client.get(f"/api/recipes/{recipe_id}", headers=headers).json()["rating"] == 5

    assert client.delete(f"/api/recipes/{recipe_id}", headers=headers).status_code == 204
    assert client.get(f"/api/recipes/{recipe_id}", headers=headers).status_code == 404


def test_users_cannot_reach_each_others_recipes_or_ingredients(client, fake_llm):
    owner = auth_headers(client, username="owner")
    intruder = auth_headers(client, username="intruder")
    ingredient_id = client.post(
        "/api/ingredients", json={"name": "rice", "quantity": 1, "unit": "kg"}, headers=owner
    ).json()["id"]
    recipe_id = client.post("/api/recipes/generate", json={}, headers=owner).json()["id"]

    assert client.get(f"/api/recipes/{recipe_id}", headers=intruder).status_code == 404
    assert client.delete(f"/api/recipes/{recipe_id}", headers=intruder).status_code == 404
    assert client.put(f"/api/recipes/{recipe_id}/rating", json={"stars": 1}, headers=intruder).status_code == 404
    assert client.delete(f"/api/ingredients/{ingredient_id}", headers=intruder).status_code == 404
    assert client.get("/api/recipes", headers=intruder).json() == []


def test_home_page_and_favicon(client):
    page = client.get("/")
    assert page.status_code == 200 and "Alacena" in page.text
    icon = client.get("/favicon.ico")
    assert icon.status_code == 200 and len(icon.content) > 0


def test_old_spanish_recipes_and_meal_types_still_work(client, fake_llm):
    """Recipes saved before the switch to English keep their Spanish keys and values."""
    from app.database import SessionLocal
    from app.models import Recipe

    headers = auth_headers(client)
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    with SessionLocal() as db:
        old = Recipe(
            user_id=user_id,
            title="Arroz con huevo",
            servings=2,
            ingredients=[{"nombre": "arroz", "cantidad": "200 g"}],
            steps=["Cocina el arroz."],
            time_minutes=20,
            difficulty="fácil",
        )
        db.add(old)
        db.commit()
        old_id = old.id

    recipe = client.get(f"/api/recipes/{old_id}", headers=headers).json()
    assert recipe["ingredients"] == [{"name": "arroz", "quantity": "200 g"}]
    assert recipe["difficulty"] == "easy"

    client.post("/api/ingredients", json={"name": "rice", "quantity": 1, "unit": "kg"}, headers=headers)
    res = client.post("/api/recipes/generate", json={"meal_type": "cena"}, headers=headers)
    assert res.status_code == 201 and fake_llm.calls[0]["meal_type"] == "dinner"
