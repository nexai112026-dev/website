from pathlib import Path
from typing import Any, Optional

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.auth import CSRF_COOKIE_NAME, get_or_create_csrf_token
from app.config import get_settings

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def render_template(
    request: Request,
    template_name: str,
    context: Optional[dict[str, Any]] = None,
    status_code: int = 200,
) -> HTMLResponse:
    """Render a Jinja2 template with CSRF cookie and common app metadata."""
    settings = get_settings()
    csrf_token = get_or_create_csrf_token(request)
    ctx: dict[str, Any] = {
        "request": request,
        "app_name": settings.APP_NAME,
        "csrf_token": csrf_token,
        "is_postgres": settings.is_postgres,
    }
    if context:
        ctx.update(context)

    response = templates.TemplateResponse(request, template_name, ctx, status_code=status_code)
    if request.cookies.get(CSRF_COOKIE_NAME) != csrf_token:
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=csrf_token,
            httponly=True,
            samesite="lax",
            secure=settings.COOKIE_SECURE,
        )
    return response
