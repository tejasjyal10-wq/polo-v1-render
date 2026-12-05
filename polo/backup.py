"""Versioned project backup validation for POLO AI."""
from __future__ import annotations

import json
from typing import Any

from .schemas import CharacterCard

REQUIRED_TOP_LEVEL = {
    "backup_format", "backup_version", "backup_id", "exported_at",
    "project", "characters", "memory_notes", "saved_plans",
}


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Backup field '{field}' must be a non-empty string.")
    return value


def validate_backup(backup: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(backup, dict):
        raise ValueError("Backup must be a JSON object.")
    missing = REQUIRED_TOP_LEVEL - backup.keys()
    if missing:
        raise ValueError("Backup is missing required fields: " + ", ".join(sorted(missing)))
    if backup["backup_format"] != "polo-project-backup":
        raise ValueError("Unsupported backup format.")
    if backup["backup_version"] != 1:
        raise ValueError(f"Unsupported backup version: {backup['backup_version']!r}.")
    _require_text(backup["backup_id"], "backup_id")
    _require_text(backup["exported_at"], "exported_at")
    project = backup["project"]
    if not isinstance(project, dict):
        raise ValueError("Backup project must be an object.")
    for field in ("project_id", "created_at", "updated_at"):
        _require_text(project.get(field), f"project.{field}")
    if not isinstance(backup["characters"], list):
        raise ValueError("Backup characters must be a list.")
    if not isinstance(backup["memory_notes"], list):
        raise ValueError("Backup memory_notes must be a list.")
    if not isinstance(backup["saved_plans"], list):
        raise ValueError("Backup saved_plans must be a list.")

    seen_characters: set[str] = set()
    characters = []
    for row in backup["characters"]:
        if not isinstance(row, dict):
            raise ValueError("Each character backup entry must be an object.")
        character_id = _require_text(row.get("character_id"), "characters.character_id")
        if character_id in seen_characters:
            raise ValueError(f"Duplicate character ID in backup: {character_id}.")
        seen_characters.add(character_id)
        for field in ("created_at", "updated_at"):
            _require_text(row.get(field), f"characters.{field}")
        try:
            card = CharacterCard.model_validate(row.get("data"))
        except Exception as exc:
            raise ValueError(f"Invalid character '{character_id}': {exc}") from exc
        if card.id != character_id:
            raise ValueError(f"Character ID mismatch for '{character_id}'.")
        characters.append({**row, "data": card.model_dump()})

    seen_notes: set[str] = set()
    notes = []
    for row in backup["memory_notes"]:
        if not isinstance(row, dict):
            raise ValueError("Each memory note backup entry must be an object.")
        note_id = _require_text(row.get("note_id"), "memory_notes.note_id")
        if note_id in seen_notes:
            raise ValueError(f"Duplicate memory note ID in backup: {note_id}.")
        seen_notes.add(note_id)
        note = _require_text(row.get("note"), "memory_notes.note")
        created_at = _require_text(row.get("created_at"), "memory_notes.created_at")
        notes.append({"note_id": note_id, "note": note, "created_at": created_at})

    seen_plans: set[str] = set()
    plans = []
    for row in backup["saved_plans"]:
        if not isinstance(row, dict):
            raise ValueError("Each saved plan backup entry must be an object.")
        plan_id = _require_text(row.get("plan_id"), "saved_plans.plan_id")
        if plan_id in seen_plans:
            raise ValueError(f"Duplicate saved plan ID in backup: {plan_id}.")
        seen_plans.add(plan_id)
        created_at = _require_text(row.get("created_at"), "saved_plans.created_at")
        if not isinstance(row.get("plan"), dict):
            raise ValueError(f"Saved plan '{plan_id}' must contain an object in 'plan'.")
        # Ensure it is JSON-compatible before insertion.
        json.dumps(row["plan"], ensure_ascii=False)
        plans.append({"plan_id": plan_id, "plan": row["plan"], "created_at": created_at})

    return {
        "backup_format": backup["backup_format"],
        "backup_version": backup["backup_version"],
        "backup_id": backup["backup_id"],
        "exported_at": backup["exported_at"],
        "project": project,
        "characters": characters,
        "memory_notes": notes,
        "saved_plans": plans,
    }
