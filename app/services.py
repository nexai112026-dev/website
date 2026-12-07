from datetime import datetime, timezone
import re
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import get_settings
from app.models import AuditLog, CandidateEnrollment, User


def generate_enrollment_code(db: Session) -> str:
    """Generate a unique human-friendly code like NEX-2026-0001."""
    year = datetime.now(timezone.utc).year
    prefix = f"NEX-{year}-"
    count = db.scalar(
        select(func.count(CandidateEnrollment.id)).where(
            CandidateEnrollment.enrollment_code.like(f"{prefix}%")
        )
    ) or 0
    seq = count + 1
    while True:
        code = f"{prefix}{seq:04d}"
        exists = db.scalar(
            select(CandidateEnrollment.id).where(CandidateEnrollment.enrollment_code == code)
        )
        if not exists:
            return code
        seq += 1


def normalize_phone(phone: str) -> str:
    cleaned = re.sub(r"[^\d+]", "", (phone or "").strip())
    return cleaned


def log_audit(
    db: Session,
    *,
    action: str,
    target_type: str,
    target_id: str = "",
    details: str = "",
    actor: Optional[User] = None,
    actor_email: str = "public",
    actor_role: str = "candidate",
) -> None:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else actor_email,
        actor_role=actor.role if actor else actor_role,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        details=details,
    )
    db.add(entry)


def seed_initial_users(db: Session) -> None:
    """Seed initial Admin and Employee accounts when configured and missing."""
    settings = get_settings()
    if not settings.SEED_DEFAULT_USERS:
        return

    admin_exists = db.scalar(select(User).where(User.email == settings.ADMIN_EMAIL.lower()))
    if not admin_exists:
        db.add(
            User(
                full_name=settings.ADMIN_NAME,
                email=settings.ADMIN_EMAIL.lower(),
                password_hash=hash_password(settings.ADMIN_PASSWORD),
                role="admin",
                department="Executive & Operations",
                phone="+91 9363705038",
                is_active=True,
            )
        )

    employee_exists = db.scalar(select(User).where(User.email == settings.EMPLOYEE_EMAIL.lower()))
    if not employee_exists:
        db.add(
            User(
                full_name=settings.EMPLOYEE_NAME,
                email=settings.EMPLOYEE_EMAIL.lower(),
                password_hash=hash_password(settings.EMPLOYEE_PASSWORD),
                role="employee",
                department="Admissions & Counselling",
                phone="",
                is_active=True,
            )
        )

    db.commit()
