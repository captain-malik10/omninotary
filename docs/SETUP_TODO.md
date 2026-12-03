# Setup TODO (needs a database or owner action)

PostgreSQL was **not** reachable during Part 1 (nothing listening on localhost:5432), so `migrate` has not been run.

## 1. Install PostgreSQL 16+ (Windows)
Download from https://www.postgresql.org/download/windows/ (or `winget install PostgreSQL.PostgreSQL.16`). Remember the `postgres` superuser password.

## 2. Create the role and database (psql as postgres)
```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres
```
```sql
CREATE ROLE omninotary WITH LOGIN PASSWORD 'choose-a-password' CREATEDB;
CREATE DATABASE omninotary OWNER omninotary;
\c omninotary
CREATE EXTENSION IF NOT EXISTS btree_gist;   -- the migration also does this, but it needs superuser rights
\q
```
`CREATEDB` lets pytest create its test database. `btree_gist` must be created by a superuser once, because the
`omninotary` role cannot create extensions; the migration then finds it already present.
The test DB (`test_omninotary`) needs it too. Either grant superuser on dev machines only
(`ALTER ROLE omninotary SUPERUSER;`), or run `CREATE EXTENSION btree_gist;` in `template1` so every new DB inherits it:
```sql
\c template1
CREATE EXTENSION IF NOT EXISTS btree_gist;
```

## 3. Put the password in backend/.env
```
DB_PASSWORD=choose-a-password
```

## 4. Migrate and create the platform admin
```powershell
cd C:\Users\MALIK\Desktop\omninotary\backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser   # becomes role platform_admin, tenant NULL
.\.venv\Scripts\python.exe manage.py runserver
```
Then open http://127.0.0.1:8000/api/docs/ (Swagger) and http://127.0.0.1:8000/admin/.

## 5. Verify the database-level guards (optional, after migrate)
```powershell
.\.venv\Scripts\python.exe manage.py sqlmigrate scheduling 0001 | Select-String EXCLUDE
.\.venv\Scripts\python.exe manage.py dbshell
```
```sql
\d notary_notaryjournalentry      -- should list triggers notary_journal_immutable / notary_journal_no_truncate
\d scheduling_appointment         -- should list appointment_no_notary_overlap (EXCLUDE USING gist)
```

## 6. Recreate the venv on another machine
```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # then set SECRET_KEY and DB_PASSWORD
```

## Notes
- `docs/assignment.pdf` is marked "Confidential developer assessment" and is committed to the local repo. If the repo is
  pushed somewhere public, remove it first (`git rm --cached docs/assignment.pdf` + add to .gitignore).
- The message "Could not find platform independent libraries <prefix>" printed by the venv's python is a harmless
  warning from the Python 3.13 install; recreating the venv or repairing the Python 3.13 install removes it.
