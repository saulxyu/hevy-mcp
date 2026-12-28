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


@mcp.tool(annotations=CREATE)
def create_routine(
    title: str,
    exercises: list[RoutineExercise] | None = None,
    folder_id: float | None = None,
    notes: str | None = None,
) -> dict:
    """Create a new routine.

    Pass folder_id=null to place it in the default 'My Routines' folder.
    """
    return hevy.post(
        "/v1/routines",
        {
            "routine": {
                "title": title,
                "folder_id": folder_id,
                "notes": notes,
                "exercises": [e.model_dump() for e in (exercises or [])],
            }
        },
    )


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT)
def update_routine(
    routine_id: str,
    title: str,
    exercises: list[RoutineExercise] | None = None,
    folder_id: float | None = None,
    notes: str | None = None,
) -> dict:
    """Update an existing routine. All fields are overwritten.

    Fields that are omitted or null are cleared. folder_id: the folder to move the
    routine to. Pass null (the default) to place it in the default 'My Routines'
    folder. To keep the current folder, first call get_routine to read its
    folder_id and pass it back here.

    Note: routine-level notes are write-only — the API accepts them on
    create/update but never returns them, so existing notes cannot be read back
    or preserved across updates.
    """
    return hevy.put(
        f"/v1/routines/{routine_id}",
        {
            "routine": {
                "title": title,
                "folder_id": folder_id,
                "notes": notes,
                "exercises": [e.model_dump() for e in (exercises or [])],
            }
        },
    )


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
