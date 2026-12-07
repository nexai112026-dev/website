import re
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import normalize_database_url
from app.database import Base, get_db
from app.main import app
from app.services import seed_initial_users


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_nexai.db"
    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        seed_initial_users(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    test_engine.dispose()


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m, "CSRF token not found in HTML"
    return m.group(1)


def _login(client: TestClient, email: str, password: str):
    login_page = client.get("/login")
    assert login_page.status_code == 200
    csrf = _extract_csrf(login_page.text)
    resp = client.post(
        "/login",
        data={"csrf_token": csrf, "email": email, "password": password},
        follow_redirects=False,
    )
    return resp


def test_postgres_url_normalization():
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql+psycopg://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"


def test_home_page_has_no_opening_statement(client: TestClient):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.text
    assert "NexAi Technologies" in body
    assert "/enroll" in body
    # Verify all old Grand Opening statements are removed
    for forbidden in ["Grand Opening", "13 November 2026", "Opening Date", "You're Invited", "Countdown"]:
        assert forbidden not in body


def test_candidate_enrollment_and_tracking(client: TestClient):
    enroll_get = client.get("/enroll?course=VLSI+Design")
    assert enroll_get.status_code == 200
    assert 'value="VLSI Design" selected' in enroll_get.text
    csrf = _extract_csrf(enroll_get.text)

    # Validation error case
    bad = client.post(
        "/enroll",
        data={
            "csrf_token": csrf,
            "full_name": "A",
            "email": "not-an-email",
            "phone": "123",
            "program_type": "Certification Course",
            "course_track": "VLSI Design",
            "learning_mode": "Classroom (Chrompet)",
            "preferred_batch": "Weekend",
        },
    )
    assert bad.status_code == 400
    assert "valid email" in bad.text

    # Valid submission
    ok = client.post(
        "/enroll",
        data={
            "csrf_token": csrf,
            "full_name": "Karthik Subramanian",
            "email": "karthik@example.com",
            "phone": "+91 9876543210",
            "college_or_org": "MIT Chrompet",
            "qualification": "B.E ECE",
            "graduation_year": "2026",
            "city": "Chennai",
            "program_type": "Student Internship",
            "course_track": "VLSI Design",
            "learning_mode": "Classroom (Chrompet)",
            "preferred_batch": "Weekend",
            "referral_source": "Website",
            "goals_notes": "Looking for RTL & FPGA internship",
        },
        follow_redirects=True,
    )
    assert ok.status_code == 200
    assert "Enrollment Submitted Successfully!" in ok.text
    code_match = re.search(r"(NEX-\d{4}-\d{4})", ok.text)
    assert code_match
    code = code_match.group(1)

    # Track status page
    track = client.get(f"/track?code={code}&contact=karthik@example.com")
    assert track.status_code == 200
    assert "Karthik Subramanian" in track.text
    assert "VLSI Design" in track.text


def test_rbac_employee_vs_admin(client: TestClient):
    # Unauthenticated redirect for HTML
    unauth = client.get("/portal", headers={"accept": "text/html"}, follow_redirects=False)
    assert unauth.status_code == 303
    assert unauth.headers["location"] == "/login"

    # Enroll two candidates
    csrf_pub = _extract_csrf(client.get("/enroll").text)
    r1 = client.post(
        "/enroll",
        data={
            "csrf_token": csrf_pub,
            "full_name": "Candidate One",
            "email": "one@example.com",
            "phone": "9876500001",
            "program_type": "Certification Course",
            "course_track": "AI / ML / Deep Learning",
            "learning_mode": "Online Live",
            "preferred_batch": "Weekday Evening",
        },
        follow_redirects=True,
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/enroll",
        data={
            "csrf_token": csrf_pub,
            "full_name": "Candidate Two",
            "email": "two@example.com",
            "phone": "9876500002",
            "program_type": "Certification Course",
            "course_track": "Embedded System Design",
            "learning_mode": "Classroom (Chrompet)",
            "preferred_batch": "Weekend",
        },
        follow_redirects=True,
    )
    assert r2.status_code == 200

    # Login as Employee
    emp_login = _login(client, "counselor@nexaiedu.in", "Staff@NexAi2026")
    assert emp_login.status_code == 303

    portal = client.get("/portal")
    assert portal.status_code == 200
    assert "Candidate One" in portal.text
    assert "Candidate Two" in portal.text
    assert "Manage Staff" not in portal.text

    # Employee cannot access admin pages
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/audit").status_code == 403
    assert client.get("/admin/export.csv").status_code == 403

    # Employee claims candidate 1, updates status & adds note
    detail = client.get("/portal/candidates/1")
    assert detail.status_code == 200
    csrf_emp = _extract_csrf(detail.text)

    claim = client.post("/portal/candidates/1/claim", data={"csrf_token": csrf_emp}, follow_redirects=True)
    assert claim.status_code == 200
    assert "Contacted" in claim.text

    status_up = client.post(
        "/portal/candidates/1/status",
        data={"csrf_token": csrf_emp, "new_status": "Enrolled"},
        follow_redirects=True,
    )
    assert status_up.status_code == 200
    assert "Enrolled" in status_up.text

    # Employee cannot mark Dropped or delete or admin-update
    drop_try = client.post(
        "/portal/candidates/1/status",
        data={"csrf_token": csrf_emp, "new_status": "Dropped"},
    )
    assert drop_try.status_code == 403
    del_try = client.post("/admin/candidates/1/delete", data={"csrf_token": csrf_emp})
    assert del_try.status_code == 403

    note_resp = client.post(
        "/portal/candidates/1/notes",
        data={"csrf_token": csrf_emp, "note": "Called student, confirmed weekend batch", "next_follow_up_date": "2026-12-10"},
        follow_redirects=True,
    )
    assert note_resp.status_code == 200
    assert "Called student, confirmed weekend batch" in note_resp.text

    # Sign out and login as Admin
    client.post("/logout", data={"csrf_token": csrf_emp})
    adm_login = _login(client, "admin@nexaiedu.in", "Admin@NexAi2026")
    assert adm_login.status_code == 303

    adm_portal = client.get("/portal")
    assert adm_portal.status_code == 200
    assert "Manage Staff" in adm_portal.text
    assert "Fees Collected" in adm_portal.text

    # Admin updates candidate 2 fees & assignment
    adm_detail = client.get("/portal/candidates/2")
    csrf_adm = _extract_csrf(adm_detail.text)
    upd = client.post(
        "/admin/candidates/2/update",
        data={
            "csrf_token": csrf_adm,
            "program_type": "Certification Course",
            "course_track": "Embedded System Design",
            "learning_mode": "Classroom (Chrompet)",
            "preferred_batch": "Weekend",
            "status": "Enrolled",
            "payment_status": "Paid",
            "fee_amount": "15000",
            "amount_paid": "15000",
            "assigned_to_id": "2",
        },
        follow_redirects=True,
    )
    assert upd.status_code == 200
    assert "15000" in upd.text

    # Admin exports CSV
    csv_resp = client.get("/admin/export.csv")
    assert csv_resp.status_code == 200
    assert "Candidate Two" in csv_resp.text

    # Admin creates new employee and checks audit log
    users_page = client.get("/admin/users")
    assert users_page.status_code == 200
    csrf_u = _extract_csrf(users_page.text)
    new_u = client.post(
        "/admin/users/create",
        data={
            "csrf_token": csrf_u,
            "full_name": "Priya Mentor",
            "email": "priya@nexaiedu.in",
            "password": "Password123!",
            "role": "employee",
            "department": "Embedded Labs",
            "phone": "+91 9000000000",
        },
        follow_redirects=True,
    )
    assert new_u.status_code == 200
    assert "priya@nexaiedu.in" in new_u.text

    audit_page = client.get("/admin/audit")
    assert audit_page.status_code == 200
    assert "USER_CREATED" in audit_page.text
    assert "ADMIN_CANDIDATE_UPDATED" in audit_page.text

    # Admin deletes candidate 2
    del_ok = client.post("/admin/candidates/2/delete", data={"csrf_token": csrf_adm}, follow_redirects=True)
    assert del_ok.status_code == 200
    assert "Candidate Two" not in del_ok.text
