# RedTeam Lab

The existing frontend is in `frontend/`. The FastAPI backend is in `backend/`.

## Backend Setup

Requirements: Python 3.10+ (tested on Python 3.14) and a PostgreSQL database (Neon Postgres configured via `.env`).

From the project root, create/activate the virtual environment, install dependencies, and copy the example environment file:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure `backend/.env`:
- `CORS_ORIGINS`: comma-separated allowed frontend origins (defaults to `http://localhost:5173,http://127.0.0.1:5173`).
- `DATABASE_URL`: pooled PostgreSQL connection string for application runtime.
- `DATABASE_URL_UNPOOLED`: direct (non-pooled) PostgreSQL connection string used by Alembic migrations.
- `ENABLE_DEMO_RESET`: defaults to `false`.

## Run Database Migrations & Seed

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m app.db.seed
```

The seed script is idempotent and safely skips existing records (3 models, 3 prompt versions `v1`–`v3`, 40 test cases, 3 test sets, default settings, 3 baseline historical runs, and 120 case results).

## Run the Backend Locally

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- API base URL: `http://127.0.0.1:8000`
- Swagger docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health`
- Database readiness check: `http://127.0.0.1:8000/health/db`
- Guarded demo reset: `POST http://127.0.0.1:8000/api/v1/admin/reset` (returns `403` unless `ENABLE_DEMO_RESET=true`)

## Run Tests

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## CLI Evaluation Runner

Run evaluations from the terminal and enforce a quality gate threshold:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli eval --prompt v3 --model gpt-4.1 --threshold 80
```

## Docker Compose (Full Stack + PostgreSQL)

```powershell
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`

## Deployment (Vercel + Railway)

1. **Backend & PostgreSQL (Railway)**: Deploy `backend/` with managed PostgreSQL, set `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, and `CORS_ORIGINS` (your Vercel URL).
2. **Frontend (Vercel)**: Deploy `frontend/` and set `VITE_API_BASE_URL` to your Railway backend URL.
