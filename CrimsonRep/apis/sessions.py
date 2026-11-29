from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session as DbSession

from CrimsonRep.core.dependencies import get_database_session
from CrimsonRep.models.session import Session as WorkoutSession, Set
from CrimsonRep.models.user import User
from CrimsonRep.models.muscle_group import Exercise
from CrimsonRep.schemas.session import (
    ExerciseSetsResponse,
    SessionCreate,
    SessionResponse,
    SetResponse,
)
from CrimsonRep.core.security import get_current_user

router = APIRouter()


def serialize_session(session: WorkoutSession) -> SessionResponse:
    """Return a workout with its sets grouped under each exercise."""
    sets_by_exercise = {}
    for workout_set in session.sets:
        sets_by_exercise.setdefault(workout_set.exercise_id, []).append(workout_set)

    serialized_sets = {
        exercise_id: [
            SetResponse(
                id=item.id,
                exercise_id=item.exercise_id,
                reps=item.reps,
                weight=item.weight,
                order=item.order,
                created_at=item.created_at,
            )
            for item in sorted(items, key=lambda current: current.order)
        ]
        for exercise_id, items in sets_by_exercise.items()
    }
    return SessionResponse(
        id=session.id,
        exercise_id=session.exercise_id,
        exercises=[
            ExerciseSetsResponse(exercise_id=exercise_id, sets=items)
            for exercise_id, items in serialized_sets.items()
        ],
        sets=[item for items in serialized_sets.values() for item in items],
        notes=session.notes,
        created_at=session.created_at,
    )

@router.post("/sessions", response_model=SessionResponse)
def log_workout(
    session_data: SessionCreate,
    db: DbSession = Depends(get_database_session),
    current_user: User = Depends(get_current_user)
):
    """Log one workout containing one or more exercises and their sets.
    Request body example:
    {
        "exercises": [
            {"exercise_id": 5, "sets": [{"reps": 10, "weight": 50}]},
            {"exercise_id": 9, "sets": [{"reps": 8, "weight": 30}]}
        ]
    }"""
    exercise_entries = session_data.exercise_entries()
    exercise_ids = [entry.exercise_id for entry in exercise_entries]
    exercises = db.query(Exercise).filter(Exercise.id.in_(exercise_ids)).all()
    exercises_by_id = {exercise.id: exercise for exercise in exercises}
    for exercise_id in exercise_ids:
        exercise = exercises_by_id.get(exercise_id)
        if not exercise or (not exercise.is_default and exercise.user_id != current_user.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exercise not found")

    # create the session
    db_session = WorkoutSession(
        user_id=current_user.id,
        # Keep the first exercise on the legacy column while sets carry their own IDs.
        exercise_id=exercise_entries[0].exercise_id,
        notes=session_data.notes,
    )

    db.add(db_session)
    db.flush()  # Get session ID without committing

    # Persist all sets in the same transaction as their parent session.
    for entry in exercise_entries:
        for idx, set_data in enumerate(entry.sets):
            set_order = set_data.order if set_data.order is not None else idx + 1
            db.add(Set(
                session_id=db_session.id,
                exercise_id=entry.exercise_id,
                reps=set_data.reps,
                weight=set_data.weight,
                order=set_order,
            ))

    # commit everything atomically
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(db_session)

    # fetch sets for response
    for s in db_session.sets:
        db.refresh(s)

    return serialize_session(db_session)


@router.get("/sessions", response_model=List[SessionResponse])
def list_sessions(
    skip: int = 0,
    limit: int = 20,
    db: DbSession = Depends(get_database_session),
    current_user: User = Depends(get_current_user),
):
    """List the authenticated user's sessions, newest first."""
    if skip < 0:
        raise HTTPException(status_code=400, detail="skip must be non-negative")
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100")

    sessions = (
        db.query(WorkoutSession)
        .filter(WorkoutSession.user_id == current_user.id)
        .order_by(WorkoutSession.created_at.desc(), WorkoutSession.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [serialize_session(session) for session in sessions]

@router.get("/sessions/{session_id}",
            response_model=SessionResponse)
def get_single_session(
    session_id: int,
    db: DbSession= Depends(get_database_session),
    current_user: User= Depends(get_current_user)
):
    """Get a specified workout session by ID"""
    session = db.query(WorkoutSession).filter(
        WorkoutSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code= status.HTTP_404_NOT_FOUND,
            detail= "Session not found"
        )

    # Auth check
    if session.user_id != current_user.id:
        raise HTTPException(
            status_code= status.HTTP_403_FORBIDDEN,
            detail= "Not authorized to access this session"
        )
    return serialize_session(session)

@router.delete("/sessions/{session_id}",
               status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: int,
    db: DbSession= Depends(get_database_session),
    current_user: User= Depends(get_current_user)
):
    """Delete a workout session. Sets are cascade-deleted"""
    session = db.query(WorkoutSession).filter(
        WorkoutSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )

    # Auth check 
    if session.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this session"
        )
    
    db.delete(session)
    db.commit()

    return None #FastAPI return 204
