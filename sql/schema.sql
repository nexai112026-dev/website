-- NexAi Technologies (nexaiedu.in) PostgreSQL Schema
-- Compatible with PostgreSQL 14+

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('admin', 'employee')),
    department VARCHAR(80) NOT NULL DEFAULT 'Admissions & Training',
    phone VARCHAR(30) DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_users_role ON users (role);

CREATE TABLE IF NOT EXISTS candidate_enrollments (
    id SERIAL PRIMARY KEY,
    enrollment_code VARCHAR(32) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL,
    phone VARCHAR(30) NOT NULL,
    college_or_org VARCHAR(160) NOT NULL DEFAULT '',
    qualification VARCHAR(100) NOT NULL DEFAULT '',
    graduation_year VARCHAR(20) NOT NULL DEFAULT '',
    city VARCHAR(80) NOT NULL DEFAULT 'Chennai',
    program_type VARCHAR(60) NOT NULL,
    course_track VARCHAR(100) NOT NULL,
    learning_mode VARCHAR(40) NOT NULL DEFAULT 'Classroom (Chrompet)',
    preferred_batch VARCHAR(40) NOT NULL DEFAULT 'Weekday Morning',
    referral_source VARCHAR(60) NOT NULL DEFAULT 'Website',
    goals_notes TEXT NOT NULL DEFAULT '',
    status VARCHAR(30) NOT NULL DEFAULT 'New'
        CHECK (status IN ('New', 'Contacted', 'Counselling', 'Enrolled', 'Completed', 'Dropped')),
    payment_status VARCHAR(30) NOT NULL DEFAULT 'Pending'
        CHECK (payment_status IN ('Pending', 'Partial', 'Paid', 'Scholarship', 'Waived')),
    fee_amount NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    amount_paid NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    assigned_to_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_enrollments_code ON candidate_enrollments (enrollment_code);
CREATE INDEX IF NOT EXISTS ix_enrollments_email ON candidate_enrollments (email);
CREATE INDEX IF NOT EXISTS ix_enrollments_phone ON candidate_enrollments (phone);
CREATE INDEX IF NOT EXISTS ix_enrollments_status ON candidate_enrollments (status);
CREATE INDEX IF NOT EXISTS ix_enrollments_course ON candidate_enrollments (course_track);
CREATE INDEX IF NOT EXISTS ix_enrollments_assigned ON candidate_enrollments (assigned_to_id);

CREATE TABLE IF NOT EXISTS follow_up_notes (
    id SERIAL PRIMARY KEY,
    enrollment_id INTEGER NOT NULL REFERENCES candidate_enrollments(id) ON DELETE CASCADE,
    author_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    note TEXT NOT NULL,
    next_follow_up_date VARCHAR(20) DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_notes_enrollment ON follow_up_notes (enrollment_id);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_email VARCHAR(160) NOT NULL DEFAULT 'public',
    actor_role VARCHAR(30) NOT NULL DEFAULT 'candidate',
    action VARCHAR(60) NOT NULL,
    target_type VARCHAR(40) NOT NULL,
    target_id VARCHAR(60) NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_logs (created_at DESC);
