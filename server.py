from typing import Literal

from fastmcp import FastMCP

import client as hevy
from models import RoutineExercise, WorkoutExercise

mcp = FastMCP("Hevy")

READ_ONLY = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
CREATE = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": False,
}
IDEMPOTENT_WRITE = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
DESTRUCTIVE_IDEMPOTENT = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": True,
    "openWorldHint": False,
}


# === Workouts ===


@mcp.tool(annotations=READ_ONLY)
def list_workouts(page: int = 1, page_size: int = 5) -> dict:
    """Get a paginated list of workouts."""
    return hevy.get("/v1/workouts", page=page, pageSize=page_size)


@mcp.tool(annotations=READ_ONLY)
def get_workout_count() -> dict:
    """Get the total number of workouts on the account."""
    return hevy.get("/v1/workouts/count")


@mcp.tool(annotations=READ_ONLY)
def get_workout(workout_id: str) -> dict:
    """Get a single workout's complete details by ID."""
    return hevy.get(f"/v1/workouts/{workout_id}")


@mcp.tool(annotations=READ_ONLY)
def get_workout_events(
    since: str,
    page: int = 1,
    page_size: int = 5,
) -> dict:
    """Get paginated workout events (updates or deletes) since a given ISO 8601 timestamp.

    Useful for syncing a local cache without fetching all workouts. Events are newest-first.
    """
    return hevy.get("/v1/workouts/events", page=page, pageSize=page_size, since=since)


@mcp.tool(annotations=CREATE)
def create_workout(
    title: str,
    start_time: str,
    end_time: str,
    exercises: list[WorkoutExercise] | None = None,
    description: str | None = None,
    is_private: bool = False,
) -> dict:
    """Create a new workout.

    start_time / end_time: ISO 8601 timestamps, e.g. '2024-08-14T12:00:00Z'.
    """
    return hevy.post(
        "/v1/workouts",
        {
            "workout": {
                "title": title,
                "description": description,
                "start_time": start_time,
                "end_time": end_time,
                "is_private": is_private,
                "exercises": [e.model_dump() for e in (exercises or [])],
            }
        },
    )


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT)
def update_workout(
    workout_id: str,
    title: str,
    start_time: str,
    end_time: str,
    exercises: list[WorkoutExercise] | None = None,
    description: str | None = None,
    is_private: bool = False,
) -> dict:
    """Update an existing workout. All fields are overwritten.

    Fields that are omitted or null are cleared, including nested exercise/set
    fields. To preserve a field's current value (e.g. description), first call
    get_workout and pass the value back here.
    """
    return hevy.put(
        f"/v1/workouts/{workout_id}",
        {
            "workout": {
                "title": title,
                "description": description,
                "start_time": start_time,
                "end_time": end_time,
                "is_private": is_private,
                "exercises": [e.model_dump() for e in (exercises or [])],
            }
        },
    )


# === Users ===


@mcp.tool(annotations=READ_ONLY)
def get_user_info() -> dict:
    """Get the authenticated user's info (id, name, profile URL)."""
    return hevy.get("/v1/user/info")


# === Routines ===


@mcp.tool(annotations=READ_ONLY)
def list_routines(page: int = 1, page_size: int = 5) -> dict:
    """Get a paginated list of routines."""
    return hevy.get("/v1/routines", page=page, pageSize=page_size)


@mcp.tool(annotations=READ_ONLY)
def get_routine(routine_id: str) -> dict:
    """Get a routine by its ID."""
    return hevy.get(f"/v1/routines/{routine_id}")


def _unwrap_routine(response: dict) -> dict:
    """Routine responses nest the object under "routine" (dict or list)."""
    routine = response.get("routine")
    if isinstance(routine, list):
        routine = routine[0] if routine else None
    return routine if isinstance(routine, dict) else response


def _extract_routine_id(response: dict) -> str | None:
    return _unwrap_routine(response).get("id")


def _match_existing_exercises(
    exercises: list[RoutineExercise], existing_exercises: list[dict]
) -> list[dict | None]:
    """Pair exercises with existing ones by template id, duplicates in order."""
    queues: dict[str, list[dict]] = {}
    for old in existing_exercises:
        queues.setdefault(old["exercise_template_id"], []).append(old)
    matched: list[dict | None] = []
    for e in exercises:
        queue = queues.get(e.exercise_template_id)
        matched.append(queue.pop(0) if queue else None)
    return matched


def _existing_pinned_notes(exercise: dict) -> list[dict]:
    return [
        {"content": note["content"]}
        for note in exercise.get("pinned_notes") or []
        if note.get("content")
    ]


def _preserve_omitted_fields(
    exercises: list[RoutineExercise], existing_exercises: list[dict]
) -> list[dict]:
    """Dump exercises, keeping existing notes and rep ranges the caller omitted."""
    matched = (
        _match_existing_exercises(exercises, existing_exercises)
        if existing_exercises
        else [None] * len(exercises)
    )
    payloads = []
    for exercise, old in zip(exercises, matched):
        payload = exercise.model_dump()
        if exercise.pinned_notes is None and old is not None:
            payload["pinned_notes"] = _existing_pinned_notes(old)
        old_sets = (old or {}).get("sets") or []
        for i, set_payload in enumerate(payload["sets"]):
            existing_range = old_sets[i].get("rep_range") if i < len(old_sets) else None
            if exercise.sets[i].rep_range is None and existing_range:
                set_payload["rep_range"] = existing_range
        payloads.append(payload)
    return payloads


def _verify_routine(routine_id: str, sent_exercises: list[dict]) -> list[str]:
    """Read the routine back; warn about anything sent that did not persist."""
    try:
        routine = _unwrap_routine(hevy.get(f"/v1/routines/{routine_id}"))
    except Exception as exc:
        return [
            "Post-write verification could not run (the write itself may have "
            f"succeeded): {exc}"
        ]
    warnings = []
    got = routine.get("exercises") or []
    if len(got) != len(sent_exercises):
        warnings.append(
            f"Sent {len(sent_exercises)} exercises but the routine now has {len(got)}"
        )
    for i, sent in enumerate(sent_exercises[: len(got)]):
        g = got[i]
        label = f"exercise {i} ({sent['exercise_template_id']})"
        if g.get("exercise_template_id") != sent["exercise_template_id"]:
            warnings.append(
                f"{label}: routine now has exercise "
                f"{g.get('exercise_template_id')} at this position"
            )
            continue
        sent_sets = sent["sets"]
        got_sets = g.get("sets") or []
        if len(sent_sets) != len(got_sets):
            warnings.append(
                f"{label}: sent {len(sent_sets)} sets but {len(got_sets)} were saved"
            )
        got_notes = [n.get("content") for n in (g.get("pinned_notes") or [])]
        for note in sent["pinned_notes"]:
            if note["content"] not in got_notes:
                warnings.append(f"{label}: note was not saved: {note['content']!r}")
        for j, sent_set in enumerate(sent_sets[: len(got_sets)]):
            sent_range = sent_set["rep_range"]
            got_range = got_sets[j].get("rep_range") or {}
            if sent_range and sent_range != got_range:
                warnings.append(
                    f"{label} set {j}: rep_range {sent_range} was not saved "
                    f"(got {got_range or 'none'})"
                )
    return warnings


@mcp.tool(annotations=CREATE)
def create_routine(
    title: str,
    exercises: list[RoutineExercise] | None = None,
    folder_id: float | None = None,
    notes: str | None = None,
) -> dict:
    """Create a new routine.

    Pass folder_id=null to place it in the default 'My Routines' folder.
    Exercise notes are written via pinned_notes; rep_range may be omitted per
    set. After writing, the routine is read back and a "warnings" key is added
    to the response if anything sent did not persist.
    """
    sent = [e.model_dump() for e in (exercises or [])]
    result = hevy.post(
        "/v1/routines",
        {
            "routine": {
                "title": title,
                "folder_id": folder_id,
                "notes": notes,
                "exercises": sent,
            }
        },
    )
    routine_id = _extract_routine_id(result)
    if routine_id is None:
        result["warnings"] = [
            "Post-write verification skipped: no routine id in the create response"
        ]
        return result
    warnings = _verify_routine(routine_id, sent)
    if warnings:
        result["warnings"] = warnings
    return result


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT)
def update_routine(
    routine_id: str,
    title: str,
    exercises: list[RoutineExercise] | None = None,
    folder_id: float | None = None,
    notes: str | None = None,
) -> dict:
    """Update an existing routine. All fields are overwritten.

    Omitted exercise pinned_notes and set rep_range are preserved from the
    existing routine (exercises matched by template id, duplicates in order;
    sets by position). Pass pinned_notes=[] or rep_range={} to clear them.
    Scalar fields (weight_kg, reps, rest_seconds, ...) keep full-overwrite
    semantics: omitted or null clears them.

    folder_id: the folder to move the routine to. Pass null (the default) for
    the default 'My Routines' folder; to keep the current folder, read it via
    get_routine and pass it back.

    Routine-level notes are write-only — the API never returns them, so they
    cannot be preserved across updates.

    After writing, the routine is read back and a "warnings" key is added to
    the response if anything sent did not persist.
    """
    existing = _unwrap_routine(hevy.get(f"/v1/routines/{routine_id}"))
    sent = _preserve_omitted_fields(exercises or [], existing.get("exercises") or [])
    result = hevy.put(
        f"/v1/routines/{routine_id}",
        {
            "routine": {
                "title": title,
                "folder_id": folder_id,
                "notes": notes,
                "exercises": sent,
            }
        },
    )
    warnings = _verify_routine(routine_id, sent)
    if warnings:
        result["warnings"] = warnings
    return result


# === Exercise Templates ===


@mcp.tool(annotations=READ_ONLY)
def list_exercise_templates(page: int = 1, page_size: int = 5) -> dict:
    """Get a paginated list of exercise templates available on the account."""
    return hevy.get("/v1/exercise_templates", page=page, pageSize=page_size)


@mcp.tool(annotations=READ_ONLY)
def get_exercise_template(exercise_template_id: str) -> dict:
    """Get a single exercise template by ID."""
    return hevy.get(f"/v1/exercise_templates/{exercise_template_id}")


@mcp.tool(annotations=CREATE)
def create_exercise_template(
    title: str,
    exercise_type: Literal[
        "weight_reps",
        "reps_only",
        "bodyweight_reps",
        "bodyweight_assisted_reps",
        "duration",
        "weight_duration",
        "distance_duration",
        "short_distance_weight",
    ],
    primary_muscle_group: Literal[
        "abdominals",
        "shoulders",
        "biceps",
        "triceps",
        "forearms",
        "quadriceps",
        "hamstrings",
        "calves",
        "glutes",
        "abductors",
        "adductors",
        "lats",
        "upper_back",
        "traps",
        "lower_back",
        "chest",
        "cardio",
        "neck",
        "full_body",
        "other",
    ],
    equipment_category: Literal[
        "none",
        "barbell",
        "dumbbell",
        "kettlebell",
        "machine",
        "plate",
        "resistance_band",
        "suspension",
        "other",
    ],
    other_muscles: list[str] | None = None,
) -> dict:
    """Create a new custom exercise template."""
    return hevy.post(
        "/v1/exercise_templates",
        {
            "exercise": {
                "title": title,
                "exercise_type": exercise_type,
                "muscle_group": primary_muscle_group,
                "equipment_category": equipment_category,
                "other_muscles": other_muscles or [],
            }
        },
    )


# === Routine Folders ===


@mcp.tool(annotations=READ_ONLY)
def list_routine_folders(page: int = 1, page_size: int = 5) -> dict:
    """Get a paginated list of routine folders."""
    return hevy.get("/v1/routine_folders", page=page, pageSize=page_size)


@mcp.tool(annotations=READ_ONLY)
def get_routine_folder(folder_id: str) -> dict:
    """Get a single routine folder by ID."""
    return hevy.get(f"/v1/routine_folders/{folder_id}")


@mcp.tool(annotations={**CREATE, "destructiveHint": True})
def create_routine_folder(title: str) -> dict:
    """Create a new routine folder at index 0; existing folders shift up."""
    return hevy.post("/v1/routine_folders", {"routine_folder": {"title": title}})


# === Exercise History ===


@mcp.tool(annotations=READ_ONLY)
def get_exercise_history(
    exercise_template_id: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Get exercise history for a specific exercise template.

    start_date / end_date: ISO 8601 date strings, e.g. '2024-01-01'.
    """
    return hevy.get(
        f"/v1/exercise_history/{exercise_template_id}",
        start_date=start_date,
        end_date=end_date,
    )


# === Pinned Notes ===


@mcp.tool(annotations=READ_ONLY)
def list_pinned_notes(
    page: int = 1,
    page_size: int = 100,
    exercise_template_id: str | None = None,
) -> dict:
    """Get a paginated list of notes pinned to exercise templates, oldest first.

    exercise_template_id: optionally filter to notes on a single exercise template.
    """
    return hevy.get(
        "/v1/pinned_notes",
        page=page,
        pageSize=page_size,
        exercise_template_id=exercise_template_id,
    )


@mcp.tool(annotations=CREATE)
def create_pinned_note(exercise_template_id: str, content: str) -> dict:
    """Pin a note to an exercise template. Hevy shows it on that exercise in workouts, routines and the exercise details."""
    return hevy.post(
        "/v1/pinned_notes",
        {
            "pinned_note": {
                "exercise_template_id": exercise_template_id,
                "content": content,
            }
        },
    )


@mcp.tool(annotations=IDEMPOTENT_WRITE)
def update_pinned_note(note_id: str, content: str) -> dict:
    """Update the content of a pinned note."""
    return hevy.put(
        f"/v1/pinned_notes/{note_id}",
        {"pinned_note": {"content": content}},
    )


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT)
def delete_pinned_note(note_id: str) -> dict:
    """Delete a pinned note."""
    return hevy.delete(f"/v1/pinned_notes/{note_id}")


# === Body Measurements ===


@mcp.tool(annotations=READ_ONLY)
def list_body_measurements(page: int = 1, page_size: int = 5) -> dict:
    """Get a paginated list of body measurements."""
    return hevy.get("/v1/body_measurements", page=page, pageSize=page_size)


@mcp.tool(annotations=READ_ONLY)
def get_body_measurement(date: str) -> dict:
    """Get a single body measurement by date (YYYY-MM-DD)."""
    return hevy.get(f"/v1/body_measurements/{date}")


@mcp.tool(annotations=CREATE)
def create_body_measurement(
    date: str,
    weight_kg: float | None = None,
    lean_mass_kg: float | None = None,
    fat_percent: float | None = None,
    neck_cm: float | None = None,
    shoulder_cm: float | None = None,
    chest_cm: float | None = None,
    left_bicep_cm: float | None = None,
    right_bicep_cm: float | None = None,
    left_forearm_cm: float | None = None,
    right_forearm_cm: float | None = None,
    abdomen: float | None = None,
    waist: float | None = None,
    hips: float | None = None,
    left_thigh: float | None = None,
    right_thigh: float | None = None,
    left_calf: float | None = None,
    right_calf: float | None = None,
) -> dict:
    """Create a body measurement entry. Returns 409 if an entry already exists for that date.

    date: YYYY-MM-DD format, e.g. '2024-08-14'.
    """
    return hevy.post(
        "/v1/body_measurements",
        {
            "date": date,
            "weight_kg": weight_kg,
            "lean_mass_kg": lean_mass_kg,
            "fat_percent": fat_percent,
            "neck_cm": neck_cm,
            "shoulder_cm": shoulder_cm,
            "chest_cm": chest_cm,
            "left_bicep_cm": left_bicep_cm,
            "right_bicep_cm": right_bicep_cm,
            "left_forearm_cm": left_forearm_cm,
            "right_forearm_cm": right_forearm_cm,
            "abdomen": abdomen,
            "waist": waist,
            "hips": hips,
            "left_thigh": left_thigh,
            "right_thigh": right_thigh,
            "left_calf": left_calf,
            "right_calf": right_calf,
        },
    )


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT)
def update_body_measurement(
    date: str,
    weight_kg: float | None = None,
    lean_mass_kg: float | None = None,
    fat_percent: float | None = None,
    neck_cm: float | None = None,
    shoulder_cm: float | None = None,
    chest_cm: float | None = None,
    left_bicep_cm: float | None = None,
    right_bicep_cm: float | None = None,
    left_forearm_cm: float | None = None,
    right_forearm_cm: float | None = None,
    abdomen: float | None = None,
    waist: float | None = None,
    hips: float | None = None,
    left_thigh: float | None = None,
    right_thigh: float | None = None,
    left_calf: float | None = None,
    right_calf: float | None = None,
) -> dict:
    """Update an existing body measurement. All fields are overwritten; omitted fields become null.

    date: YYYY-MM-DD format, e.g. '2024-08-14'.
    """
    return hevy.put(
        f"/v1/body_measurements/{date}",
        {
            "weight_kg": weight_kg,
            "lean_mass_kg": lean_mass_kg,
            "fat_percent": fat_percent,
            "neck_cm": neck_cm,
            "shoulder_cm": shoulder_cm,
            "chest_cm": chest_cm,
            "left_bicep_cm": left_bicep_cm,
            "right_bicep_cm": right_bicep_cm,
            "left_forearm_cm": left_forearm_cm,
            "right_forearm_cm": right_forearm_cm,
            "abdomen": abdomen,
            "waist": waist,
            "hips": hips,
            "left_thigh": left_thigh,
            "right_thigh": right_thigh,
            "left_calf": left_calf,
            "right_calf": right_calf,
        },
    )


def main():
    mcp.run()


if __name__ == "__main__":
    main()
