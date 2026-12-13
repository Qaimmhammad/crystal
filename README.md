# Crystal Web

The connected Version 1 website and dashboard run from one FastAPI service. PostgreSQL provides the published website data and private administration.

| Folder | Purpose |
|---|---|
| `backend/` | FastAPI, database models, migrations and integration tests. |
| `frontend/` | Jinja templates, the Version 1 styles, browser scripts and local media. |

## Run locally

From `backend` in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

The current workspace uses the same local `crystal_app` database and dashboard account as the standalone backend. For a fresh local database, configure the connection in `backend/.env` and run `python -m app.setup_local` with the project's interpreter after migrations.

- [Public website](http://127.0.0.1:8001/)
- [Dashboard sign-in](http://127.0.0.1:8001/admin)
- [API contract](http://127.0.0.1:8001/docs)

Development dashboard credentials are in `backend/LOCAL-ADMIN.txt`. Database credentials and dashboard credentials are excluded from version control. The map pin comes from the شارع ٤٠ listing that matches the store phone number. Confirm the pin, official warranty copy and weekly hours for launch. The dashboard updates those values in the database.

## Run with Docker (server)

Three services: `db` (PostgreSQL 18), `backend` (FastAPI, runs migrations and creates the dashboard admin on start) and `crystal-web` (nginx: serves `/static`, forwards the rest to the backend). The public domain is served by eatro's nginx container over the shared `crystal_edge` network; `crystal-web` also listens on `127.0.0.1:${CRYSTAL_PORT}` for local checks.

```sh
cd /var/www/crystal
cp .env.example .env        # set DB_PASSWORD, ADMIN_USERNAME, ADMIN_PASSWORD
docker compose up -d --build
```

The dashboard account comes from `ADMIN_USERNAME` / `ADMIN_PASSWORD`. Change `ADMIN_PASSWORD` and run `docker compose up -d` to reset the password, which also signs out that admin's sessions. The host nginx site and server steps are in [deploy/README.md](deploy/README.md).
