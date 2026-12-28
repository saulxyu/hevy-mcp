from typing import Any, Literal

from pydantic import BaseModel, field_serializer, model_validator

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

    @field_serializer("rep_range")
    def serialize_rep_range(self, rep_range: RepRange | None) -> dict:
        # Hevy rejects null here ("Expected object, received null"); {} = no range.
        return rep_range.model_dump(exclude_none=True) if rep_range else {}


class RoutineExercise(BaseModel):
    exercise_template_id: str
    superset_id: int | None = None
    rest_seconds: int | None = None
    pinned_notes: list[ExerciseNoteInput] | None = None
    sets: list[RoutineSet] = []

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_notes(cls, data: Any) -> Any:
        # GET echoes notes as a mirror of pinned_notes; reject it only standalone.
        if isinstance(data, dict) and data.get("notes") and "pinned_notes" not in data:
            raise ValueError(
                "notes is no longer accepted; use pinned_notes=[{'content': '...'}]"
            )
        return data

    @field_serializer("pinned_notes")
    def serialize_pinned_notes(
        self, pinned_notes: list[ExerciseNoteInput] | None
    ) -> list[dict]:
        # Hevy rejects null here ("Expected array, received null"); [] = no notes.
        return [note.model_dump() for note in pinned_notes or []]
