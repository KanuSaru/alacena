"""Tests for parsing and validating the LLM's reply."""

import json

import pytest

from app.services.llm_service import LLMServiceError, parse_recipe_response
from tests.conftest import SAMPLE_LLM_RESPONSE


def test_parses_valid_json():
    recipe = parse_recipe_response(SAMPLE_LLM_RESPONSE)
    assert recipe.title == "Homemade chicken and rice"
    assert recipe.ingredients[0].name == "rice"
    assert recipe.ingredients[0].quantity == "200 g"
    assert len(recipe.steps) == 3
    assert recipe.time_minutes == 40
    assert recipe.difficulty == "easy"


def test_parses_json_inside_a_code_fence_with_extra_text():
    raw = f"Sure! Here's your recipe:\n```json\n{SAMPLE_LLM_RESPONSE}\n```\nEnjoy!"
    assert parse_recipe_response(raw).title == "Homemade chicken and rice"


def test_normalizes_variants_that_models_return():
    data = json.loads(SAMPLE_LLM_RESPONSE)
    data["time_minutes"] = "35 minutes"
    data["difficulty"] = "Easy"
    data["steps"] = ["1. Rinse the rice.", "Step 2: Cook the chicken.", "  "]
    data["ingredients"][0]["quantity"] = 200
    recipe = parse_recipe_response(json.dumps(data))
    assert recipe.time_minutes == 35
    assert recipe.difficulty == "easy"
    assert recipe.steps == ["Rinse the rice.", "Cook the chicken."]
    assert recipe.ingredients[0].quantity == "200"


@pytest.mark.parametrize("missing", ["title", "ingredients", "steps", "time_minutes", "difficulty"])
def test_rejects_json_missing_a_required_field(missing):
    data = json.loads(SAMPLE_LLM_RESPONSE)
    del data[missing]
    with pytest.raises(LLMServiceError):
        parse_recipe_response(json.dumps(data))


@pytest.mark.parametrize(
    "raw",
    [None, "", "Sorry, I can't help with that.", '{"title": "Rice", "steps": [', "[1, 2, 3]"],
)
def test_rejects_replies_that_are_not_a_json_object(raw):
    with pytest.raises(LLMServiceError):
        parse_recipe_response(raw)


def test_rejects_unknown_difficulty():
    data = json.loads(SAMPLE_LLM_RESPONSE)
    data["difficulty"] = "impossible"
    with pytest.raises(LLMServiceError):
        parse_recipe_response(json.dumps(data))
