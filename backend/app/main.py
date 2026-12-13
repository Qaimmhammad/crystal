from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from . import analytics, auth, inbox, site, web
from .database import engine

app = FastAPI(title="Crystal Store Local API")
app.mount("/static", StaticFiles(directory=web.FRONTEND / "static"), name="static")
app.include_router(web.router)
for router in (
    auth.router, site.public, site.admin, inbox.public, inbox.admin, analytics.public, analytics.admin
):
    app.include_router(router)


@app.middleware("http")
async def prevent_admin_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/admin/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(OperationalError)
async def database_unavailable(_request: Request, _error: OperationalError):
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, error: RequestValidationError):
    # Keep submitted passwords and personal details out of error responses.
    details = [
        {key: item[key] for key in ("loc", "msg", "type")}
        for item in error.errors()
    ]
    return JSONResponse({"detail": details}, status_code=422)


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable. Check the local connection settings.",
        ) from None

    return {"status": "ok", "database": "connected"}
