from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class SetCreate(BaseModel):
    """Data for creating a single set."""
    reps: int = Field(gt=0)
    weight: float = Field(ge=0)
    order: Optional[int] = Field(default=None, gt=0)


class ExerciseSetsCreate(BaseModel):
    """Sets performed for one exercise in a workout."""
    exercise_id: int = Field(gt=0)
    sets: List[SetCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_set_orders(self):
        orders = [item.order if item.order is not None else index + 1
                  for index, item in enumerate(self.sets)]
        if len(orders) != len(set(orders)):
            raise ValueError("Set order values must be unique within an exercise")
        return self


class SessionCreate(BaseModel):
    """A workout with several exercises, with legacy single-exercise support."""
    exercises: Optional[List[ExerciseSetsCreate]] = None
    exercise_id: Optional[int] = Field(default=None, gt=0)
    sets: Optional[List[SetCreate]] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def require_exercises_or_legacy_exercise(self):
        has_grouped_exercises = bool(self.exercises)
        has_legacy_exercise = self.exercise_id is not None and bool(self.sets)
        if has_grouped_exercises == has_legacy_exercise:
            raise ValueError("Provide exercises or one exercise_id with sets")
        if self.exercises:
            exercise_ids = [item.exercise_id for item in self.exercises]
            if len(exercise_ids) != len(set(exercise_ids)):
                raise ValueError("Each exercise can appear only once per workout")
        return self

    def exercise_entries(self) -> List[ExerciseSetsCreate]:
        if self.exercises:
            return self.exercises
        return [ExerciseSetsCreate(exercise_id=self.exercise_id, sets=self.sets)]


class SetResponse(BaseModel):
    id: int
    exercise_id: int
    reps: int
    weight: float
    order: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ExerciseSetsResponse(BaseModel):
    exercise_id: int
    sets: List[SetResponse]


class SessionResponse(BaseModel):
    id: int
    exercise_id: int
    exercises: List[ExerciseSetsResponse] = Field(default_factory=list)
    sets: List[SetResponse]
    notes: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True
