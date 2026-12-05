# Setup notes

Current state (2026-12-05): the code is published at https://github.com/captain-malik10/omninotary, and the owner's
PostgreSQL 18 (port 7000) is set up, migrated and seeded. The full test suite passes on it (41 tests).

## Database (re)creation on a new machine
```powershell
cd backend
powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1   # prompts for the postgres password
```
It creates role `omninotary` (LOGIN, CREATEDB, random password) and database `omninotary`, enables `btree_gist` in
`omninotary` and `template1`, writes `DB_PASSWORD`, `DB_PORT` and `DB_HOST` into `backend/.env` (never committed), runs `migrate`
and verifies the exclusion constraint and journal triggers.

## Run locally
```powershell
cd backend
.\.venv\Scripts\python.exe manage.py seed_demo          # or: reset_demo --yes --reseed
.\.venv\Scripts\python.exe manage.py runserver          # http://127.0.0.1:8000/api/docs/
cd ..\frontend; npm install; npm run dev                # http://localhost:5173 (demo password Demo@12345)
```

## Tests
```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest        # 41 tests; never use transaction=True (DECISIONS D31)
```

## Reminders
`manage.py send_reminders` runs hourly in production through a systemd timer (`deploy/systemd/`). Locally, use Task Scheduler if needed.

## Remaining owner actions
- Live VPS deployment: follow `docs/DEPLOYMENT.md` (`deploy/scripts/setup_server.sh`).
- Screenshots and the demo recording.

## Notes
- The venv's "Could not find platform independent libraries <prefix>" warning is harmless.
- To recreate the venv: `py -3.13 -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
