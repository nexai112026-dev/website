from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routes import admin, auth_routes, portal, public
from app.services import seed_initial_users
from app.templating import render_template

logger = logging.getLogger("nexai")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if not settings.is_postgres:
        logger.warning(
            "DATABASE_URL is not configured for PostgreSQL; running with local SQLite fallback (%s). "
            "Set DATABASE_URL=postgresql+psycopg://... in .env for PostgreSQL.",
            settings.resolved_database_url,
        )
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_initial_users(db)
    yield


app = FastAPI(title="NexAi Technologies", lifespan=lifespan)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(public.router)
app.include_router(auth_routes.router)
app.include_router(portal.router)
app.include_router(admin.router)


@app.get("/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "database": "postgresql" if settings.is_postgres else "sqlite_dev_fallback",
    }


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    accept = request.headers.get("accept", "")
    if exc.status_code == 401 and "text/html" in accept:
        return RedirectResponse(url="/login", status_code=303)
    if "text/html" in accept:
        return render_template(
            request,
            "error.html",
            {"status_code": exc.status_code, "detail": exc.detail},
            status_code=exc.status_code,
        )
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
