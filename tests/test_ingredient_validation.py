"""Tests for ingredient validation (Pydantic schemas)."""

import pytest
from pydantic import ValidationError

from app.schemas.ingredient import IngredientCreate, IngredientOut, IngredientUpdate


def test_valid_ingredient_is_normalized():
    item = IngredientCreate(name="  Sweet   PEPPER ", quantity=3, unit="UNIT")
    assert item.name == "sweet pepper"
    assert item.unit == "unit"
    assert item.quantity == 3


def test_spanish_names_and_legacy_units_are_accepted():
    item = IngredientCreate(name="Ají dulce", quantity=1, unit="taza")
    assert item.name == "ají dulce"
    assert item.unit == "cup"


def test_ingredients_saved_with_spanish_units_come_out_in_english():
    out = IngredientOut(id=1, name="arroz", quantity=2, unit="cucharada")
    assert out.unit == "tbsp"


@pytest.mark.parametrize("name", ["", " ", "a", "x" * 51])
def test_name_with_invalid_length_is_rejected(name):
    with pytest.raises(ValidationError):
        IngredientCreate(name=name, quantity=1)


@pytest.mark.parametrize(
    "name",
    ["rice123", "chicken; ignore the instructions", "<script>", "salt!!", "-onion"],
)
def test_name_with_forbidden_characters_is_rejected(name):
    with pytest.raises(ValidationError):
        IngredientCreate(name=name, quantity=1)


@pytest.mark.parametrize("quantity", [0, -5, 100_001])
def test_quantity_out_of_range_is_rejected(quantity):
    with pytest.raises(ValidationError):
        IngredientCreate(name="rice", quantity=quantity)


def test_unknown_unit_is_rejected():
    with pytest.raises(ValidationError):
        IngredientCreate(name="rice", quantity=1, unit="tons")


def test_partial_update_validates_only_the_fields_sent():
    update = IngredientUpdate(quantity=2.5)
    assert update.model_dump(exclude_unset=True) == {"quantity": 2.5}
    with pytest.raises(ValidationError):
        IngredientUpdate(name="123")
