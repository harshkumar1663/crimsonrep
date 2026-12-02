<img width="1200" height="630" alt="crimsonrep-social-preview" src="https://github.com/user-attachments/assets/b830e568-351f-47c4-a806-1f2efd6c8e2f" />

# CrimsonRep

[![CI](https://github.com/harshkumar1663/crimsonrep/actions/workflows/ci.yml/badge.svg)](https://github.com/harshkumar1663/crimsonrep/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)

**A workout tracker built around the question lifters actually ask: “Was that my best?”**

CrimsonRep is a full-stack portfolio project for logging complete training sessions and comparing recent sets with estimated one-rep-max bests. It pairs a compact crimson Jinja interface with a FastAPI backend, JWT authentication, and PostgreSQL persistence.

## See it in action

**Live app:** [crimsonrep.vercel.app](https://crimsonrep.vercel.app/)

1. Create an account and sign in.
2. Build one workout from multiple exercises and sets, including custom exercises.
3. Open **Progress**, choose an exercise, and compare its latest recorded set with its best estimated 1RM.

The UI is intentionally small. The API and data model carry the core behavior, so the same workout and progress features are available to other clients.

## Engineering highlights

- **A workout is one session.** A session can contain multiple exercises, each with its own ordered sets. The API still accepts the earlier single-exercise request shape.
- **Progress is a query, not a stored guess.** SQL CTEs and window functions rank an exercise’s set history. Estimated 1RM uses the Epley formula, `weight × (1 + reps / 30)`; the **Best** card shows the highest estimate, and **Last** shows a set from the most recent workout.
- **User data is scoped.** Session endpoints return the authenticated user’s records, and custom exercises are only available to their owner. Default exercises are shared.
- **Authentication is explicit.** Signup and login issue JWT access tokens; passwords are hashed with Argon2.
- **Schema changes are versioned.** SQLAlchemy models and Alembic migrations define the relational data layer.
- **CI runs the test suite.** GitHub Actions installs the package and runs `pytest` on Python 3.11 and 3.12 for pushes and pull requests.

**Current scope:** the Epley estimate is load-based. Bodyweight-only sets are recorded, but their estimated 1RM remains 0 kg until a bodyweight-specific scoring method is added.

## Stack

| Area | Tools |
| --- | --- |
| API | FastAPI, Pydantic |
| Data | SQLAlchemy 2, PostgreSQL, Alembic |
| Auth | JWT, Argon2 password hashing |
| Web | Jinja2, HTMX, HTML, CSS, JavaScript |
| Quality | pytest, GitHub Actions |

## Run locally

### Requirements

- Python 3.11 or newer
- PostgreSQL

The default development connection is `postgresql+psycopg2://postgres:password@localhost:5433/gym_tracker` (also set in `alembic.ini`). Create that database, or update both the `DATABASE_URL` environment variable and `sqlalchemy.url` in `alembic.ini` to use your own local connection.

For a local PostgreSQL server using the defaults above:

```bash
createdb -h localhost -p 5433 -U postgres gym_tracker
```

```bash
git clone https://github.com/harshkumar1663/crimsonrep.git
cd crimsonrep
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
```

Set the database and a development secret, then create the schema and starter exercises:

```bash
export DATABASE_URL="postgresql+psycopg2://postgres:password@localhost:5433/gym_tracker"
export SECRET_KEY="replace-this-with-a-local-development-secret"
alembic upgrade head
python -m CrimsonRep.core.seed_data
python -m CrimsonRep.app.main
```

Open [http://localhost:8000](http://localhost:8000) for the app or [http://localhost:8000/docs](http://localhost:8000/docs) for interactive API docs.

### Run with Docker Compose

From the repository root, start the app and its local PostgreSQL database:

```bash
docker compose up --build
```

The app is available at [http://localhost:8000](http://localhost:8000). Compose publishes PostgreSQL on port `5433` and persists its data in a named volume.

### Deploy to Vercel

Vercel runs the FastAPI app as a Python function. The entrypoint is configured in `pyproject.toml`; the Dockerfile is for local containers and is not used by Vercel.

1. Create a free PostgreSQL project on [Neon](https://neon.com/) and copy its pooled connection string.
2. Import this GitHub repository into Vercel. Vercel detects FastAPI from the project configuration.
3. Add `DATABASE_URL` and a strong `SECRET_KEY` to the Vercel project's **Production** environment variables.
4. Before the first deployment, apply the schema and starter exercises to Neon from the repository root. Use the same Neon URL from step 1:

   ```bash
   DATABASE_URL='postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require' alembic upgrade head
   DATABASE_URL='postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require' python -m CrimsonRep.core.seed_data
   ```

5. Deploy from the Vercel dashboard. The app is served at [crimsonrep.vercel.app](https://crimsonrep.vercel.app/).

Vercel's free Hobby plan is for personal, non-commercial use. Neon Free currently includes 1 GB database storage and 100 compute-hours per project each month. Vercel functions are request-driven, so each invocation connects to Neon; use Neon's pooled URL to reduce connection pressure. Apply future Alembic migrations to Neon before deploying schema-dependent code.

## API example

After signing in, send a bearer token with protected requests. A single request can save multiple exercises and their sets:

Use exercise IDs returned by `GET /exercises` or `GET /exercises/my`; IDs vary by database.

```http
POST /sessions
Authorization: Bearer <access-token>
Content-Type: application/json
```

```json
{
  "notes": "Upper body — steady tempo",
  "exercises": [
    {
      "exercise_id": 2,
      "sets": [
        {"reps": 8, "weight": 20},
        {"reps": 8, "weight": 20}
      ]
    },
    {
      "exercise_id": 5,
      "sets": [
        {"reps": 12, "weight": 10}
      ]
    }
  ]
}
```

Other useful routes:

| Method | Route | Purpose |
| --- | --- | --- |
| `POST` | `/auth/signup` | Create an account |
| `POST` | `/auth/login` | Get a JWT access token |
| `POST` | `/exercises/custom` | Create a personal exercise |
| `GET` | `/exercises` | List shared default exercises |
| `GET` | `/exercises/my` | List your personal exercises |
| `POST` | `/sessions` | Log a multi-exercise workout |
| `GET` | `/sessions` | List the current user’s workouts |
| `GET` | `/exercises/{id}/progress` | Compare latest and best set estimates |

## Tests

Run the suite locally with:

```bash
python -m pytest
```

The test suite uses SQLite and covers authentication, exercise progress calculations, tie-breaking, missing history, and user access boundaries. CI runs the same command across Python 3.11 and 3.12.

## Repository map

```text
CrimsonRep/
├── apis/         FastAPI auth, exercise, and session routes
├── app/          App setup and Jinja page routes
├── core/         Settings, database, and security helpers
├── models/       SQLAlchemy entities
├── schemas/      Request and response validation
├── static/       CrimsonRep styles and favicon
├── templates/    Login, workout, progress, and partials
└── tests/        API and progress tests
alembic/          Database migrations
.github/workflows/ci.yml
```
