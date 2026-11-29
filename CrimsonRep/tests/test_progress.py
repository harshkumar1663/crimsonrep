from fastapi.testclient import TestClient
from fastapi import status
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from CrimsonRep.core.database import Base
from CrimsonRep.models.user import User
from CrimsonRep.models.muscle_group import MuscleGroup, Exercise
from CrimsonRep.models.session import Session as WorkoutSession, Set
from CrimsonRep.app.main import app
from CrimsonRep.apis.auth import get_db


# Create test engine and session
TEST_ENGINE = create_engine(
    "sqlite:////tmp/test_crimson.db",
    connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


def setup_test_data():
    """Seed test database with required data"""
    db = TestingSessionLocal()
    try:
        # Create user
        from CrimsonRep.core.security import get_password_hash
        user = User(email="test@example.com", hashed_password=get_password_hash("password123"))
        db.add(user)
        db.commit()
        db.refresh(user)

        user_id = user.id

        # Create muscle groups
        for name in ["Chest", "Legs", "Back", "Shoulders"]:
            mg = MuscleGroup(name=name)
            db.add(mg)
        db.commit()

        # Create default exercises
        from sqlalchemy import text
        db.execute(text("""
            INSERT INTO exercises (name, muscle_group_id, is_default, user_id, created_at)
            SELECT 'Bench Press', m.id, true, null, datetime('now')
            FROM muscle_groups m WHERE m.name = 'Chest'
        """))
        db.commit()

    finally:
        db.close()


def get_auth_headers():
    """Helper to get auth headers"""
    client = TestClient(app)
    response = client.post("/auth/login", json={"email": "test@example.com", "password": "password123"})
    if response.status_code != 200:
        client.post("/auth/signup", json={"email": "test@example.com", "password": "password123"})
        response = client.post("/auth/login", json={"email": "test@example.com", "password": "password123"})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    setup_test_data()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


def test_progress_returns_last_and_best(client):
    """Test that progress endpoint returns last and best session"""
    headers = get_auth_headers()

    # Create custom exercise
    response = client.post("/exercises/custom", json={"name": "Bench Press", "muscle_group": "Chest"}, headers=headers)
    assert response.status_code == 200, f"Failed to create exercise: {response.json()}"
    exercise_id = response.json()["id"]

    # Create first session (older)
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 5, "weight": 100}]
    }, headers=headers)
    assert response.status_code == 200

    # Create second session (newer, but lower e1RM)
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 8, "weight": 90}]
    }, headers=headers)
    assert response.status_code == 200

    # Get progress
    response = client.get(f"/exercises/{exercise_id}/progress", headers=headers)
    assert response.status_code == 200
    data = response.json()

    # Verify last session (most recent)
    assert data["last"]["weight"] == 90
    assert data["last"]["reps"] == 8

    # Verify best session (highest e1RM: 100×(1+5/30) = 116.7 > 90×(1+8/30) = 114)
    assert data["best"]["weight"] == 100
    assert data["best"]["reps"] == 5


def test_progress_404_on_missing_session(client):
    """Test that progress returns 404 when no sessions"""
    headers = get_auth_headers()

    # Create a custom exercise
    response = client.post("/exercises/custom", json={"name": "Squats", "muscle_group": "Legs"}, headers=headers)
    assert response.status_code == 200
    exercise_id = response.json()["id"]

    response = client.get(f"/exercises/{exercise_id}/progress", headers=headers)
    assert response.status_code == 404


def test_progress_first_session_best_equals_last(client):
    """First ever session: Best should equal last"""

    headers = get_auth_headers()

    response= client.post("/exercises/custom",
                          json={"name":"Deadlift",
                                "muscle_group":"Back"},
                                headers=headers)
    assert response.status_code == 200
    exercise_id= response.json()["id"]

    # create only ONE session  
    response = client.post("/sessions",
                           json={"exercise_id":exercise_id,
                                 "sets":[{"reps":5,"weight":140}]},
                                 headers= headers)
    assert response.status_code == 200

    response = client.get(f"/exercises/{exercise_id}/progress",
                          headers= headers)
    assert response.status_code == 200
    data = response.json()

    # Best and last should be identical
    assert data["last"]["session_id"] == data["best"]["session_id"]
    assert data["last"]["reps"] == data["best"]["reps"]
    assert data["last"]["weight"] == data["best"]["weight"]
    assert data["last"]["e1rm"] == data["best"]["e1rm"]


def test_progress_tie_breaks_by_recency(client):
    """Tie in e1rm: most recent session wins"""

    headers = get_auth_headers()

    response= client.post("/exercises/custom",
                         json={"name":"Overhead Press",
                               "muscle_group":"Shoulders"},
                               headers= headers)
    assert response.status_code == 200
    exercise_id = response.json()["id"]

     # Session 1: 100kg x 5 = 116.67 e1RM
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 5, "weight": 100}]
    }, headers=headers)
    assert response.status_code == 200
    session1_id = response.json()["id"]

    # Session 2: 116.67kg x 1 = 116.67 e1RM (SAME e1RM, but newer)
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 1, "weight": 116.67}]
    }, headers=headers)
    assert response.status_code == 200
    session2_id = response.json()["id"]

    response = client.get(f"/exercises/{exercise_id}/progress", headers=headers)
    assert response.status_code == 200
    data = response.json()

    # Best should be the NEWER session (tie broken by recency)
    assert data["best"]["session_id"] == session2_id
    assert data["best"]["reps"] == 1
    assert abs(data["best"]["weight"] - 116.67) < 0.01

def test_progress_bodyweight_exercise(client):
    """Bodyweight exercise (weight=0): e1RM uses reps only"""
    headers = get_auth_headers()

    response = client.post("/exercises/custom", json={"name": "Pull-ups", "muscle_group": "Back"}, headers=headers)
    assert response.status_code == 200
    exercise_id = response.json()["id"]

    # Bodyweight: weight = 0
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 10, "weight": 0}]
    }, headers=headers)
    assert response.status_code == 200

    # Another bodyweight session with more reps
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 15, "weight": 0}]
    }, headers=headers)
    assert response.status_code == 200

    response = client.get(f"/exercises/{exercise_id}/progress", headers=headers)
    assert response.status_code == 200
    data = response.json()

    # e1RM = weight * (1 + reps/30) = 0 * (1 + reps/30) = 0
    # e1RM = weight * (1 + reps/30) = 0 * (1 + reps/30) = 0
    # But we still track reps for progression
    assert data["last"]["weight"] == 0
    assert data["last"]["reps"] == 15
    assert data["best"]["reps"] == 15  # Higher reps = "better" for bodyweight
    assert data["best"]["weight"] == 0

def test_progress_cross_user_access_denied(client):
    """User A cannot read User B's exercise progress"""
    # Create User A
    client_a = TestClient(app)
    client_a.post("/auth/signup", json={"email": "usera@example.com", "password": "password123"})
    response = client_a.post("/auth/login", json={"email": "usera@example.com", "password": "password123"})
    token_a = response.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Create User B
    client_b = TestClient(app)
    client_b.post("/auth/signup", json={"email": "userb@example.com", "password": "password123"})
    response = client_b.post("/auth/login", json={"email": "userb@example.com", "password": "password123"})
    token_b = response.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates custom exercise
    response = client_a.post("/exercises/custom", json={"name": "Incline Bench", "muscle_group": "Chest"}, headers=headers_a)
    assert response.status_code == 200
    exercise_id = response.json()["id"]

    # User A logs a session
    response = client_a.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 8, "weight": 80}]
    }, headers=headers_a)
    assert response.status_code == 200

    # User B tries to access User A's custom exercise progress
    # Returns 404 to deny access (security through obscurity - don't reveal resource existence)
    response = client_b.get(f"/exercises/{exercise_id}/progress", headers=headers_b)
    assert response.status_code == 404  # Not Found

    # User B tries to access User A's custom exercise directly
    response = client_b.get(f"/exercises/{exercise_id}", headers=headers_b)
    assert response.status_code == 404  # Not Found


def test_progress_default_exercise_shared_access(client):
    """Default exercises are accessible by all users"""
    headers = get_auth_headers()

    # Create a second user
    client2 = TestClient(app)
    client2.post("/auth/signup", json={"email": "user2@example.com", "password": "password123"})
    response = client2.post("/auth/login", json={"email": "user2@example.com", "password": "password123"})
    token2 = response.json()["access_token"]
    headers2 = {"Authorization": f"Bearer {token2}"}

    # Get a default exercise (Bench Press from setup)
    response = client.get("/exercises", headers=headers)
    assert response.status_code == 200
    exercises = response.json()
    bench_press = next(e for e in exercises if e["name"] == "Bench Press")
    exercise_id = bench_press["id"]

    # User 1 logs a session
    response = client.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 5, "weight": 100}]
    }, headers=headers)
    assert response.status_code == 200

    # User 2 logs a session for same default exercise
    response = client2.post("/sessions", json={
        "exercise_id": exercise_id,
        "sets": [{"reps": 8, "weight": 90}]
    }, headers=headers2)
    assert response.status_code == 200

    # Both users can see their OWN progress
    response = client.get(f"/exercises/{exercise_id}/progress", headers=headers)
    assert response.status_code == 200
    data1 = response.json()
    assert data1["last"]["reps"] == 5

    response = client2.get(f"/exercises/{exercise_id}/progress", headers=headers2)
    assert response.status_code == 200
    data2 = response.json()
    assert data2["last"]["reps"] == 8

    # Data is isolated per user
    assert data1["last"]["session_id"] != data2["last"]["session_id"]
    