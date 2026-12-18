import re
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user_optional, verify_csrf
from app.config import get_settings
from app.database import get_db
from app.email_service import EnrollmentEmailPayload, send_enrollment_confirmation_email
from app.models import (
    BATCH_OPTIONS,
    COURSE_TRACKS,
    LEARNING_MODES,
    PROGRAM_TYPES,
    CandidateEnrollment,
    User,
)
from app.services import generate_enrollment_code, log_audit, normalize_phone
from app.templating import render_template

router = APIRouter()


COURSE_CATALOG = {
    "artificial-intelligence": {
        "title": "Artificial Intelligence",
        "subtitle": "Build intelligent applications with modern AI systems.",
        "image": "course-ai.svg",
        "track": "Artificial Intelligence",
        "overview": "Learn the foundations of AI and build practical applications using modern model APIs, generative AI workflows and responsible AI practices.",
        "topics": ["AI foundations and problem solving", "Python for AI applications", "Prompt engineering and LLM APIs", "Generative AI application patterns", "AI agents and workflow automation", "Responsible AI and evaluation", "Deployment with FastAPI", "Industry-oriented AI capstone"],
        "tools": ["Python", "Jupyter", "OpenAI-compatible APIs", "Hugging Face", "FastAPI", "Git"],
    },
    "machine-learning": {
        "title": "Machine Learning",
        "subtitle": "Turn data into predictive models and measurable insights.",
        "image": "course-ml.svg",
        "track": "Machine Learning",
        "overview": "Develop a practical understanding of data preparation, model training, evaluation and deployment using widely adopted machine-learning tools.",
        "topics": ["Python, NumPy and Pandas", "Data cleaning and visualisation", "Supervised learning algorithms", "Unsupervised learning", "Feature engineering and model selection", "Model evaluation and tuning", "Neural network fundamentals", "Predictive analytics capstone"],
        "tools": ["Python", "Pandas", "NumPy", "Scikit-learn", "Matplotlib", "Jupyter"],
    },
    "embedded-systems": {
        "title": "Embedded Systems",
        "subtitle": "Connect software with real-world electronic systems.",
        "image": "course-embedded.svg",
        "track": "Embedded System Design",
        "overview": "Learn embedded programming and hardware interfacing through microcontroller-based lab exercises and connected-device projects.",
        "topics": ["Embedded C programming", "Microcontroller architecture", "GPIO, timers and interrupts", "UART, SPI and I2C protocols", "Sensor and actuator interfacing", "ARM and RTOS fundamentals", "IoT connectivity and telemetry", "Hardware mini-project"],
        "tools": ["Embedded C", "8051", "ARM", "Arduino", "Raspberry Pi", "ESP32"],
    },
    "vlsi-design": {
        "title": "VLSI Design",
        "subtitle": "Explore digital design, RTL verification and semiconductor workflows.",
        "image": "course-vlsi.svg",
        "track": "VLSI Design",
        "overview": "Build a foundation in digital electronics, HDL-based RTL design, simulation, verification and FPGA implementation.",
        "topics": ["Digital design fundamentals", "Verilog HDL coding", "RTL design and simulation", "Testbench development", "SystemVerilog fundamentals", "FPGA implementation", "Timing and physical design concepts", "VLSI capstone project"],
        "tools": ["Verilog", "SystemVerilog", "EDA Playground", "Icarus Verilog", "GTKWave", "FPGA tools"],
    },
    "digital-marketing": {
        "title": "Digital Marketing",
        "subtitle": "Grow brands through data-led digital campaigns.",
        "image": "course-marketing.svg",
        "track": "Digital Marketing",
        "overview": "Plan, launch and measure digital campaigns across search, social and content channels, supported by analytics and modern AI tools.",
        "topics": ["Digital marketing foundations", "Search engine optimisation", "Social media strategy", "Google and Meta advertising", "Content and email marketing", "Landing pages and conversion", "Analytics and reporting", "Live campaign project"],
        "tools": ["Google Analytics", "Google Ads", "Search Console", "Meta Business Suite", "Canva", "AI productivity tools"],
    },
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")




@router.get("/courses/{course_slug}", response_class=HTMLResponse)
def course_detail(
    request: Request,
    course_slug: str,
    user: Optional[User] = Depends(get_current_user_optional),
):
    course = COURSE_CATALOG.get(course_slug)
    if not course:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Course not found")
    return render_template(
        request,
        "course_detail.html",
        {"current_user": user, "course": course, "course_slug": course_slug},
    )


@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
):
    return render_template(request, "index.html", {"current_user": user})


@router.get("/enroll", response_class=HTMLResponse)
def enroll_page(
    request: Request,
    course: str = Query(default=""),
    program: str = Query(default=""),
    user: Optional[User] = Depends(get_current_user_optional),
):
    return render_template(
        request,
        "enroll.html",
        {
            "current_user": user,
            "course_tracks": COURSE_TRACKS,
            "program_types": PROGRAM_TYPES,
            "learning_modes": LEARNING_MODES,
            "batch_options": BATCH_OPTIONS,
            "selected_course": course if course in COURSE_TRACKS else COURSE_TRACKS[0],
            "selected_program": program if program in PROGRAM_TYPES else PROGRAM_TYPES[0],
            "form_data": {},
            "errors": [],
        },
    )


@router.post("/enroll", response_class=HTMLResponse)
def submit_enrollment(
    request: Request,
    background_tasks: BackgroundTasks,
    csrf_token: str = Form(default=""),
    full_name: str = Form(default=""),
    email: str = Form(default=""),
    phone: str = Form(default=""),
    college_or_org: str = Form(default=""),
    qualification: str = Form(default=""),
    graduation_year: str = Form(default=""),
    city: str = Form(default="Chennai"),
    program_type: str = Form(default=PROGRAM_TYPES[0]),
    course_track: str = Form(default=COURSE_TRACKS[0]),
    learning_mode: str = Form(default=LEARNING_MODES[0]),
    preferred_batch: str = Form(default=BATCH_OPTIONS[0]),
    referral_source: str = Form(default="Website"),
    goals_notes: str = Form(default=""),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    verify_csrf(request, csrf_token)

    clean_name = full_name.strip()
    clean_email = email.strip().lower()
    clean_phone = normalize_phone(phone)
    errors: list[str] = []

    if len(clean_name) < 2:
        errors.append("Please enter the candidate's full name (at least 2 characters).")
    if not EMAIL_RE.match(clean_email):
        errors.append("Please enter a valid email address.")
    digits_only = re.sub(r"\D", "", clean_phone)
    if len(digits_only) < 10 or len(digits_only) > 15:
        errors.append("Please enter a valid 10-digit mobile number.")
    if program_type not in PROGRAM_TYPES:
        errors.append("Please select a valid program type.")
    if course_track not in COURSE_TRACKS:
        errors.append("Please select a valid course track.")
    if learning_mode not in LEARNING_MODES:
        errors.append("Please select a valid learning mode.")
    if preferred_batch not in BATCH_OPTIONS:
        errors.append("Please select a valid batch preference.")

    form_data = {
        "full_name": clean_name,
        "email": clean_email,
        "phone": phone.strip(),
        "college_or_org": college_or_org.strip(),
        "qualification": qualification.strip(),
        "graduation_year": graduation_year.strip(),
        "city": city.strip() or "Chennai",
        "program_type": program_type,
        "course_track": course_track,
        "learning_mode": learning_mode,
        "preferred_batch": preferred_batch,
        "referral_source": referral_source.strip() or "Website",
        "goals_notes": goals_notes.strip(),
    }

    if errors:
        return render_template(
            request,
            "enroll.html",
            {
                "current_user": user,
                "course_tracks": COURSE_TRACKS,
                "program_types": PROGRAM_TYPES,
                "learning_modes": LEARNING_MODES,
                "batch_options": BATCH_OPTIONS,
                "selected_course": course_track,
                "selected_program": program_type,
                "form_data": form_data,
                "errors": errors,
            },
            status_code=400,
        )

    code = generate_enrollment_code(db)
    assigned_to_id = user.id if (user and user.role == "employee") else None

    enrollment = CandidateEnrollment(
        enrollment_code=code,
        full_name=clean_name,
        email=clean_email,
        phone=clean_phone,
        college_or_org=form_data["college_or_org"],
        qualification=form_data["qualification"],
        graduation_year=form_data["graduation_year"],
        city=form_data["city"],
        program_type=program_type,
        course_track=course_track,
        learning_mode=learning_mode,
        preferred_batch=preferred_batch,
        referral_source=form_data["referral_source"],
        goals_notes=form_data["goals_notes"],
        status="New",
        payment_status="Pending",
        assigned_to_id=assigned_to_id,
        created_by_id=user.id if user else None,
    )
    db.add(enrollment)
    db.flush()

    log_audit(
        db,
        action="CANDIDATE_ENROLLED",
        target_type="enrollment",
        target_id=enrollment.enrollment_code,
        details=f"{enrollment.full_name} registered for {enrollment.course_track} ({enrollment.program_type})",
        actor=user,
        actor_email=clean_email if not user else user.email,
        actor_role="candidate" if not user else user.role,
    )
    db.commit()

    email_payload = EnrollmentEmailPayload(
        enrollment_code=enrollment.enrollment_code,
        full_name=enrollment.full_name,
        email=enrollment.email,
        phone=enrollment.phone,
        college_or_org=enrollment.college_or_org,
        qualification=enrollment.qualification,
        graduation_year=enrollment.graduation_year,
        city=enrollment.city,
        program_type=enrollment.program_type,
        course_track=enrollment.course_track,
        learning_mode=enrollment.learning_mode,
        preferred_batch=enrollment.preferred_batch,
        goals_notes=enrollment.goals_notes,
        referral_source=enrollment.referral_source,
        status=enrollment.status,
    )
    background_tasks.add_task(send_enrollment_confirmation_email, email_payload)

    return RedirectResponse(url=f"/enroll/success/{enrollment.enrollment_code}", status_code=303)


@router.get("/enroll/success/{enrollment_code}", response_class=HTMLResponse)
def enrollment_success(
    request: Request,
    enrollment_code: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    enrollment = db.scalar(
        select(CandidateEnrollment).where(CandidateEnrollment.enrollment_code == enrollment_code)
    )
    if not enrollment:
        return RedirectResponse(url="/enroll", status_code=303)

    return render_template(
        request,
        "enroll_success.html",
        {
            "current_user": user,
            "enrollment": enrollment,
            "email_enabled": get_settings().email_enabled,
        },
    )


@router.get("/track", response_class=HTMLResponse)
def track_status_page(
    request: Request,
    code: str = Query(default=""),
    contact: str = Query(default=""),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    matched: Optional[CandidateEnrollment] = None
    searched = False
    if code.strip() and contact.strip():
        searched = True
        clean_code = code.strip().upper()
        clean_contact = contact.strip().lower()
        candidate = db.scalar(
            select(CandidateEnrollment).where(CandidateEnrollment.enrollment_code == clean_code)
        )
        if candidate and (
            candidate.email.lower() == clean_contact
            or normalize_phone(candidate.phone).endswith(normalize_phone(clean_contact)[-10:])
        ):
            matched = candidate

    return render_template(
        request,
        "track.html",
        {
            "current_user": user,
            "code": code.strip().upper(),
            "contact": contact.strip(),
            "matched": matched,
            "searched": searched,
        },
    )
