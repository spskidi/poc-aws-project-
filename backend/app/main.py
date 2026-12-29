"""TicketDesk FastAPI application entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.routers import auth, health, tickets, users

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="TicketDesk",
    description="IT support ticket tracker API backed by MySQL 8.0.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(tickets.public_router, prefix="/api")
app.include_router(tickets.router, prefix="/api")

if FRONTEND_DIR.exists():
    assets_dir = FRONTEND_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    def _page_response(filename: str) -> FileResponse:
        return FileResponse(str(FRONTEND_DIR / filename), media_type="text/html; charset=utf-8")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return _page_response("index.html")

    @app.get("/index.html", include_in_schema=False)
    def serve_index_html() -> FileResponse:
        return _page_response("index.html")

    @app.get("/admin", include_in_schema=False)
    @app.get("/admin.html", include_in_schema=False)
    def serve_admin() -> FileResponse:
        return _page_response("admin.html")

    @app.get("/admin/login", include_in_schema=False)
    def serve_admin_login() -> FileResponse:
        return _page_response("admin-login.html")

    @app.get("/login", include_in_schema=False)
    @app.get("/login.html", include_in_schema=False)
    def redirect_login() -> RedirectResponse:
        return RedirectResponse(url="/admin/login", status_code=303)

    @app.get("/tickets", include_in_schema=False)
    @app.get("/tickets.html", include_in_schema=False)
    def serve_tickets() -> FileResponse:
        return _page_response("tickets.html")

    @app.get("/ticket", include_in_schema=False)
    @app.get("/ticket.html", include_in_schema=False)
    def serve_ticket() -> FileResponse:
        return _page_response("ticket.html")

    @app.get("/users", include_in_schema=False)
    @app.get("/users.html", include_in_schema=False)
    def serve_users() -> FileResponse:
        return _page_response("users.html")
