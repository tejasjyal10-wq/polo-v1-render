"""Typed contracts shared by the planner, API, memory and worker."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CharacterCard(StrictModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=80)
    appearance: str = Field(min_length=3, max_length=1200)
    outfit: str = Field(min_length=2, max_length=600)
    voice: str = Field(default="", max_length=300)
    personality: str = Field(default="", max_length=500)


class WorldBible(StrictModel):
    """Shared visual canon for the world in which the story takes place."""
    setting: str = Field(default="", max_length=800)
    visual_palette: str = Field(default="", max_length=500)
    lighting: str = Field(default="", max_length=500)
    atmosphere: str = Field(default="", max_length=500)
    recurring_elements: list[str] = Field(default_factory=list, max_length=40)


class Scene(StrictModel):
    scene_number: int = Field(ge=1)
    duration_seconds: int = Field(ge=1, le=120)
    location: str = Field(min_length=2, max_length=300)
    action: str = Field(min_length=8, max_length=1200)
    camera_movement: str = Field(min_length=3, max_length=300)
    visual_prompt: str = Field(min_length=12, max_length=2400)
    character_ids: list[str] = Field(default_factory=list, max_length=30)
    transition: str = Field(default="", max_length=300)
    continuity_notes: str = Field(default="", max_length=700)
    environment_details: str = Field(default="", max_length=800)
    key_props: list[str] = Field(default_factory=list, max_length=30)
    lighting: str = Field(default="", max_length=300)


class StoryPlan(StrictModel):
    title: str = Field(min_length=1, max_length=120)
    logline: str = Field(min_length=8, max_length=500)
    visual_style: str = Field(min_length=2, max_length=120)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    characters: list[CharacterCard] = Field(default_factory=list, max_length=30)
    world_bible: WorldBible = Field(default_factory=WorldBible)
    continuity_rules: list[str] = Field(default_factory=list, max_length=30)
    scenes: list[Scene] = Field(min_length=1, max_length=40)


class PlanRequest(StrictModel):
    project_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    prompt: str = Field(min_length=12, max_length=12000)
    scene_count: int = Field(default=5, ge=1, le=40)
    seconds_per_scene: int = Field(default=8, ge=1, le=120)
    visual_style: str = Field(default="Roblox-inspired 3D animation", min_length=2, max_length=120)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    negative_prompt: str = Field(default="", max_length=2000)
    seed: int = Field(default=0, ge=0, le=4294967295)

    @field_validator("prompt")
    @classmethod
    def prompt_must_contain_words(cls, value: str) -> str:
        if len(value.split()) < 3:
            raise ValueError("Please provide a story prompt with at least three words.")
        return value


class VideoSceneRequest(StrictModel):
    project_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    prompt: str = Field(min_length=12, max_length=5000)
    negative_prompt: str = Field(default="", max_length=2000)
    seed: int = Field(default=0, ge=0, le=4294967295)
    scene_number: int = Field(default=1, ge=1, le=40)
    scene_count: int = Field(default=1, ge=1, le=40)
    duration_seconds: int = Field(default=8, ge=1, le=120)
    visual_style: str = Field(default="Roblox-inspired 3D animation", min_length=2, max_length=120)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"


class CharacterCreate(StrictModel):
    character: CharacterCard
    allow_identity_update: bool = False


class KiraChatRequest(StrictModel):
    message: str = Field(min_length=1, max_length=4000)
    max_tokens: int = Field(default=400, ge=32, le=800)


class MemoryNoteCreate(StrictModel):
    note: str = Field(min_length=3, max_length=2000)


class JobCreated(StrictModel):
    job_id: str
    status: str
    message: str
