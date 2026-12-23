"""Pydantic request/response schemas for SQLite persistence endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ComparisonCreateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    simulation_ids: list[str] = Field(
        ...,
        min_length=2,
        max_length=10,
        description="List of 2..10 existing persisted simulation run IDs to compare.",
    )


class ConversationMessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ConversationCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    messages: list[ConversationMessageIn] = Field(default_factory=list, max_length=100)
