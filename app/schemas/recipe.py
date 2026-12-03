"""Recipe schemas.

`RecipeLLMOutput` is the contract for the JSON the LLM must return. A reply
that doesn't match it is rejected and never saved.

Recipes saved before the app switched to English store Spanish keys
("nombre", "cantidad") and Spanish difficulty values ("fácil"). The aliases
below read both, so old recipes keep showing correctly with no migration.
"""

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import AliasChoices, BaseModel, Field, field_validator

Difficulty = Literal["easy", "medium", "hard"]

_DIFFICULTY_ALIASES = {
    "easy": "easy",
    "simple": "easy",
    "beginner": "easy",
    "low": "easy",
    "medium": "medium",
    "moderate": "medium",
    "intermediate": "medium",
    "hard": "hard",
    "difficult": "hard",
    "advanced": "hard",
    "high": "hard",
    # Spanish: values saved before the switch to English
    "facil": "easy",
    "fácil": "easy",
    "media": "medium",
    "medio": "medium",
    "dificil": "hard",
    "difícil": "hard",
}


def normalize_difficulty(value):
    if isinstance(value, str):
        key = value.strip().lower()
        if key in _DIFFICULTY_ALIASES:
            return _DIFFICULTY_ALIASES[key]
    return value


class RecipeIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=80, validation_alias=AliasChoices("name", "nombre"))
    quantity: str = Field(min_length=1, max_length=40, validation_alias=AliasChoices("quantity", "cantidad"))

    @field_validator("quantity", mode="before")
    @classmethod
    def quantity_to_text(cls, value):
        # Models sometimes return a number (200) instead of text ("200 g")
        if isinstance(value, (int, float)):
            return str(value)
        return value.strip() if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class RecipeLLMOutput(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    ingredients: list[RecipeIngredient] = Field(min_length=1, max_length=30)
    steps: list[str] = Field(min_length=1, max_length=30)
    time_minutes: int = Field(gt=0, le=1440)
    difficulty: Difficulty

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        return value.strip()

    @field_validator("steps", mode="before")
    @classmethod
    def clean_steps(cls, value):
        if not isinstance(value, list):
            return value
        cleaned = []
        for step in value:
            if not isinstance(step, str):
                raise ValueError("Each step must be text")
            # Drop numbering such as "1. " or "Step 2: " that some models add
            step = re.sub(r"^\s*(step\s*)?\d+\s*[.):-]\s*", "", step, flags=re.I).strip()
            if len(step) > 500:
                raise ValueError("Step is too long")
            if step:
                cleaned.append(step)
        return cleaned

    @field_validator("time_minutes", mode="before")
    @classmethod
    def parse_minutes(cls, value):
        # Accepts 30, "30" or "30 minutes"
        if isinstance(value, str):
            match = re.search(r"\d+", value)
            if not match:
                raise ValueError("Invalid time estimate")
            return int(match.group())
        return value

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize(cls, value):
        return normalize_difficulty(value)


MealType = Literal["breakfast", "lunch", "dinner", "snack", "dessert"]

_MEAL_ALIASES = {"desayuno": "breakfast", "almuerzo": "lunch", "cena": "dinner", "merienda": "snack", "postre": "dessert"}


class RecipeGenerateRequest(BaseModel):
    """Structured options for generating a recipe (not free text: this is not a chatbot)."""

    servings: int = Field(default=2, ge=1, le=12)
    meal_type: Optional[MealType] = None

    @field_validator("meal_type", mode="before")
    @classmethod
    def accept_spanish(cls, value):
        if isinstance(value, str):
            return _MEAL_ALIASES.get(value.strip().lower(), value.strip().lower())
        return value


class RecipeOut(BaseModel):
    id: int
    title: str
    servings: int
    ingredients: list[RecipeIngredient]
    steps: list[str]
    time_minutes: int
    difficulty: str
    rating: Optional[int] = None
    created_at: datetime | None = None

    @field_validator("difficulty", mode="before")
    @classmethod
    def normalize(cls, value):
        return normalize_difficulty(value)


class RatingCreate(BaseModel):
    stars: int = Field(ge=1, le=5)


class RatingOut(BaseModel):
    recipe_id: int
    stars: int
