from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Recipe(Base):
    # The table name stays in Spanish so the production database needs no migration
    __tablename__ = "recetas"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(150))
    servings: Mapped[int] = mapped_column(Integer, default=2)
    # List of {"name": str, "quantity": str} as the LLM returned it, after validation.
    # Recipes saved before the switch to English use "nombre" and "cantidad" (see schemas/recipe.py).
    ingredients: Mapped[list] = mapped_column(JSON)
    # Ordered list of steps (str)
    steps: Mapped[list] = mapped_column(JSON)
    time_minutes: Mapped[int] = mapped_column(Integer)
    difficulty: Mapped[str] = mapped_column(String(10))
    llm_model: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="recipes")  # noqa: F821
    rating: Mapped[Optional["Rating"]] = relationship(  # noqa: F821
        back_populates="recipe", cascade="all, delete-orphan", uselist=False
    )
