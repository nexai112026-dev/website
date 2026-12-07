from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth import require_staff, verify_csrf
from app.database import get_db
from app.models import (
    BATCH_OPTIONS,
    COURSE_TRACKS,
    ENROLLMENT_STATUSES,
    LEARNING_MODES,
    PAYMENT_STATUSES,
    PROGRAM_TYPES,
    CandidateEnrollment,
    FollowUpNote,
    User,
)
from app.services import log_audit
from app.templating import render_template

router = APIRouter()


def _can_employee_access(user: User, candidate: CandidateEnrollment) -> bool:
    if user.role == "admin":
        return True
    return candidate.assigned_to_id == user.id or candidate.assigned_to_id is None


@router.get("/portal", response_class=HTMLResponse)
def portal_dashboard(
    request: Request,
    q: str = Query(default=""),
    status_filter: str = Query(default=""),
    course_filter: str = Query(default=""),
    scope: str = Query(default="all"),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    stmt = select(CandidateEnrollment).options(joinedload(CandidateEnrollment.assigned_to))

    if user.role == "employee":
        if scope == "mine":
            stmt = stmt.where(CandidateEnrollment.assigned_to_id == user.id)
        elif scope == "unassigned":
            stmt = stmt.where(CandidateEnrollment.assigned_to_id.is_(None))
        else:
            stmt = stmt.where(
                or_(
                    CandidateEnrollment.assigned_to_id == user.id,
                    CandidateEnrollment.assigned_to_id.is_(None),
                )
            )
    elif scope == "unassigned":
        stmt = stmt.where(CandidateEnrollment.assigned_to_id.is_(None))

    if q.strip():
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CandidateEnrollment.enrollment_code.ilike(like_q),
                CandidateEnrollment.full_name.ilike(like_q),
                CandidateEnrollment.email.ilike(like_q),
                CandidateEnrollment.phone.ilike(like_q),
                CandidateEnrollment.college_or_org.ilike(like_q),
            )
        )

    if status_filter and status_filter in ENROLLMENT_STATUSES:
        stmt = stmt.where(CandidateEnrollment.status == status_filter)
    if course_filter and course_filter in COURSE_TRACKS:
        stmt = stmt.where(CandidateEnrollment.course_track == course_filter)

    candidates = db.scalars(stmt.order_by(CandidateEnrollment.created_at.desc())).all()

    # Role-scoped KPI metrics
    if user.role == "admin":
        total_count = db.scalar(select(func.count(CandidateEnrollment.id))) or 0
        new_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(CandidateEnrollment.status == "New")
        ) or 0
        enrolled_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(CandidateEnrollment.status == "Enrolled")
        ) or 0
        unassigned_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(CandidateEnrollment.assigned_to_id.is_(None))
        ) or 0
        total_revenue = db.scalar(select(func.coalesce(func.sum(CandidateEnrollment.amount_paid), 0))) or 0
        staff_count = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
        course_breakdown = db.execute(
            select(CandidateEnrollment.course_track, func.count(CandidateEnrollment.id))
            .group_by(CandidateEnrollment.course_track)
            .order_by(func.count(CandidateEnrollment.id).desc())
        ).all()
        staff_members = db.scalars(
            select(User).where(User.is_active.is_(True)).order_by(User.full_name.asc())
        ).all()
    else:
        total_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(CandidateEnrollment.assigned_to_id == user.id)
        ) or 0
        new_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(
                CandidateEnrollment.assigned_to_id == user.id,
                CandidateEnrollment.status.in_(["New", "Contacted", "Counselling"]),
            )
        ) or 0
        enrolled_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(
                CandidateEnrollment.assigned_to_id == user.id,
                CandidateEnrollment.status == "Enrolled",
            )
        ) or 0
        unassigned_count = db.scalar(
            select(func.count(CandidateEnrollment.id)).where(CandidateEnrollment.assigned_to_id.is_(None))
        ) or 0
        total_revenue = None
        staff_count = None
        course_breakdown = []
        staff_members = []

    return render_template(
        request,
        "portal.html",
        {
            "current_user": user,
            "candidates": candidates,
            "q": q,
            "status_filter": status_filter,
            "course_filter": course_filter,
            "scope": scope,
            "statuses": ENROLLMENT_STATUSES,
            "course_tracks": COURSE_TRACKS,
            "staff_members": staff_members,
            "kpis": {
                "total": total_count,
                "new_or_active": new_count,
                "enrolled": enrolled_count,
                "unassigned": unassigned_count,
                "revenue": total_revenue,
                "staff": staff_count,
            },
            "course_breakdown": course_breakdown,
        },
    )


@router.get("/portal/candidates/{candidate_id}", response_class=HTMLResponse)
def candidate_detail(
    request: Request,
    candidate_id: int,
    saved: str = Query(default=""),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    candidate = db.scalar(
        select(CandidateEnrollment)
        .options(
            joinedload(CandidateEnrollment.assigned_to),
            joinedload(CandidateEnrollment.notes).joinedload(FollowUpNote.author),
        )
        .where(CandidateEnrollment.id == candidate_id)
    )
    if not candidate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")

    if not _can_employee_access(user, candidate):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view candidates assigned to you or unassigned leads.",
        )

    staff_members = []
    if user.role == "admin":
        staff_members = db.scalars(
            select(User).where(User.is_active.is_(True)).order_by(User.full_name.asc())
        ).all()

    return render_template(
        request,
        "candidate_detail.html",
        {
            "current_user": user,
            "candidate": candidate,
            "statuses": ENROLLMENT_STATUSES,
            "payment_statuses": PAYMENT_STATUSES,
            "course_tracks": COURSE_TRACKS,
            "program_types": PROGRAM_TYPES,
            "learning_modes": LEARNING_MODES,
            "batch_options": BATCH_OPTIONS,
            "staff_members": staff_members,
            "saved": saved,
        },
    )


@router.post("/portal/candidates/{candidate_id}/claim")
def claim_candidate(
    request: Request,
    candidate_id: int,
    csrf_token: str = Form(default=""),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    candidate = db.get(CandidateEnrollment, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    if candidate.assigned_to_id is not None and user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This candidate is already assigned to a staff member.",
        )

    candidate.assigned_to_id = user.id
    if candidate.status == "New":
        candidate.status = "Contacted"
    log_audit(
        db,
        action="CANDIDATE_CLAIMED",
        target_type="enrollment",
        target_id=candidate.enrollment_code,
        details=f"Assigned to {user.full_name}",
        actor=user,
    )
    db.commit()
    return RedirectResponse(url=f"/portal/candidates/{candidate_id}?saved=claimed", status_code=303)


@router.post("/portal/candidates/{candidate_id}/status")
def update_candidate_status(
    request: Request,
    candidate_id: int,
    csrf_token: str = Form(default=""),
    new_status: str = Form(default="New"),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    candidate = db.get(CandidateEnrollment, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    if not _can_employee_access(user, candidate):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update candidates assigned to you.",
        )

    if new_status not in ENROLLMENT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status value")

    # Employees can move leads through active counselling stages, while Admin has full status control
    if user.role == "employee" and new_status in {"Dropped"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Administrators can mark a candidate as Dropped.",
        )

    old_status = candidate.status
    candidate.status = new_status
    if candidate.assigned_to_id is None and user.role == "employee":
        candidate.assigned_to_id = user.id

    log_audit(
        db,
        action="STATUS_UPDATED",
        target_type="enrollment",
        target_id=candidate.enrollment_code,
        details=f"Status changed from {old_status} to {new_status}",
        actor=user,
    )
    db.commit()
    return RedirectResponse(url=f"/portal/candidates/{candidate_id}?saved=status", status_code=303)


@router.post("/portal/candidates/{candidate_id}/notes")
def add_follow_up_note(
    request: Request,
    candidate_id: int,
    csrf_token: str = Form(default=""),
    note: str = Form(default=""),
    next_follow_up_date: str = Form(default=""),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    verify_csrf(request, csrf_token)
    candidate = db.get(CandidateEnrollment, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    if not _can_employee_access(user, candidate):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only add notes for candidates assigned to you.",
        )

    clean_note = note.strip()
    if clean_note:
        db.add(
            FollowUpNote(
                enrollment_id=candidate.id,
                author_id=user.id,
                note=clean_note,
                next_follow_up_date=next_follow_up_date.strip(),
            )
        )
        log_audit(
            db,
            action="FOLLOW_UP_NOTE_ADDED",
            target_type="enrollment",
            target_id=candidate.enrollment_code,
            details=f"Added follow-up note ({len(clean_note)} chars)",
            actor=user,
        )
        db.commit()

    return RedirectResponse(url=f"/portal/candidates/{candidate_id}?saved=note", status_code=303)
