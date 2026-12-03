"""Tests for the prompt sent to the LLM."""

from types import SimpleNamespace

import pytest

from app.services.llm_service import SYSTEM_PROMPT, build_prompt


def _ing(name, quantity, unit):
    return SimpleNamespace(name=name, quantity=quantity, unit=unit)


def test_prompt_has_a_system_and_a_user_message():
    messages = build_prompt([_ing("rice", 500, "g")])
    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[0]["content"] == SYSTEM_PROMPT


def test_prompt_lists_the_whole_pantry_with_amounts():
    pantry = [_ing("rice", 500, "g"), _ing("egg", 6, "unit"), _ing("milk", 1.5, "l")]
    user_prompt = build_prompt(pantry)[1]["content"]
    assert "- rice: 500 g" in user_prompt
    assert "- egg: 6 unit" in user_prompt
    assert "- milk: 1.5 l" in user_prompt


def test_prompt_includes_servings_and_meal():
    user_prompt = build_prompt([_ing("rice", 1, "kg")], servings=4, meal_type="dinner")[1]["content"]
    assert "Servings: 4" in user_prompt
    assert "Meal: dinner" in user_prompt


def test_prompt_asks_for_json_with_every_field():
    for field in ("title", "ingredients", "quantity", "steps", "time_minutes", "difficulty"):
        assert f'"{field}"' in SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT


def test_prompt_without_ingredients_raises():
    with pytest.raises(ValueError):
        build_prompt([])
