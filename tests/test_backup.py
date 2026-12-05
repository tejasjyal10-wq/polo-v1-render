import json

import pytest

from polo.memory import MemoryStore
from polo.schemas import CharacterCard


def seed_project(memory: MemoryStore, project_id="backup-project"):
    memory.ensure_project(project_id)
    memory.save_character(
        project_id,
        CharacterCard(
            id="hero",
            name="Aarav",
            appearance="Young adventurer with dark hair",
            outfit="Blue jacket and boots",
            voice="Warm young voice",
            personality="Brave and curious",
        ),
    )
    memory.add_note(project_id, "The hero trusts the village guide.")
    memory.save_plan(project_id, {"title": "Test Plan", "scenes": [{"scene_number": 1}]})
    memory.create_job(project_id, "plan", {"prompt": "active job should not restore"})


def test_export_excludes_jobs_and_contains_project_state(tmp_path):
    source = MemoryStore(str(tmp_path / "source.sqlite3"))
    seed_project(source)
    backup = source.export_project("backup-project")
    assert backup["backup_format"] == "polo-project-backup"
    assert backup["backup_version"] == 1
    assert len(backup["characters"]) == 1
    assert len(backup["memory_notes"]) == 1
    assert len(backup["saved_plans"]) == 1
    assert "jobs" not in backup


def test_import_round_trip_is_atomic_and_restores_state(tmp_path):
    source = MemoryStore(str(tmp_path / "source.sqlite3"))
    seed_project(source)
    backup = source.export_project("backup-project")
    target = MemoryStore(str(tmp_path / "target.sqlite3"))
    assert target.import_project(backup) == "backup-project"
    assert [c.model_dump() for c in target.list_characters("backup-project")] == [c.model_dump() for c in source.list_characters("backup-project")]
    assert target.list_notes("backup-project") == source.list_notes("backup-project")
    with pytest.raises(ValueError, match="already been imported"):
        target.import_project(backup)


def test_import_refuses_existing_project_without_overwriting(tmp_path):
    source = MemoryStore(str(tmp_path / "source.sqlite3"))
    seed_project(source)
    backup = source.export_project("backup-project")
    target = MemoryStore(str(tmp_path / "target.sqlite3"))
    target.ensure_project("backup-project")
    target.add_note("backup-project", "keep this")
    with pytest.raises(ValueError, match="already exists"):
        target.import_project(backup)
    assert target.list_notes("backup-project") == ["keep this"]


def test_invalid_backup_does_not_mutate_database(tmp_path):
    source = MemoryStore(str(tmp_path / "source.sqlite3"))
    seed_project(source)
    backup = source.export_project("backup-project")
    backup["characters"][0]["data"]["appearance"] = "x"
    target = MemoryStore(str(tmp_path / "target.sqlite3"))
    with pytest.raises(ValueError, match="Invalid character"):
        target.import_project(backup)
    with target._connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0


def test_backup_is_json_serializable(tmp_path):
    memory = MemoryStore(str(tmp_path / "db.sqlite3"))
    seed_project(memory)
    json.dumps(memory.export_project("backup-project"), ensure_ascii=False)


def test_api_backup_export_import_round_trip(tmp_path):
    from fastapi.testclient import TestClient
    from polo.api import create_app
    from polo.planner import PoloPlanner

    db = str(tmp_path / "api.sqlite3")
    memory = MemoryStore(db)
    seed_project(memory, "api-project")
    client = TestClient(create_app(db, PoloPlanner(memory, None)))

    response = client.get("/api/v1/projects/api-project/backup/export")
    assert response.status_code == 200
    assert response.headers["content-disposition"].endswith('"polo-api-project-backup-v1.json"')
    backup = response.json()

    target_db = str(tmp_path / "target.sqlite3")
    target_memory = MemoryStore(target_db)
    target_client = TestClient(create_app(target_db, PoloPlanner(target_memory, None)))
    imported = target_client.post("/api/v1/projects/backup/import", json=backup)
    assert imported.status_code == 200
    assert imported.json()["jobs_restored"] == 0
