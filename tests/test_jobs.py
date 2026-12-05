from polo.memory import MemoryStore


def test_job_lifecycle_and_worker_restart_recovery(tmp_path):
    memory = MemoryStore(str(tmp_path / "jobs.sqlite3"))
    job_id = memory.create_job("p1", "plan", {"prompt": "A story prompt"})
    job = memory.claim_next_job()
    assert job["job_id"] == job_id
    assert memory.get_job(job_id)["status"] == "running"
    recovered = memory.recover_interrupted_jobs(max_attempts=3)
    assert recovered == 1
    assert memory.get_job(job_id)["status"] == "queued"
    job = memory.claim_next_job()
    memory.complete_job(job_id, {"plan": {"title": "Done"}})
    saved = memory.get_job(job_id)
    assert saved["status"] == "completed"
    assert saved["result"]["plan"]["title"] == "Done"


def test_worker_completes_render_scene_job(tmp_path):
    from polo.worker import PlanWorker

    class FakeVideoEngine:
        def submit_workflow(self, prompt, negative_prompt="", seed=0, bindings=None):
            self.received_prompt = prompt
            self.received_negative_prompt = negative_prompt
            self.received_bindings = bindings
            return "comfyui-task-123"
        def wait_for_video(self, prompt_id):
            return {"status": "completed", "files": ["outputs/fake_clip.mp4"], "prompt_id": prompt_id}

    db = str(tmp_path / "video-jobs.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("video-project", "render_scene", {
        "project_id": "video-project",
        "prompt": "A character runs through a colourful city street.",
        "negative_prompt": "blur",
        "seed": 7,
    })
    engine = FakeVideoEngine()
    worker = PlanWorker(db, video_engine=engine)
    assert worker.run_once() is True
    assert "blur" in engine.received_negative_prompt
    assert engine.received_bindings["PROJECT_ID"] == "video-project"
    assert engine.received_bindings["SCENE_NUMBER"] == 1
    assert engine.received_bindings["DURATION_SECONDS"] == 8
    job = worker.memory.get_job(job_id)
    assert job["status"] == "completed"
    assert job["result"]["video"]["files"] == ["outputs/fake_clip.mp4"]
    assert job["payload"]["comfyui_prompt_id"] == "comfyui-task-123"


def test_worker_resumes_existing_comfyui_prompt_after_restart(tmp_path):
    from polo.worker import PlanWorker

    class ResumeOnlyVideoEngine:
        def submit_workflow(self, *_args, **_kwargs):
            raise AssertionError("Should resume existing ComfyUI task, not submit a duplicate")
        def wait_for_video(self, prompt_id):
            assert prompt_id == "already-submitted-task"
            return {"status": "completed", "files": ["outputs/resumed.mp4"], "prompt_id": prompt_id}

    db = str(tmp_path / "resume-video.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("resume-project", "render_scene", {
        "project_id": "resume-project",
        "prompt": "A character rides a hoverboard across a bright bridge.",
        "negative_prompt": "blur",
        "seed": 11,
    })
    claimed = memory.claim_next_job()
    assert claimed["job_id"] == job_id
    payload = claimed["payload"]
    payload["comfyui_prompt_id"] = "already-submitted-task"
    memory.update_job_payload(job_id, payload)

    # Simulate a worker restart: the running job is requeued with its external task ID intact.
    memory.recover_interrupted_jobs(max_attempts=3)
    worker = PlanWorker(db, video_engine=ResumeOnlyVideoEngine())
    assert worker.run_once() is True
    job = worker.memory.get_job(job_id)
    assert job["status"] == "completed"
    assert job["result"]["video"]["files"] == ["outputs/resumed.mp4"]


def test_worker_runs_full_story_pipeline_sequentially(tmp_path):
    from polo.worker import PlanWorker
    from polo.planner import PlanningResult

    class FakePlanner:
        def plan(self, request):
            return PlanningResult(plan={
                "title": "Two Scene Adventure",
                "visual_style": "stylized 3D",
                "aspect_ratio": "9:16",
                "characters": [{
                    "id": "hero",
                    "name": "Hero",
                    "appearance": "blue hair",
                    "outfit": "red jacket",
                }],
                "continuity_rules": ["Keep hero and outfit consistent"],
                "scenes": [
                    {
                        "scene_number": 1,
                        "location": "Forest",
                        "action": "Hero runs between trees",
                        "camera_movement": "tracking shot",
                        "visual_prompt": "sunlit forest",
                        "character_ids": ["hero"],
                        "continuity_notes": "same outfit",
                    },
                    {
                        "scene_number": 2,
                        "location": "Bridge",
                        "action": "Hero jumps over a gap",
                        "camera_movement": "low angle follow",
                        "visual_prompt": "wood bridge over river",
                        "character_ids": ["hero"],
                        "continuity_notes": "same outfit",
                    },
                ],
            }, planner_mode="quick_brain_fallback", repair_attempts=0,
                fallback_used=True, reviewers=[], warnings=[])

    class FakeVideoEngine:
        def __init__(self):
            self.prompts = []

        def submit_workflow(self, prompt, negative_prompt="", seed=0, bindings=None):
            self.prompts.append((prompt, negative_prompt, seed, bindings))
            return f"task-{len(self.prompts)}"

        def wait_for_video(self, prompt_id):
            return {
                "status": "completed",
                "files": [f"/missing/{prompt_id}.mp4"],
                "prompt_id": prompt_id,
            }

    db = str(tmp_path / "full-story.sqlite3")
    memory = MemoryStore(db)
    req = {
        "project_id": "full-story",
        "prompt": "A hero explores and escapes a forest",
        "scene_count": 2,
        "seconds_per_scene": 8,
        "visual_style": "stylized 3D",
        "aspect_ratio": "9:16",
        "negative_prompt": "no random costume changes",
        "seed": 500,
    }
    job_id = memory.create_job("full-story", "render_story", req)
    engine = FakeVideoEngine()
    worker = PlanWorker(db, video_engine=engine)
    worker.planner = FakePlanner()

    assert worker.run_once() is True
    job = worker.memory.get_job(job_id)

    # Missing scene files must never produce a falsely completed story.
    assert job["status"] != "completed"
    assert "missing_scene_files" in (job["error"] or "")
    assert job["result"] is None
    assert job["payload"]["progress"]["stage"] == "assembling"
    assert job["payload"]["progress"]["completed_scenes"] == 2
    assert len(job["payload"]["scene_results"]) == 2
    assert len(engine.prompts) == 2
    assert "CHARACTER CANON" in engine.prompts[0][0]
    assert "no random costume changes" in engine.prompts[0][1]
    assert engine.prompts[0][2] == 501
    assert engine.prompts[0][3]["SCENE_NUMBER"] == 1
    assert engine.prompts[1][3]["SCENE_NUMBER"] == 2
    assert engine.prompts[0][3]["SCENE_COUNT"] == 2


def test_worker_retries_assembly_without_rerendering_completed_scenes(tmp_path, monkeypatch):
    from polo.planner import PlanningResult
    from polo.worker import PlanWorker

    assembly_calls = 0

    def transient_assembly(files, output_path):
        nonlocal assembly_calls
        assembly_calls += 1
        if assembly_calls == 1:
            return {"assembled": False, "reason": "temporary_assembly_error"}
        return {"assembled": True, "output": output_path, "method": "test_fixture", "reason": None}

    monkeypatch.setattr("polo.worker.assemble_video", transient_assembly)

    class FakePlanner:
        def plan(self, _request):
            return PlanningResult(plan={
                "title": "Assembly Retry",
                "visual_style": "stylized 3D",
                "aspect_ratio": "9:16",
                "characters": [],
                "continuity_rules": [],
                "scenes": [{
                    "scene_number": 1,
                    "location": "Plaza",
                    "action": "The hero crosses the plaza",
                    "camera_movement": "tracking shot",
                    "visual_prompt": "A bright plaza",
                    "character_ids": [],
                }],
            }, planner_mode="quick_brain_fallback", repair_attempts=0,
                fallback_used=True, reviewers=[], warnings=[])

    class FakeVideoEngine:
        def __init__(self):
            self.submissions = 0

        def submit_workflow(self, *_args, **_kwargs):
            self.submissions += 1
            return f"assembly-retry-task-{self.submissions}"

        def wait_for_video(self, prompt_id):
            return {"status": "completed", "files": ["fixture-scene.mp4"], "prompt_id": prompt_id}

    db = str(tmp_path / "assembly-retry.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("assembly-retry", "render_story", {
        "project_id": "assembly-retry",
        "prompt": "The hero crosses a plaza",
        "scene_count": 1,
        "seconds_per_scene": 6,
        "visual_style": "stylized 3D",
        "aspect_ratio": "9:16",
    })
    engine = FakeVideoEngine()
    worker = PlanWorker(db, video_engine=engine)
    worker.planner = FakePlanner()

    assert worker.run_once() is True
    first = worker.memory.get_job(job_id)
    assert first["status"] == "queued"
    assert first["payload"]["progress"]["stage"] == "assembling"
    assert engine.submissions == 1

    assert worker.run_once() is True
    final = worker.memory.get_job(job_id)
    assert final["status"] == "completed"
    assert final["result"]["assembly"]["assembled"] is True
    assert engine.submissions == 1
    assert assembly_calls == 2


def test_worker_completes_story_only_after_successful_assembly(tmp_path, monkeypatch):
    from polo.planner import PlanningResult
    from polo.worker import PlanWorker

    assembled_files = []

    def successful_assembly(files, output_path):
        assembled_files.extend(files)
        return {
            "assembled": True,
            "output": output_path,
            "method": "test_fixture",
            "reason": None,
        }

    monkeypatch.setattr("polo.worker.assemble_video", successful_assembly)

    class FakePlanner:
        def plan(self, _request):
            return PlanningResult(plan={
                "title": "Successful Story",
                "visual_style": "stylized 3D",
                "aspect_ratio": "9:16",
                "characters": [],
                "continuity_rules": [],
                "scenes": [{
                    "scene_number": 1,
                    "location": "Garden",
                    "action": "The hero runs through the garden",
                    "camera_movement": "tracking shot",
                    "visual_prompt": "A colorful garden",
                    "character_ids": [],
                }],
            }, planner_mode="quick_brain_fallback", repair_attempts=0,
                fallback_used=True, reviewers=[], warnings=[])

    class FakeVideoEngine:
        def submit_workflow(self, *_args, **_kwargs):
            return "successful-scene-task"

        def wait_for_video(self, prompt_id):
            return {
                "status": "completed",
                "files": ["fixture-scene.mp4"],
                "prompt_id": prompt_id,
            }

    db = str(tmp_path / "successful-story.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("successful-story", "render_story", {
        "project_id": "successful-story",
        "prompt": "A hero runs through a garden",
        "scene_count": 1,
        "seconds_per_scene": 6,
        "visual_style": "stylized 3D",
        "aspect_ratio": "9:16",
    })
    worker = PlanWorker(db, video_engine=FakeVideoEngine())
    worker.planner = FakePlanner()

    assert worker.run_once() is True
    job = worker.memory.get_job(job_id)
    assert job["status"] == "completed"
    assert job["result"]["assembly"]["assembled"] is True
    assert job["result"]["progress"]["stage"] == "completed"
    assert job["payload"]["progress"]["stage"] == "completed"
    assert assembled_files == ["fixture-scene.mp4"]

def test_render_story_prompts_include_motion_beats_and_scene_bridge(tmp_path):
    from polo.pipeline import scene_prompt
    plan = {
        "title": "Continuity Run", "visual_style": "stylized 3D", "aspect_ratio": "9:16",
        "characters": [{"id": "hero", "name": "Hero", "appearance": "green hair", "outfit": "blue coat"}],
        "continuity_rules": ["same outfit"],
    }
    first = {"scene_number": 1, "location": "Forest", "action": "Hero runs toward a glowing gate",
             "character_ids": ["hero"], "transition": "camera follows the hero"}
    second = {"scene_number": 2, "location": "Gate", "action": "Hero leaps through the glowing gate",
              "character_ids": ["hero"]}
    prompt = scene_prompt(plan, second, first)
    assert "MOTION BEATS" in prompt
    assert "ESTABLISH:" in prompt and "REACTION:" in prompt
    assert "Forest" in prompt and "Gate" in prompt
    assert "teleporting characters" in prompt
    assert "CHARACTER CANON" in prompt


def test_render_retries_transient_failures_and_persists_attempt_count(tmp_path, monkeypatch):
    from polo.worker import PlanWorker
    from dataclasses import replace
    from polo import config

    class FlakyVideoEngine:
        def __init__(self): self.submissions = 0; self.polls = 0
        def submit_workflow(self, *_args, **_kwargs):
            self.submissions += 1
            return f"task-{self.submissions}"
        def wait_for_video(self, prompt_id):
            self.polls += 1
            if self.polls == 1:
                raise RuntimeError("temporary ComfyUI timeout")
            return {"status": "completed", "files": ["outputs/retry.mp4"], "prompt_id": prompt_id}

    monkeypatch.setattr("polo.worker.settings", replace(config.settings, render_retry_attempts=2, render_retry_base_seconds=0))
    db = str(tmp_path / "retry.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("retry-project", "render_scene", {
        "project_id": "retry-project", "prompt": "A hero dashes through a glowing gateway.", "seed": 3,
    })
    engine = FlakyVideoEngine()
    worker = PlanWorker(db, video_engine=engine)
    assert worker.run_once()
    job = worker.memory.get_job(job_id)
    assert job["status"] == "completed"
    assert engine.submissions == 2
    assert job["result"]["render_attempts"] == 2
    assert job["payload"]["comfyui_prompt_id"] == "task-2"


def test_full_story_worker_resumes_after_a_later_scene_fails(tmp_path, monkeypatch):
    from dataclasses import replace
    from polo import config
    from polo.planner import PlanningResult
    from polo.worker import PlanWorker

    monkeypatch.setattr("polo.worker.settings", replace(
        config.settings, render_retry_attempts=1, render_retry_base_seconds=0, max_job_attempts=3
    ))
    monkeypatch.setattr("polo.worker.assemble_video", lambda files, output: {
        "assembled": bool(files), "output": output, "method": "test_fixture", "reason": None,
    })

    class FakePlanner:
        def plan(self, _request):
            return PlanningResult(plan={
                "title": "Resume Story", "visual_style": "stylized 3D", "aspect_ratio": "9:16",
                "characters": [], "continuity_rules": [],
                "scenes": [
                    {"scene_number": 1, "location": "Hill", "action": "The hero runs uphill", "camera_movement": "tracking", "visual_prompt": "a hill", "character_ids": []},
                    {"scene_number": 2, "location": "Tower", "action": "The hero enters the tower", "camera_movement": "push in", "visual_prompt": "a tower", "character_ids": []},
                ],
            }, planner_mode="quick_brain_fallback", repair_attempts=0, fallback_used=True, reviewers=[], warnings=[])

    class FirstRunEngine:
        def __init__(self):
            self.submitted = []
        def submit_workflow(self, prompt, *_args, **_kwargs):
            self.submitted.append(prompt)
            return f"persisted-task-{len(self.submitted)}"
        def wait_for_video(self, prompt_id):
            if prompt_id == "persisted-task-2":
                raise RuntimeError("ComfyUI temporarily unavailable")
            return {"status": "completed", "files": ["/not-present/scene-1.mp4"], "prompt_id": prompt_id}

    class ResumeEngine:
        def __init__(self):
            self.submitted = 0
            self.waited = []
        def submit_workflow(self, *_args, **_kwargs):
            self.submitted += 1
            return "fresh-task-after-failure"
        def wait_for_video(self, prompt_id):
            self.waited.append(prompt_id)
            return {"status": "completed", "files": ["/not-present/scene-2.mp4"], "prompt_id": prompt_id}

    db = str(tmp_path / "story-resume.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("resume-story", "render_story", {
        "project_id": "resume-story", "prompt": "A hero crosses a hill and enters a tower",
        "scene_count": 2, "seconds_per_scene": 6, "visual_style": "stylized 3D", "aspect_ratio": "9:16",
    })
    first_engine = FirstRunEngine()
    first_worker = PlanWorker(db, video_engine=first_engine)
    first_worker.planner = FakePlanner()
    assert first_worker.run_once() is True
    partial = first_worker.memory.get_job(job_id)
    assert partial["status"] == "queued"
    assert partial["payload"]["scene_results"][0]["status"] == "completed"
    assert "comfyui_prompt_id" not in partial["payload"]["scene_results"][1]

    resume_engine = ResumeEngine()
    resumed_worker = PlanWorker(db, video_engine=resume_engine)
    resumed_worker.planner = FakePlanner()
    assert resumed_worker.run_once() is True
    final = resumed_worker.memory.get_job(job_id)
    assert final["status"] == "completed"
    assert resume_engine.submitted == 1
    assert resume_engine.waited == ["fresh-task-after-failure"]
    assert len(final["result"]["scene_results"]) == 2


def test_render_scene_retries_transient_submission_failure(tmp_path, monkeypatch):
    from dataclasses import replace
    from polo import config
    from polo.worker import PlanWorker

    monkeypatch.setattr("polo.worker.settings", replace(
        config.settings, render_retry_attempts=2, render_retry_base_seconds=0, max_job_attempts=3
    ))

    class SubmissionFlakyEngine:
        def __init__(self):
            self.submissions = 0
        def submit_workflow(self, *_args, **_kwargs):
            self.submissions += 1
            if self.submissions == 1:
                raise RuntimeError("temporary submit endpoint failure")
            return "submitted-on-retry"
        def wait_for_video(self, prompt_id):
            return {"status": "completed", "files": ["outputs/recovered.mp4"], "prompt_id": prompt_id}

    db = str(tmp_path / "submission-retry.sqlite3")
    memory = MemoryStore(db)
    job_id = memory.create_job("submission-retry", "render_scene", {
        "project_id": "submission-retry", "prompt": "A robot races across a moving bridge", "seed": 8,
    })
    engine = SubmissionFlakyEngine()
    worker = PlanWorker(db, video_engine=engine)
    assert worker.run_once() is True
    job = worker.memory.get_job(job_id)
    assert job["status"] == "completed"
    assert engine.submissions == 2
    assert job["result"]["video"]["prompt_id"] == "submitted-on-retry"
    assert job["payload"]["render_attempts"] == 2


def test_two_worker_instances_cannot_claim_the_same_job(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    db = str(tmp_path / "claim-race.sqlite3")
    first_store = MemoryStore(db)
    second_store = MemoryStore(db)
    job_id = first_store.create_job("race-project", "plan", {"prompt": "A valid sample prompt"})
    barrier = Barrier(2)

    def claim(store):
        barrier.wait(timeout=5)
        return store.claim_next_job()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, [first_store, second_store]))

    claimed = [result for result in results if result is not None]
    assert len(claimed) == 1
    assert claimed[0]["job_id"] == job_id


def test_character_memory_survives_store_reopen(tmp_path):
    from polo.schemas import CharacterCard
    from .helpers import sample_character

    db = str(tmp_path / "persistent-memory.sqlite3")
    first_store = MemoryStore(db)
    first_store.save_character("persist-project", CharacterCard.model_validate(sample_character()))

    reopened_store = MemoryStore(db)
    characters = reopened_store.list_characters("persist-project")
    assert len(characters) == 1
    assert characters[0].id == "aarav"
