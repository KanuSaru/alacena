"""Schemas and validation rules for pantry ingredients."""

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Unit = Literal["unit", "g", "kg", "ml", "l", "lb", "cup", "tbsp", "tsp", "pinch"]

# Ingredients saved before the switch to English use Spanish unit names
LEGACY_UNITS = {
    "unidad": "unit",
    "taza": "cup",
    "cucharada": "tbsp",
    "cucharadita": "tsp",
    "pizca": "pinch",
}

# Letters only (accents and ñ allowed), separated by one space or hyphen: "sweet pepper", "ají dulce"
NAME_RE = re.compile(r"^[a-záéíóúüñ]+(?:[ -][a-záéíóúüñ]+)*$")
NAME_MIN, NAME_MAX = 2, 40
MAX_WORDS = 4
MAX_INGREDIENTS_PER_USER = 40
# Words that never belong in an ingredient name but often in a prompt injection attempt.
# Spanish words stay because people type ingredient names in either language.
BLOCKED_WORDS = {
    "ignore", "forget", "instruction", "instructions", "prompt", "system", "respond", "reply",
    "write", "act", "pretend", "role", "command", "assistant", "return", "json", "model", "rules",
    "ignora", "ignorar", "olvida", "olvidar", "instruccion", "instrucción", "instrucciones",
    "sistema", "responde", "responder", "escribe", "escribir", "eres", "actua", "actúa", "actuar",
    "rol", "comando", "asistente", "devuelve", "modelo", "reglas",
}
MAX_QUANTITY = 100_000


def normalize_ingredient_name(value: str) -> str:
    """Cleans and validates the name. Also keeps instructions out of the LLM prompt."""
    if not isinstance(value, str):
        raise ValueError("The name must be text")
    name = " ".join(value.strip().lower().split())
    if not NAME_MIN <= len(name) <= NAME_MAX:
        raise ValueError(f"The name must be {NAME_MIN} to {NAME_MAX} characters long")
    if not NAME_RE.match(name):
        raise ValueError("The name can only contain letters, spaces and hyphens")
    words = name.replace("-", " ").split()
    if len(words) > MAX_WORDS:
        raise ValueError(f"The name can have at most {MAX_WORDS} words")
    if any(word in BLOCKED_WORDS for word in words):
        raise ValueError("That doesn't look like an ingredient")
    return name


def normalize_unit(value):
    if isinstance(value, str):
        unit = value.strip().lower()
        return LEGACY_UNITS.get(unit, unit)
    return value


class IngredientCreate(BaseModel):
    name: str
    quantity: float = Field(gt=0, le=MAX_QUANTITY)
    unit: Unit = "unit"

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return normalize_ingredient_name(value)

    @field_validator("unit", mode="before")
    @classmethod
    def validate_unit(cls, value):
        return normalize_unit(value)


class IngredientUpdate(BaseModel):
    name: Optional[str] = None
    quantity: Optional[float] = Field(default=None, gt=0, le=MAX_QUANTITY)
    unit: Optional[Unit] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        return None if value is None else normalize_ingredient_name(value)

    @field_validator("unit", mode="before")
    @classmethod
    def validate_unit(cls, value):
        return normalize_unit(value)


class IngredientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    quantity: float
    unit: str
    created_at: datetime | None = None

    @field_validator("unit", mode="before")
    @classmethod
    def english_unit(cls, value):
        return normalize_unit(value)
