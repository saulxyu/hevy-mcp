"""Tests for routine write payloads: model wire format and update preservation.

The Hevy client is faked: outbound payloads are captured and GET responses
are queued, so tests assert exactly what would be sent to the Hevy API
without network access.
"""

import pytest
from pydantic import ValidationError

import server
from models import ExerciseNoteInput, RepRange, RoutineExercise, RoutineSet


@pytest.fixture
def fake_hevy(monkeypatch):
    """Replace hevy.get/post/put with fakes. Returns (calls, state).

    state["get_responses"] is a queue consumed one entry per GET call
    (update_routine GETs twice: read-existing, then post-write verify).
    """
    calls = []
    state = {"get_responses": [], "post_response": {}, "put_response": {}}

    def fake_get(path, **params):
        calls.append(("GET", path, params))
        return state["get_responses"].pop(0)

    def fake_post(path, body):
        calls.append(("POST", path, body))
        return state["post_response"]

    def fake_put(path, body):
        calls.append(("PUT", path, body))
        return state["put_response"]

    monkeypatch.setattr(server.hevy, "get", fake_get)
    monkeypatch.setattr(server.hevy, "post", fake_post)
    monkeypatch.setattr(server.hevy, "put", fake_put)
    return calls, state


def make_routine(exercises, routine_id="r1"):
    """A GET/POST/PUT routine response as the real API returns it: the routine
    object nested under a "routine" key."""
    return {
        "routine": {
            "id": routine_id,
            "title": "Routine",
            "folder_id": None,
            "exercises": exercises,
            "created_at": "2026-12-28T00:00:00.000Z",
            "updated_at": "2026-12-28T00:00:00.000Z",
        }
    }


def make_exercise(template_id, *, notes=None, pinned=None, sets=None, index=0):
    return {
        "exercise_template_id": template_id,
        "index": index,
        "title": "Exercise",
        "notes": notes,
        "pinned_notes": pinned or [],
        "rest_seconds": None,
        "superset_id": None,
        "sets": sets or [],
    }


def make_set(**overrides):
    base = {
        "index": 0,
        "type": "normal",
        "weight_kg": None,
        "reps": None,
        "distance_meters": None,
        "duration_seconds": None,
        "custom_metric": None,
    }
    base.update(overrides)
    return base


def sent_exercises(calls, method):
    call = next(c for c in calls if c[0] == method)
    return call[2]["routine"]["exercises"]


# --- Models -----------------------------------------------------------------


def test_routine_models_never_serialize_null_pinned_notes_or_rep_range():
    for exercise in (
        RoutineExercise(exercise_template_id="T1", sets=[RoutineSet(reps=5)]),
        RoutineExercise(
            exercise_template_id="T1",
            pinned_notes=None,
            sets=[RoutineSet(reps=5, rep_range=None)],
        ),
    ):
        dumped = exercise.model_dump()
        assert dumped["pinned_notes"] == []
        assert dumped["sets"][0]["rep_range"] == {}


def test_standalone_notes_key_is_rejected():
    with pytest.raises(ValidationError, match="pinned_notes"):
        RoutineExercise.model_validate(
            {"exercise_template_id": "T1", "notes": "Note A"}
        )


def test_get_shaped_exercise_round_trips():
    # GET responses echo notes as a mirror and add read-only keys; all accepted
    got = {
        "exercise_template_id": "T1",
        "index": 0,
        "title": "Exercise",
        "notes": "Note A",
        "pinned_notes": [{"content": "Note A", "id": "n1", "created_at": "x"}],
        "rest_seconds": None,
        "superset_id": None,
        "sets": [{"index": 0, "type": "normal", "weight_kg": 80, "reps": 5}],
    }
    exercise = RoutineExercise.model_validate(got)
    dumped = exercise.model_dump()
    assert dumped["pinned_notes"] == [{"content": "Note A"}]
    assert "notes" not in dumped
    assert dumped["sets"][0]["rep_range"] == {}


def test_routine_set_rep_range_serialization():
    assert RoutineSet(rep_range=RepRange(start=6, end=10)).model_dump()[
        "rep_range"
    ] == {
        "start": 6,
        "end": 10,
    }
    assert RoutineSet(rep_range=RepRange(start=6)).model_dump()["rep_range"] == {
        "start": 6
    }
    assert RoutineSet(rep_range=RepRange()).model_dump()["rep_range"] == {}


# --- Create -------------------------------------------------------------


def test_create_with_omitted_pinned_notes_succeeds(fake_hevy):
    """Required: create with omitted pinned_notes succeeds (no null sent)."""
    calls, state = fake_hevy
    state["post_response"] = {"routine": [{"id": "r1"}]}
    state["get_responses"] = [
        make_routine(
            [
                make_exercise(
                    "T1",
                    notes="Note A",
                    pinned=[{"content": "Note A", "id": "n1", "created_at": "x"}],
                    sets=[make_set(weight_kg=80, reps=5)],
                ),
                make_exercise("T2", sets=[make_set(duration_seconds=60)]),
            ]
        )
    ]

    result = server.create_routine(
        title="R",
        exercises=[
            RoutineExercise(
                exercise_template_id="T1",
                pinned_notes=[ExerciseNoteInput(content="Note A")],
                sets=[RoutineSet(weight_kg=80, reps=5)],
            ),
            RoutineExercise(
                exercise_template_id="T2", sets=[RoutineSet(duration_seconds=60)]
            ),
        ],
    )

    exercises = sent_exercises(calls, "POST")
    # explicit pinned_notes pass through
    assert exercises[0]["pinned_notes"] == [{"content": "Note A"}]
    # omitted pinned_notes -> empty array, not null
    assert exercises[1]["pinned_notes"] == []
    # omitted rep_range -> empty object, not null
    assert exercises[0]["sets"][0]["rep_range"] == {}
    assert exercises[1]["sets"][0]["rep_range"] == {}
    # supplied values pass through
    assert exercises[0]["sets"][0]["weight_kg"] == 80
    assert exercises[0]["sets"][0]["reps"] == 5
    assert exercises[1]["sets"][0]["duration_seconds"] == 60
    # verification matched what was sent -> no warnings
    assert "warnings" not in result


def test_create_explicit_pinned_notes_and_rep_range_win(fake_hevy):
    calls, state = fake_hevy
    state["post_response"] = {"routine": {"id": "r1"}}  # dict-shaped response
    state["get_responses"] = [
        make_routine(
            [
                make_exercise(
                    "T1",
                    pinned=[{"content": "Pinned", "id": "n1", "created_at": "x"}],
                    sets=[make_set(reps=8), make_set(reps=8)],
                )
            ]
        )
    ]

    server.create_routine(
        title="R",
        exercises=[
            RoutineExercise(
                exercise_template_id="T1",
                pinned_notes=[ExerciseNoteInput(content="Pinned")],
                sets=[
                    RoutineSet(reps=8, rep_range=RepRange(start=6, end=10)),
                    RoutineSet(reps=8, rep_range=RepRange()),
                ],
            )
        ],
    )

    exercises = sent_exercises(calls, "POST")
    assert exercises[0]["pinned_notes"] == [{"content": "Pinned"}]
    # explicit rep_range passes through; empty RepRange() serializes as {}
    assert exercises[0]["sets"][0]["rep_range"] == {"start": 6, "end": 10}
    assert exercises[0]["sets"][1]["rep_range"] == {}


def test_create_warns_when_notes_are_dropped_upstream(fake_hevy):
    calls, state = fake_hevy
    state["post_response"] = {"routine": [{"id": "r1"}]}
    # simulate Hevy dropping the note despite our normalization
    state["get_responses"] = [
        make_routine([make_exercise("T1", sets=[make_set(weight_kg=80, reps=5)])])
    ]

    result = server.create_routine(
        title="R",
        exercises=[
            RoutineExercise(
                exercise_template_id="T1",
                pinned_notes=[ExerciseNoteInput(content="Note A")],
                sets=[RoutineSet(weight_kg=80, reps=5)],
            )
        ],
    )

    assert "warnings" in result
    assert any("note was not saved" in w and "Note A" in w for w in result["warnings"])


def test_create_warns_when_verification_cannot_run(fake_hevy):
    calls, state = fake_hevy
    state["post_response"] = {"unexpected": "shape"}

    result = server.create_routine(title="R", exercises=[])

    assert any("verification skipped" in w for w in result["warnings"])


# --- Update -------------------------------------------------------------


def test_update_with_omitted_rep_range_preserves_existing_data(fake_hevy):
    """Required: update with omitted rep_range clears no notes/pinned/ranges."""
    calls, state = fake_hevy
    existing = make_routine(
        [
            make_exercise(
                "T1",
                notes="Existing note",
                pinned=[{"content": "Existing note", "id": "n1", "created_at": "x"}],
                sets=[
                    make_set(weight_kg=80, reps=8, rep_range={"start": 6, "end": 10}),
                    make_set(weight_kg=80, reps=8, index=1),
                ],
            )
        ]
    )
    after = make_routine(
        [
            make_exercise(
                "T1",
                notes="Existing note",
                pinned=[{"content": "Existing note", "id": "n2", "created_at": "y"}],
                sets=[
                    make_set(weight_kg=80, reps=8, rep_range={"start": 6, "end": 10}),
                    make_set(weight_kg=80, reps=8, index=1),
                ],
            )
        ]
    )
    state["get_responses"] = [existing, after]
    state["put_response"] = {"routine": [{"id": "r1"}]}

    result = server.update_routine(
        routine_id="r1",
        title="R",
        exercises=[
            RoutineExercise(
                exercise_template_id="T1",
                sets=[
                    RoutineSet(weight_kg=80, reps=8),
                    RoutineSet(weight_kg=80, reps=8),
                ],
            )
        ],
    )

    # read-existing GET happens before the PUT; verification GET after
    assert [c[0] for c in calls] == ["GET", "PUT", "GET"]

    exercises = sent_exercises(calls, "PUT")
    exercise = exercises[0]
    # omitted notes/pinned_notes -> existing pinned notes preserved
    assert exercise["pinned_notes"] == [{"content": "Existing note"}]
    # omitted rep_range -> existing range preserved where one exists...
    assert exercise["sets"][0]["rep_range"] == {"start": 6, "end": 10}
    # ...and {} only for the set that genuinely has no range
    assert exercise["sets"][1]["rep_range"] == {}
    assert "warnings" not in result


def test_update_matches_reordered_and_duplicate_templates(fake_hevy):
    calls, state = fake_hevy
    existing = make_routine(
        [
            make_exercise("A", notes="note a", pinned=[{"content": "note a"}], index=0),
            make_exercise("B", notes="note b", pinned=[{"content": "note b"}], index=1),
            make_exercise(
                "A", notes="note a2", pinned=[{"content": "note a2"}], index=2
            ),
        ]
    )
    state["get_responses"] = [existing, make_routine([])]
    state["put_response"] = {"routine": [{"id": "r1"}]}

    server.update_routine(
        routine_id="r1",
        title="R",
        exercises=[
            RoutineExercise(exercise_template_id="A", sets=[]),
            RoutineExercise(exercise_template_id="A", sets=[]),
            RoutineExercise(exercise_template_id="B", sets=[]),
        ],
    )

    exercises = sent_exercises(calls, "PUT")
    # duplicates matched in order of occurrence, reordering respected
    assert exercises[0]["pinned_notes"] == [{"content": "note a"}]
    assert exercises[1]["pinned_notes"] == [{"content": "note a2"}]
    assert exercises[2]["pinned_notes"] == [{"content": "note b"}]


def test_update_new_exercise_defaults_to_empty(fake_hevy):
    calls, state = fake_hevy
    existing = make_routine(
        [make_exercise("T1", notes="old", pinned=[{"content": "old"}])]
    )
    state["get_responses"] = [existing, make_routine([])]
    state["put_response"] = {"routine": [{"id": "r1"}]}

    server.update_routine(
        routine_id="r1",
        title="R",
        exercises=[
            RoutineExercise(exercise_template_id="T2", sets=[RoutineSet(reps=5)])
        ],
    )

    exercises = sent_exercises(calls, "PUT")
    assert exercises[0]["pinned_notes"] == []
    assert exercises[0]["sets"][0]["rep_range"] == {}


def test_update_explicit_values_override_existing(fake_hevy):
    calls, state = fake_hevy
    existing = make_routine(
        [
            make_exercise(
                "T1",
                notes="Old",
                pinned=[{"content": "Old"}],
                sets=[make_set(reps=8, rep_range={"start": 6, "end": 10})],
            )
        ]
    )
    state["get_responses"] = [existing, make_routine([])]
    state["put_response"] = {"routine": [{"id": "r1"}]}

    server.update_routine(
        routine_id="r1",
        title="R",
        exercises=[
            RoutineExercise(
                exercise_template_id="T1",
                pinned_notes=[ExerciseNoteInput(content="New")],
                sets=[RoutineSet(reps=5, rep_range=RepRange(start=3, end=5))],
            )
        ],
    )

    exercises = sent_exercises(calls, "PUT")
    assert exercises[0]["pinned_notes"] == [{"content": "New"}]
    assert exercises[0]["sets"][0]["rep_range"] == {"start": 3, "end": 5}


def test_update_explicit_empty_pinned_notes_clears_notes(fake_hevy):
    calls, state = fake_hevy
    existing = make_routine(
        [make_exercise("T1", notes="Old", pinned=[{"content": "Old"}])]
    )
    state["get_responses"] = [existing, make_routine([])]
    state["put_response"] = {"routine": [{"id": "r1"}]}

    server.update_routine(
        routine_id="r1",
        title="R",
        exercises=[
            RoutineExercise(exercise_template_id="T1", pinned_notes=[], sets=[])
        ],
    )

    exercises = sent_exercises(calls, "PUT")
    assert exercises[0]["pinned_notes"] == []


# --- Nullable scalars -----------------------------------------------------


def test_bodyweight_and_timed_sets_keep_nullable_scalars(fake_hevy):
    """Required: bodyweight/timed/distance sets retain valid nullable fields."""
    calls, state = fake_hevy
    state["post_response"] = {"routine": [{"id": "r1"}]}
    state["get_responses"] = [
        make_routine(
            [
                make_exercise(
                    "T1",
                    sets=[
                        make_set(reps=10),
                        make_set(duration_seconds=60, index=1),
                        make_set(distance_meters=1000, duration_seconds=300, index=2),
                    ],
                )
            ]
        )
    ]

    server.create_routine(
        title="R",
        exercises=[
            RoutineExercise(
                exercise_template_id="T1",
                sets=[
                    RoutineSet(reps=10),  # bodyweight: no weight
                    RoutineSet(duration_seconds=60),  # timed: no reps/weight
                    RoutineSet(distance_meters=1000, duration_seconds=300),
                ],
            )
        ],
    )

    sets = sent_exercises(calls, "POST")[0]["sets"]
    # nulls are NOT stripped: keys stay present with null values
    assert sets[0]["weight_kg"] is None and "weight_kg" in sets[0]
    assert sets[0]["reps"] == 10
    assert sets[1]["duration_seconds"] == 60
    assert sets[1]["reps"] is None and "reps" in sets[1]
    assert sets[1]["weight_kg"] is None and "weight_kg" in sets[1]
    assert sets[2]["distance_meters"] == 1000
    assert sets[2]["duration_seconds"] == 300
    assert all(s["rep_range"] == {} for s in sets)
