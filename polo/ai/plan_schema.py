"""JSON schema used to constrain Ollama's structured output."""
from ..schemas import StoryPlan

# Pydantic emits a standard JSON Schema document accepted by Ollama's
# /api/chat `format` field. Keep it generated from the same runtime contract.
STORY_PLAN_JSON_SCHEMA = StoryPlan.model_json_schema()
