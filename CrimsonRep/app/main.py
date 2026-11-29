import html
import uvicorn
from fastapi import FastAPI, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from CrimsonRep.apis.auth import router as auth_router
from CrimsonRep.apis.exercises import router as exercise_router
from CrimsonRep.apis.sessions import router as session_router
from CrimsonRep.core.dependencies import get_database_session
from CrimsonRep.core.security import get_current_user
from CrimsonRep.models.user import User
from CrimsonRep.models.muscle_group import Exercise, MuscleGroup
from CrimsonRep.models.session import Session as WorkoutSession

app = FastAPI(title="CrimsonRep API")

app.mount("/static", StaticFiles(directory="CrimsonRep/static"), name="static")
templates = Jinja2Templates(directory="CrimsonRep/templates")

app.include_router(auth_router, prefix="/auth")
app.include_router(exercise_router)
app.include_router(session_router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    return RedirectResponse(url="/workout")


# --- UI Routes ---
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html", context={"user": None})


@app.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    return templates.TemplateResponse(request=request, name="signup.html", context={"user": None})


@app.get("/workout", response_class=HTMLResponse)
async def workout_page(request: Request):
    return templates.TemplateResponse(request=request, name="workout.html", context={"user": True})


@app.get("/progress", response_class=HTMLResponse)
async def progress_page(request: Request):
    return templates.TemplateResponse(request=request, name="progress.html", context={"user": True})


@app.post("/auth/logout")
async def logout():
    return RedirectResponse(url="/login", status_code=303)


# --- API Endpoints for Frontend ---
@app.get("/api/exercises/options")
def exercise_options(
    db: Session = Depends(get_database_session),
    current_user: User = Depends(get_current_user)
):
    exercises = db.query(Exercise).filter(
        (Exercise.is_default == True) | (Exercise.user_id == current_user.id)
    ).all()
    options = "".join(
        f'<option value="{e.id}">{html.escape(e.name)} ({html.escape(e.muscle_group.name if e.muscle_group else "No Group")})</option>'
        for e in exercises
    )
    return HTMLResponse(content=options)


@app.get("/api/muscle-groups/options")
def muscle_group_options(
    db: Session = Depends(get_database_session),
    current_user: User = Depends(get_current_user),
):
    groups = db.query(MuscleGroup).order_by(MuscleGroup.name).all()
    options = "".join(
        f'<option value="{html.escape(group.name, quote=True)}">{html.escape(group.name)}</option>'
        for group in groups
    )
    return HTMLResponse(content=options)


@app.get("/api/recent-sessions")
def recent_sessions(
    request: Request,
    db: Session = Depends(get_database_session),
    current_user: User = Depends(get_current_user)
):
    sessions = db.query(WorkoutSession).filter(
        WorkoutSession.user_id == current_user.id
    ).order_by(WorkoutSession.created_at.desc()).limit(5).all()
    return templates.TemplateResponse(request=request, name="partials/recent_sessions.html", context={"sessions": sessions})


@app.get("/api/exercises/{exercise_id}/progress")
def exercise_progress_html(
    request: Request,
    exercise_id: int,
    db: Session = Depends(get_database_session),
    current_user: User = Depends(get_current_user)
):
    from sqlalchemy import text
    from CrimsonRep.schemas.progress import ExerciseProgressResponse, ProgressSet

    exercise = db.query(Exercise).filter(Exercise.id == exercise_id).first()
    if not exercise:
        return HTMLResponse(content='<div class="progress-placeholder"><p>Exercise not found</p></div>', status_code=404)

    if not exercise.is_default and exercise.user_id != current_user.id:
        return HTMLResponse(content='<div class="progress-placeholder"><p>Exercise not found</p></div>', status_code=404)

    sql = text("""
        WITH ranked_sets AS (
            SELECT
                s.id AS session_id,
                s.created_at AS session_date,
                se.reps,
                se.weight,
                se.weight * (1 + se.reps / 30.0) AS e1rm,
                ROW_NUMBER() OVER (ORDER BY s.created_at DESC) AS rn_last,
                ROW_NUMBER() OVER (ORDER BY se.weight * (1 + se.reps / 30.0) DESC, s.created_at DESC) AS rn_best
            FROM sessions s
            JOIN sets se ON se.session_id = s.id
            WHERE se.exercise_id = :exercise_id
              AND s.user_id = :user_id
        )
        SELECT
            MAX(CASE WHEN rn_last = 1 THEN session_id END) AS last_session_id,
            MAX(CASE WHEN rn_last = 1 THEN session_date END) AS last_session_date,
            MAX(CASE WHEN rn_last = 1 THEN reps END) AS last_reps,
            MAX(CASE WHEN rn_last = 1 THEN weight END) AS last_weight,
            MAX(CASE WHEN rn_last = 1 THEN e1rm END) AS last_e1rm,
            MAX(CASE WHEN rn_best = 1 THEN session_id END) AS best_session_id,
            MAX(CASE WHEN rn_best = 1 THEN session_date END) AS best_session_date,
            MAX(CASE WHEN rn_best = 1 THEN reps END) AS best_reps,
            MAX(CASE WHEN rn_best = 1 THEN weight END) AS best_weight,
            MAX(CASE WHEN rn_best = 1 THEN e1rm END) AS best_e1rm
        FROM ranked_sets
    """)

    row = db.execute(sql, {"exercise_id": exercise_id, "user_id": current_user.id}).fetchone()

    if not row or row.last_session_id is None:
        return HTMLResponse(content='<div class="progress-placeholder"><p>No sessions found for this exercise</p></div>')

    last = ProgressSet(
        session_id=row.last_session_id,
        session_date=row.last_session_date,
        reps=row.last_reps,
        weight=row.last_weight,
        e1rm=row.last_e1rm,
    )
    best = ProgressSet(
        session_id=row.best_session_id,
        session_date=row.best_session_date,
        reps=row.best_reps,
        weight=row.best_weight,
        e1rm=row.best_e1rm,
    )

    return templates.TemplateResponse(request=request, name="partials/progress_cards.html", context={"last": last, "best": best})


if __name__ == "__main__":
    uvicorn.run("CrimsonRep.app.main:app", host="0.0.0.0", port=8000, reload=True)
