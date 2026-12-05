import pytest
from polo.memory import ContinuityConflict
from polo.schemas import CharacterCard
from .helpers import sample_character


def test_character_memory_is_persistent_and_locked(memory):
    card = CharacterCard.model_validate(sample_character())
    memory.save_character("project-a", card)
    assert memory.list_characters("project-a")[0].name == "Aarav"
    changed = {**sample_character(), "outfit": "Red armour and black boots."}
    with pytest.raises(ContinuityConflict):
        memory.save_character("project-a", changed)
    memory.save_character("project-a", changed, allow_identity_update=True)
    assert memory.list_characters("project-a")[0].outfit == "Red armour and black boots."


def test_project_notes_are_saved(memory):
    note_id = memory.add_note("project-b", "Keep the lighthouse in the same coastal world.")
    assert note_id
    assert memory.get_context("project-b")["notes"] == ["Keep the lighthouse in the same coastal world."]


def test_in_memory_database_uses_shared_connection_state():
    memory = __import__("polo.memory", fromlist=["MemoryStore"]).MemoryStore(":memory:")
    memory.add_note("temporary-project", "This note remains visible across store operations.")
    assert memory.list_notes("temporary-project") == ["This note remains visible across store operations."]
