import csv
from decimal import Decimal, InvalidOperation
import io
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import hash_password, require_admin, verify_csrf
from app.database import get_db
from app.models import (
    AuditLog,
    BATCH_OPTIONS,
    COURSE_TRACKS,
    ENROLLMENT_STATUSES,
    LEARNING_MODES,
    PAYMENT_STATUSES,
    PROGRAM_TYPES,
    CandidateEnrollment,
    User,
)
from app.services import log_audit
from app.templating import render_template

router = APIRouter(prefix="/admin")


@router.post("/candidates/{candidate_id}/update")
def admin_update_candidate(
    request: Request,
    candidate_id: int,
    csrf_token: str = Form(default=""),
    program_type: str = Form(...),
    course_track: str = Form(...),
    learning_mode: str = Form(...),
    preferred_batch: str = Form(...),
    status_value: str = Form(..., alias="status"),
    payment_status: str = Form(...),
    fee_amount: str = Form(default="0"),
    amount_paid: str = Form(default="0"),
    assigned_to_id: str = Form(default=""),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    candidate = db.get(CandidateEnrollment, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    if program_type in PROGRAM_TYPES:
        candidate.program_type = program_type
    if course_track in COURSE_TRACKS:
        candidate.course_track = course_track
    if learning_mode in LEARNING_MODES:
        candidate.learning_mode = learning_mode
    if preferred_batch in BATCH_OPTIONS:
        candidate.preferred_batch = preferred_batch
    if status_value in ENROLLMENT_STATUSES:
        candidate.status = status_value
    if payment_status in PAYMENT_STATUSES:
        candidate.payment_status = payment_status

    try:
        candidate.fee_amount = max(Decimal("0.00"), Decimal(fee_amount or "0"))
        candidate.amount_paid = max(Decimal("0.00"), Decimal(amount_paid or "0"))
    except InvalidOperation:
        raise HTTPException(status_code=400, detail="Invalid fee amount format")

    if assigned_to_id.strip():
        assignee = db.get(User, int(assigned_to_id))
        candidate.assigned_to_id = assignee.id if assignee else None
    else:
        candidate.assigned_to_id = None

    log_audit(
        db,
        action="ADMIN_CANDIDATE_UPDATED",
        target_type="enrollment",
        target_id=candidate.enrollment_code,
        details=(
            f"Admin updated: status={candidate.status}, payment={candidate.payment_status}, "
            f"fee={candidate.fee_amount}, paid={candidate.amount_paid}, assigned_to={candidate.assigned_to_id}"
        ),
        actor=user,
    )
    db.commit()
    return RedirectResponse(url=f"/portal/candidates/{candidate_id}?saved=admin", status_code=303)


@router.post("/candidates/{candidate_id}/delete")
def admin_delete_candidate(
    request: Request,
    candidate_id: int,
    csrf_token: str = Form(default=""),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    candidate = db.get(CandidateEnrollment, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    code = candidate.enrollment_code
    name = candidate.full_name
    db.delete(candidate)
    log_audit(
        db,
        action="CANDIDATE_DELETED",
        target_type="enrollment",
        target_id=code,
        details=f"Deleted enrollment record for {name}",
        actor=user,
    )
    db.commit()
    return RedirectResponse(url="/portal", status_code=303)


@router.get("/export.csv")
def export_enrollments_csv(
    status_filter: str = Query(default=""),
    course_filter: str = Query(default=""),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(CandidateEnrollment).options(joinedload(CandidateEnrollment.assigned_to))
    if status_filter in ENROLLMENT_STATUSES:
        stmt = stmt.where(CandidateEnrollment.status == status_filter)
    if course_filter in COURSE_TRACKS:
        stmt = stmt.where(CandidateEnrollment.course_track == course_filter)
    rows = db.scalars(stmt.order_by(CandidateEnrollment.created_at.desc())).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Enrollment Code",
            "Full Name",
            "Email",
            "Phone",
            "College / Organization",
            "Qualification",
            "Graduation Year",
            "City",
            "Program Type",
            "Course Track",
            "Learning Mode",
            "Preferred Batch",
            "Status",
            "Payment Status",
            "Fee Amount",
            "Amount Paid",
            "Assigned To",
            "Created At",
        ]
    )
    for c in rows:
        writer.writerow(
            [
                c.enrollment_code,
                c.full_name,
                c.email,
                c.phone,
                c.college_or_org,
                c.qualification,
                c.graduation_year,
                c.city,
                c.program_type,
                c.course_track,
                c.learning_mode,
                c.preferred_batch,
                c.status,
                c.payment_status,
                str(c.fee_amount),
                str(c.amount_paid),
                c.assigned_to.full_name if c.assigned_to else "Unassigned",
                c.created_at.isoformat() if c.created_at else "",
            ]
        )

    log_audit(
        db,
        action="CSV_EXPORTED",
        target_type="enrollment",
        target_id=f"{len(rows)}_rows",
        details="Admin exported candidate enrollments CSV",
        actor=user,
    )
    db.commit()

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nexai_enrollments.csv"},
    )


@router.get("/users", response_class=HTMLResponse)
def admin_users_page(
    request: Request,
    msg: str = Query(default=""),
    err: str = Query(default=""),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).order_by(User.role.asc(), User.created_at.desc())).all()
    return render_template(
        request,
        "admin_users.html",
        {
            "current_user": user,
            "users": users,
            "msg": msg,
            "err": err,
        },
    )


@router.post("/users/create")
def admin_create_user(
    request: Request,
    csrf_token: str = Form(default=""),
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form(default="employee"),
    department: str = Form(default="Admissions & Training"),
    phone: str = Form(default=""),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    clean_email = email.strip().lower()
    if role not in ("admin", "employee"):
        return RedirectResponse(url="/admin/users?err=Invalid+role", status_code=303)
    if len(password) < 8:
        return RedirectResponse(url="/admin/users?err=Password+must+be+at+least+8+characters", status_code=303)

    existing = db.scalar(select(User).where(User.email == clean_email))
    if existing:
        return RedirectResponse(url="/admin/users?err=Email+already+exists", status_code=303)

    new_user = User(
        full_name=full_name.strip(),
        email=clean_email,
        password_hash=hash_password(password),
        role=role,
        department=department.strip() or "Admissions & Training",
        phone=phone.strip(),
        is_active=True,
    )
    db.add(new_user)
    db.flush()
    log_audit(
        db,
        action="USER_CREATED",
        target_type="user",
        target_id=str(new_user.id),
        details=f"Created {new_user.role} account for {new_user.email}",
        actor=user,
    )
    db.commit()
    return RedirectResponse(url="/admin/users?msg=Staff+account+created", status_code=303)


@router.post("/users/{target_user_id}/toggle")
def admin_toggle_user(
    request: Request,
    target_user_id: int,
    csrf_token: str = Form(default=""),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    if target_user_id == user.id:
        return RedirectResponse(url="/admin/users?err=Cannot+deactivate+your+own+account", status_code=303)
    target = db.get(User, target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.is_active = not target.is_active
    log_audit(
        db,
        action="USER_STATUS_TOGGLED",
        target_type="user",
        target_id=str(target.id),
        details=f"Set is_active={target.is_active} for {target.email}",
        actor=user,
    )
    db.commit()
    return RedirectResponse(url="/admin/users?msg=User+status+updated", status_code=303)


@router.post("/users/{target_user_id}/role")
def admin_change_role(
    request: Request,
    target_user_id: int,
    csrf_token: str = Form(default=""),
    role: str = Form(...),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    if role not in ("admin", "employee"):
        return RedirectResponse(url="/admin/users?err=Invalid+role", status_code=303)
    if target_user_id == user.id and role != "admin":
        return RedirectResponse(url="/admin/users?err=Cannot+demote+your+own+admin+role", status_code=303)
    target = db.get(User, target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.role = role
    log_audit(
        db,
        action="USER_ROLE_CHANGED",
        target_type="user",
        target_id=str(target.id),
        details=f"Changed role to {role} for {target.email}",
        actor=user,
    )
    db.commit()
    return RedirectResponse(url="/admin/users?msg=User+role+updated", status_code=303)


@router.get("/audit", response_class=HTMLResponse)
def admin_audit_page(
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    logs = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(150)).all()
    return render_template(
        request,
        "admin_audit.html",
        {
            "current_user": user,
            "logs": logs,
        },
    )
