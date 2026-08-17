-- 001_initial_schema.sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL CHECK (role IN ('student','faculty','hod','principal')),
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE Master_Faculty (
    faculty_id SERIAL PRIMARY KEY,
    user_id INT UNIQUE NOT NULL REFERENCES users(id),
    is_class_teacher BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE Master_Student (
    usn VARCHAR(20) PRIMARY KEY,
    user_id INT UNIQUE NOT NULL REFERENCES users(id),
    name VARCHAR(255) NOT NULL,
    gender VARCHAR(50),
    enrollment_status VARCHAR(50) CHECK (enrollment_status IN ('pending_biometric','enrolled','inactive','graduated')),
    consent_given_at TIMESTAMP,
    partial_face_covering_policy_flag BOOLEAN DEFAULT FALSE
);

CREATE TABLE academic_years (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    is_current BOOLEAN DEFAULT FALSE
);
CREATE UNIQUE INDEX idx_academic_years_current ON academic_years (is_current) WHERE is_current = TRUE;

CREATE TABLE semesters (
    id SERIAL PRIMARY KEY,
    academic_year_id INT REFERENCES academic_years(id),
    name VARCHAR(100),
    is_current BOOLEAN DEFAULT FALSE
);
CREATE UNIQUE INDEX idx_semesters_current ON semesters (academic_year_id, is_current) WHERE is_current = TRUE;

CREATE TABLE departments (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(255),
    hod_faculty_id INT REFERENCES Master_Faculty(faculty_id)
);

CREATE TABLE subjects (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(255),
    department_id INT REFERENCES departments(id)
);

CREATE TABLE classrooms (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    camera_name VARCHAR(100),
    cctv_rtsp_url TEXT,
    cctv_resolution VARCHAR(50),
    camera_status VARCHAR(50) CHECK (camera_status IN ('active','inactive','testing')),
    grid_rows INT DEFAULT 3,
    grid_cols INT DEFAULT 3
);

CREATE TABLE Class_Section (
    id SERIAL PRIMARY KEY,
    semester_id INT REFERENCES semesters(id),
    department_id INT REFERENCES departments(id),
    year_of_study INT,
    section_label VARCHAR(10),
    class_teacher_id INT REFERENCES Master_Faculty(faculty_id),
    classroom_id INT REFERENCES classrooms(id),
    UNIQUE(semester_id, department_id, year_of_study, section_label)
);

CREATE TABLE section_enrollments (
    id SERIAL PRIMARY KEY,
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    section_id INT REFERENCES Class_Section(id),
    valid_from DATE,
    valid_to DATE
);
CREATE UNIQUE INDEX idx_section_enrollment_active ON section_enrollments (usn) WHERE valid_to IS NULL;

CREATE TABLE faculty_subject_assignments (
    id SERIAL PRIMARY KEY,
    faculty_id INT REFERENCES Master_Faculty(faculty_id),
    subject_id INT REFERENCES subjects(id),
    section_id INT REFERENCES Class_Section(id),
    semester_id INT REFERENCES semesters(id),
    UNIQUE(faculty_id, subject_id, section_id, semester_id)
);

CREATE TABLE Timetable (
    id SERIAL PRIMARY KEY,
    semester_id INT REFERENCES semesters(id),
    section_id INT REFERENCES Class_Section(id),
    day_of_week INT,
    period_number INT,
    subject_id INT REFERENCES subjects(id),
    faculty_id INT REFERENCES Master_Faculty(faculty_id),
    classroom_id INT REFERENCES classrooms(id),
    UNIQUE(semester_id, section_id, day_of_week, period_number)
);

CREATE TABLE class_swap (
    id SERIAL PRIMARY KEY,
    timetable_id INT REFERENCES Timetable(id),
    swap_date DATE,
    original_faculty_id INT REFERENCES Master_Faculty(faculty_id),
    substitute_faculty_id INT REFERENCES Master_Faculty(faculty_id),
    requested_by INT REFERENCES Master_Faculty(faculty_id),
    approved_by INT REFERENCES Master_Faculty(faculty_id),
    status VARCHAR(50) CHECK (status IN ('requested','approved','rejected','completed')),
    UNIQUE(timetable_id, swap_date)
);

CREATE TABLE holidays (
    id SERIAL PRIMARY KEY,
    date DATE UNIQUE NOT NULL,
    academic_year_id INT REFERENCES academic_years(id),
    affects_attendance BOOLEAN
);

CREATE TABLE model_versions (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    embedding_dimensions INT,
    geometry_dimensions INT,
    model_file_hash TEXT,
    notes TEXT
);

CREATE TABLE enrollment_sessions (
    id SERIAL PRIMARY KEY,
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    model_version_id INT REFERENCES model_versions(id),
    status VARCHAR(50) CHECK (status IN ('pending','processing','completed','failed','rejected')),
    rejection_reason TEXT
);

CREATE TABLE Students_Encoding (
    id SERIAL PRIMARY KEY,
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    enrollment_session_id INT REFERENCES enrollment_sessions(id),
    model_version_id INT REFERENCES model_versions(id),
    embedding vector(512),
    geometry_features vector,
    pose_label VARCHAR(50) CHECK (pose_label IN ('front','left','right','up','down','other','representative','legacy')),
    is_representative BOOLEAN,
    quality_score FLOAT,
    is_active BOOLEAN
);
CREATE INDEX idx_students_encoding_lookup ON Students_Encoding (usn, is_active, model_version_id);

CREATE TABLE camera_health (
    id SERIAL PRIMARY KEY,
    classroom_id INT UNIQUE NOT NULL REFERENCES classrooms(id),
    last_heartbeat TIMESTAMP,
    status VARCHAR(50) CHECK (status IN ('online','offline','degraded')),
    failure_detected_at TIMESTAMP
);
CREATE INDEX idx_camera_health_offline ON camera_health (status) WHERE status != 'online';

CREATE TABLE Attendance_Session (
    id SERIAL PRIMARY KEY,
    timetable_id INT REFERENCES Timetable(id),
    date DATE,
    section_id INT REFERENCES Class_Section(id),
    subject_id INT REFERENCES subjects(id),
    faculty_id INT REFERENCES Master_Faculty(faculty_id),
    substitute_faculty_id INT REFERENCES Master_Faculty(faculty_id),
    classroom_id INT REFERENCES classrooms(id),
    attendance_window_total_minutes INT DEFAULT 10,
    intensive_observation_minutes INT DEFAULT 2,
    status VARCHAR(50) CHECK (status IN ('scheduled','active','finalized','cancelled')),
    UNIQUE(timetable_id, date)
);
CREATE INDEX idx_att_session_date_section ON Attendance_Session (date, section_id);
CREATE INDEX idx_att_session_date_classroom ON Attendance_Session (date, classroom_id);
CREATE INDEX idx_att_session_faculty_date ON Attendance_Session (faculty_id, date);
CREATE INDEX idx_att_session_active ON Attendance_Session (status) WHERE status IN ('scheduled','active');

CREATE TABLE Attendance_Record (
    id SERIAL PRIMARY KEY,
    session_id INT REFERENCES Attendance_Session(id),
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    status VARCHAR(50) CHECK (status IN ('present','absent','pending_verification','unresolved')) DEFAULT 'pending_verification',
    confidence_score FLOAT,
    evidence_frame_count INT,
    is_manual_override BOOLEAN DEFAULT FALSE,
    finalized_at TIMESTAMP,
    UNIQUE(session_id, usn)
);
CREATE INDEX idx_att_record_usn ON Attendance_Record (usn);
CREATE INDEX idx_att_record_session_status ON Attendance_Record (session_id, status);
CREATE INDEX idx_att_record_session ON Attendance_Record (session_id);

CREATE TABLE attendance_corrections (
    id SERIAL PRIMARY KEY,
    record_id INT REFERENCES Attendance_Record(id),
    corrected_by INT REFERENCES users(id),
    old_status VARCHAR(50),
    new_status VARCHAR(50),
    reason TEXT NOT NULL,
    corrected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE pending_verification_reviews (
    id SERIAL PRIMARY KEY,
    session_id INT REFERENCES Attendance_Session(id),
    resolved_usn VARCHAR(20) REFERENCES Master_Student(usn),
    reviewed_by INT REFERENCES users(id),
    face_crops_shown TEXT[],
    candidate_scores JSONB,
    grid_context_shown JSONB,
    resolution_type VARCHAR(50) CHECK (resolution_type IN ('identified','marked_absent','unresolvable'))
);

CREATE TABLE seat_grid_history (
    id SERIAL PRIMARY KEY,
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    classroom_id INT REFERENCES classrooms(id),
    section_id INT REFERENCES Class_Section(id),
    grid_row INT,
    grid_col INT,
    observation_count INT,
    probability FLOAT,
    first_observed_at TIMESTAMP,
    last_observed_at TIMESTAMP,
    UNIQUE(usn, classroom_id, section_id, grid_row, grid_col)
);
CREATE INDEX idx_seat_grid_lookup ON seat_grid_history (usn, classroom_id, section_id);

CREATE TABLE student_profile_survey (
    id SERIAL PRIMARY KEY,
    usn VARCHAR(20) UNIQUE NOT NULL REFERENCES Master_Student(usn),
    family_income_bracket VARCHAR(100),
    parental_education_level VARCHAR(100),
    scholarship_status VARCHAR(50),
    extra_curricular_participation FLOAT,
    sports_participation FLOAT,
    study_hours_per_week_self_reported FLOAT
);

CREATE TABLE assignments (
    id SERIAL PRIMARY KEY,
    faculty_id INT REFERENCES Master_Faculty(faculty_id),
    subject_id INT REFERENCES subjects(id),
    section_id INT REFERENCES Class_Section(id),
    release_date DATE,
    deadline DATE,
    max_marks FLOAT
);

CREATE TABLE assignment_submissions (
    id SERIAL PRIMARY KEY,
    assignment_id INT REFERENCES assignments(id),
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    status VARCHAR(50) CHECK (status IN ('not_submitted','submitted','late_submitted')),
    UNIQUE(assignment_id, usn)
);

CREATE TABLE examinations (
    id SERIAL PRIMARY KEY,
    semester_id INT REFERENCES semesters(id),
    subject_id INT REFERENCES subjects(id),
    section_id INT REFERENCES Class_Section(id),
    scheduled_by INT REFERENCES Master_Faculty(faculty_id),
    max_marks FLOAT,
    pass_threshold FLOAT
);

CREATE TABLE marks (
    id SERIAL PRIMARY KEY,
    examination_id INT REFERENCES examinations(id),
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    entered_by INT REFERENCES Master_Faculty(faculty_id),
    is_published BOOLEAN DEFAULT FALSE,
    score FLOAT,
    UNIQUE(examination_id, usn)
);

CREATE TABLE leave_requests (
    id SERIAL PRIMARY KEY,
    faculty_id INT REFERENCES Master_Faculty(faculty_id),
    approved_by INT REFERENCES Master_Faculty(faculty_id),
    status VARCHAR(50) CHECK (status IN ('pending','approved','rejected'))
);

CREATE TABLE warnings (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id),
    subject_id INT REFERENCES subjects(id),
    session_id INT REFERENCES Attendance_Session(id),
    type VARCHAR(100),
    severity VARCHAR(50) CHECK (severity IN ('info','warning','critical')),
    is_active BOOLEAN,
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    acknowledged_at TIMESTAMP,
    resolved_at TIMESTAMP
);
CREATE INDEX idx_warnings_active ON warnings (user_id, is_active);

CREATE TABLE audit_log (
    id BIGSERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id),
    action VARCHAR(255),
    entity_type VARCHAR(255),
    entity_id TEXT,
    ip_address VARCHAR(50),
    user_agent TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    metadata JSONB
);
CREATE INDEX idx_audit_user_ts ON audit_log (user_id, timestamp);
CREATE INDEX idx_audit_entity ON audit_log (entity_type, entity_id);
CREATE INDEX idx_audit_ts ON audit_log (timestamp);

CREATE TABLE chatbot_conversations (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id),
    messages JSONB
);

CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    usn VARCHAR(20) REFERENCES Master_Student(usn),
    semester_id INT REFERENCES semesters(id),
    status VARCHAR(50) CHECK (status IN ('in_progress','submitted','completed'))
);
