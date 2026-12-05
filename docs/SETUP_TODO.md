# Setup TODO (needs owner action)

## 1. Create the database on YOUR PostgreSQL 18 (port 7000) — one command
The password given in the Part 2 instructions was an unreplaced placeholder, so I could not log in as `postgres`.
Run this and type the real postgres password when prompted:
```powershell
cd C:\Users\MALIK\Desktop\omninotary\backend
powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1
```
It will:
- create role `omninotary` (LOGIN, CREATEDB) with a 40-char random password
- create database `omninotary`
- enable `btree_gist` in `omninotary` and `template1`
- write `DB_PASSWORD`, `DB_PORT=7000` and `DB_HOST` into `backend/.env`, which is never committed
- run `migrate`
- verify that `appointment_no_notary_overlap` and the journal triggers exist

## 2. Create a platform admin and run
```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```
Swagger: http://127.0.0.1:8000/api/docs/ · Admin: http://127.0.0.1:8000/admin/

## 3. Run the tests against your server
```powershell
.\.venv\Scripts\python.exe -m pytest
```
pytest-django creates `test_omninotary`, which inherits `btree_gist` from `template1`. Never use `transaction=True` tests; see DECISIONS D31.

## 4. Reminders (cron / Task Scheduler)
```powershell
.\.venv\Scripts\python.exe manage.py send_reminders
```
Schedule it hourly (Windows Task Scheduler, or cron/systemd timer on Ubuntu in Part 3).

## Notes
- A private dev cluster (`initdb` in the Claude session scratchpad, 127.0.0.1:7001) was used for Part 2 migrations and tests.
  It is disposable; it is not your server. You can ignore it.
- The venv's "Could not find platform independent libraries <prefix>" warning is harmless.
- To recreate the venv: `py -3.13 -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

## GitHub (final day)
Pushing to `https://github.com/captain-malik10/omninotary.git` failed with "Repository not found" (repo missing or the
Windows credential manager account has no access; `gh` CLI not installed). Create an **empty** repository with that name
on github.com (no README/licence), then:
```powershell
cd C:\Users\MALIK\Desktop\omninotary
git push -u origin main
```
History is clean (no `docs/assignment.pdf`, no `.env`). CI (.github/workflows/tests.yml) runs on the first push.

## Frontend
```powershell
cd frontend; npm install; npm run dev    # http://localhost:5173, needs the backend on :8000
```
