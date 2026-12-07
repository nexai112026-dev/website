from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE,
    create_session_token,
    get_current_user_optional,
    verify_csrf,
    verify_password,
)
from app.config import get_settings
from app.database import get_db
from app.models import User
from app.services import log_audit
from app.templating import render_template

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    if user:
        return RedirectResponse(url="/portal", status_code=303)
    return render_template(request, "login.html", {"error": None, "email": ""})


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    csrf_token: str = Form(default=""),
    email: str = Form(default=""),
    password: str = Form(default=""),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    clean_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == clean_email))

    if not user or not verify_password(password, user.password_hash):
        return render_template(
            request,
            "login.html",
            {"error": "Invalid email or password.", "email": email.strip()},
            status_code=401,
        )

    if not user.is_active:
        return render_template(
            request,
            "login.html",
            {"error": "This staff account has been deactivated. Contact an Administrator.", "email": email.strip()},
            status_code=403,
        )

    user.last_login_at = datetime.now(timezone.utc)
    log_audit(
        db,
        action="STAFF_LOGIN",
        target_type="user",
        target_id=str(user.id),
        details=f"Logged in as {user.role}",
        actor=user,
    )
    db.commit()

    settings = get_settings()
    response = RedirectResponse(url="/portal", status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_token(user),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )
    return response


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(default=""),
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    if user:
        log_audit(
            db,
            action="STAFF_LOGOUT",
            target_type="user",
            target_id=str(user.id),
            details="Staff member signed out",
            actor=user,
        )
        db.commit()
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
