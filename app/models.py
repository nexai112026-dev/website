from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


COURSE_TRACKS = [
    "Artificial Intelligence",
    "Machine Learning",
    "AI / ML / Deep Learning",
    "Embedded System Design",
    "VLSI Design",
    "Digital Marketing",
    "AI Product Development",
    "Full-Stack Python & GenAI",
]

PROGRAM_TYPES = [
    "Certification Course",
    "Student Internship",
    "Final Year Project",
    "College Training / FDP",
    "Corporate / Business Program",
]

LEARNING_MODES = [
    "Classroom (Chrompet)",
    "Online Live",
    "Hybrid",
    "On-Campus (College)",
]

BATCH_OPTIONS = [
    "Weekday Morning",
    "Weekday Evening",
    "Weekend",
    "Flexible / Custom",
]

ENROLLMENT_STATUSES = [
    "New",
    "Contacted",
    "Counselling",
    "Enrolled",
    "Completed",
    "Dropped",
]

PAYMENT_STATUSES = [
    "Pending",
    "Partial",
    "Paid",
    "Scholarship",
    "Waived",
]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'employee')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(20), index=True, nullable=False, default="employee")
    department: Mapped[str] = mapped_column(String(80), nullable=False, default="Admissions & Training")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    assigned_candidates: Mapped[list["CandidateEnrollment"]] = relationship(
        "CandidateEnrollment",
        back_populates="assigned_to",
        foreign_keys="CandidateEnrollment.assigned_to_id",
    )


class CandidateEnrollment(Base):
    __tablename__ = "candidate_enrollments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('New', 'Contacted', 'Counselling', 'Enrolled', 'Completed', 'Dropped')",
            name="ck_enrollment_status",
        ),
        CheckConstraint(
            "payment_status IN ('Pending', 'Partial', 'Paid', 'Scholarship', 'Waived')",
            name="ck_enrollment_payment_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enrollment_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    college_or_org: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    qualification: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    graduation_year: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="Chennai")

    program_type: Mapped[str] = mapped_column(String(60), nullable=False)
    course_track: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    learning_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="Classroom (Chrompet)")
    preferred_batch: Mapped[str] = mapped_column(String(40), nullable=False, default="Weekday Morning")
    referral_source: Mapped[str] = mapped_column(String(60), nullable=False, default="Website")
    goals_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="New")
    payment_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending")
    fee_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))

    assigned_to_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    assigned_to: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="assigned_candidates",
        foreign_keys=[assigned_to_id],
    )
    created_by: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[created_by_id],
    )
    notes: Mapped[list["FollowUpNote"]] = relationship(
        "FollowUpNote",
        back_populates="enrollment",
        cascade="all, delete-orphan",
        order_by="FollowUpNote.created_at.desc()",
    )


class FollowUpNote(Base):
    __tablename__ = "follow_up_notes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_enrollments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    author_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    next_follow_up_date: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    enrollment: Mapped["CandidateEnrollment"] = relationship("CandidateEnrollment", back_populates="notes")
    author: Mapped[Optional["User"]] = relationship("User")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    actor_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_email: Mapped[str] = mapped_column(String(160), nullable=False, default="public")
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False, default="candidate")
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False, default=utcnow)
