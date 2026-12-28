from typing import Literal

from pydantic import BaseModel

SetType = Literal["warmup", "normal", "failure", "dropset"]


class ExerciseNoteInput(BaseModel):
    content: str


class WorkoutSet(BaseModel):
    type: SetType = "normal"
    weight_kg: float | None = None
    reps: int | None = None
    distance_meters: int | None = None
    duration_seconds: int | None = None
    custom_metric: float | None = None
    rpe: float | None = None  # One of: 6, 7, 7.5, 8, 8.5, 9, 9.5, 10


class WorkoutExercise(BaseModel):
    exercise_template_id: str
    superset_id: int | None = None
    notes: str | None = None
    pinned_notes: list[ExerciseNoteInput] | None = None
    sets: list[WorkoutSet] = []


class RepRange(BaseModel):
    start: int | None = None
    end: int | None = None


class RoutineSet(BaseModel):
    type: SetType = "normal"
    weight_kg: float | None = None
    reps: int | None = None
    distance_meters: int | None = None
    duration_seconds: int | None = None
    custom_metric: float | None = None
    rep_range: RepRange | None = None


class RoutineExercise(BaseModel):
    exercise_template_id: str
    superset_id: int | None = None
    rest_seconds: int | None = None
    notes: str | None = None
    pinned_notes: list[ExerciseNoteInput] | None = None
    sets: list[RoutineSet] = []
