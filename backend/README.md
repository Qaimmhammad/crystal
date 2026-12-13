# Crystal Store local backend

FastAPI and PostgreSQL 18 serve the agreed Version 1 website and dashboard data. This folder contains the backend. The approved HTML preview provides the reference for the browser UI.

## Run on Windows

The existing local database settings are in `.env`. For a fresh checkout, copy `.env.example` to `.env` and set the PostgreSQL credentials. Use `crystal_app` for development and grant the configured database role ownership of `crystal_app` and `crystal_test`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.setup_local
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The setup command adds the approved preview's departments and initial social links to empty tables. When the admin table is empty, it creates a local dashboard account and writes its credentials to `LOCAL-ADMIN.txt`. Both local secret files are gitignored. Open [Swagger](http://127.0.0.1:8000/docs) to explore the API and [health](http://127.0.0.1:8000/health) to check PostgreSQL connectivity.

## Request flow

| Area | Endpoint or action |
|---|---|
| Published site data | GET `/api/public/site`, `/api/public/departments`, `/api/public/social-accounts`, and `/api/public/faq` |
| Submit a question or feedback | POST `/api/public/questions` or `/api/public/feedback`. Send a UUID as `submission_id` and keep it for a retry of the same payload. A successful receipt is HTTP 202. |
| Dashboard session | POST `/api/admin/login` with username and password. The browser keeps the session cookie. Read the token from the login response or GET `/api/admin/session`; send it as `X-CSRF-Token` for subsequent private writes, including logout. |
| Site settings | GET and PUT `/api/admin/site`. The update accepts the editable settings object from the private GET. The public response adds `open_now` and directions from the configured coordinates. |
| Sortable collections | GET and POST the admin departments or social collection. Update a department with PATCH or a social account with PUT. Send all current IDs in order to PUT `/sort-order` under the collection. Toggle visibility or remove an account using its own ID. |
| FAQ review | Read the private question inbox and detail, then PUT `/api/admin/questions/{id}/faq` to publish or update a question and answer. DELETE on that same route withdraws the public entry. |
| Feedback reading | GET `/api/admin/feedback` lists excerpts. PATCH `/api/admin/feedback/{id}/read` returns the full message and marks it read. |
| Site activity | POST `/api/public/analytics/events` with a random `event_id` and `session_id`. GET `/api/admin/analytics` with `today`, `7d`, `30d` or `custom` in `period`. Custom dates are inclusive in Baghdad time. |

For the browser integration, keep the analytics session ID across reloads and replace it after 30 minutes of inactivity. Send a department view after half of the card is visible for one continuous second on a visible tab. Contact actions can dispatch an event without waiting for the response. Render visitor text as text and validate editorial content before publishing a FAQ.

Hours use Baghdad local time, with Monday as weekday 0 and existing date exceptions taking precedence. A closed day uses two null times. Configure confirmed weekly hours, the exact map pin, and approved warranty terms in site settings.

## Integration checks

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The tests migrate a fresh isolated schema per database test inside `crystal_test` and clean up each schema after the test. The production host later needs its own database environment settings and HTTPS with `SECURE_COOKIES=true`.
