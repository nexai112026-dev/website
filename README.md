# NexAi Technologies (`nexaiedu.in`)

Full-stack web platform for **NexAi Technologies** (Chrompet, Chennai) built with **FastAPI**, **SQLAlchemy**, and **PostgreSQL**.

## Key Features

- **Upgraded Startup Landing Page (`/`)**: Modern responsive design showcasing AI product development, college training programs, internships, and course tracks (AI/ML/DL, Embedded Systems, VLSI, Digital Marketing), with all past opening announcements removed.
- **Candidate Enrollment Page (`/enroll`)**: Public registration form storing candidate profiles, program/track preferences, mode, and batch in PostgreSQL with an auto-generated reference ID (`NEX-YYYY-XXXX`).
- **Application Status Tracking (`/track`)**: Candidates can check their application and fee status using their Reference ID + email/phone.
- **Role-Based Staff Portal (`/login`, `/portal`)**:
  - **Admin (`admin`)**: Full control — view all enrollments & analytics KPIs, search/filter, assign counselors, edit fee & payment status, delete records, export CSV (`/admin/export.csv`), manage staff accounts & roles (`/admin/users`), and review the audit log (`/admin/audit`).
  - **Employee (`employee`)**: Scoped workspace — view assigned candidates and claim unassigned leads, update counselling progress (`New` → `Contacted` → `Counselling` → `Enrolled` → `Completed`), and log follow-up notes with next follow-up dates. Blocked from admin controls, user management, exports, and deletion.

## Quick Start (Docker + PostgreSQL)

```bash
cp .env.example .env
docker compose up --build -d
```

Open `http://localhost:8000` (and `/enroll`, `/login`, `/portal`).

## Local Python + PostgreSQL Setup

1. Create a PostgreSQL database (e.g., `nexai_edu`) and optionally run `sql/schema.sql` (tables are also auto-created on app startup).
2. Configure `.env` from `.env.example` with your `DATABASE_URL`:
   ```env
   DATABASE_URL=postgresql+psycopg://nexai:nexai_secret@localhost:5432/nexai_edu
   ```
3. Activate the virtual environment and start the server:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   uvicorn app.main:app --reload --port 8000
   ```

> **Note:** If `DATABASE_URL` is left empty in local development, the app falls back to a local SQLite file (`nexai_dev.db`) so you can preview immediately before connecting PostgreSQL.

## Default Seed Accounts

Configured via `.env` (`SEED_DEFAULT_USERS=true`) — **change passwords immediately after first login**:

- **Admin**: `admin@nexaiedu.in` / `Admin@NexAi2026`
- **Employee**: `counselor@nexaiedu.in` / `Staff@NexAi2026`

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
