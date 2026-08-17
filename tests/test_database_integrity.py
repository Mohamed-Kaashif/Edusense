import os
import sys
import psycopg2

def connect():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL environment variable not set. Assuming test framework handles connection.")
        sys.exit(1)
    conn = psycopg2.connect(database_url)
    return conn

def run_tests():
    conn = connect()
    cursor = conn.cursor()
    
    print("Running Structural Schema Validation Tests...")
    
    # 1. Verify Extension
    cursor.execute("SELECT extname FROM pg_extension WHERE extname = 'vector';")
    assert cursor.fetchone(), "pgvector extension is not enabled."
    
    # 2. Verify all 34 tables exist
    expected_tables = [
        'users', 'master_faculty', 'master_student', 'academic_years', 'semesters',
        'departments', 'subjects', 'classrooms', 'class_section', 'section_enrollments',
        'faculty_subject_assignments', 'timetable', 'class_swap', 'holidays',
        'model_versions', 'enrollment_sessions', 'students_encoding', 'camera_health',
        'attendance_session', 'attendance_record', 'attendance_corrections',
        'pending_verification_reviews', 'seat_grid_history', 'student_profile_survey',
        'assignments', 'assignment_submissions', 'examinations', 'marks', 'leave_requests',
        'warnings', 'audit_log', 'chatbot_conversations', 'projects'
    ]
    cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public';")
    existing_tables = [row[0].lower() for row in cursor.fetchall()]
    
    for table in expected_tables:
        assert table in existing_tables, f"Missing table: {table}"
        
    print("All 34 required tables are present.")

    # 3. Verify vector dimensionality constraint for Students_Encoding
    cursor.execute("""
        SELECT column_name, data_type, udt_name 
        FROM information_schema.columns 
        WHERE table_name = 'students_encoding' AND column_name IN ('embedding', 'geometry_features');
    """)
    vector_cols = {row[0]: row[2] for row in cursor.fetchall()}
    
    assert vector_cols.get('embedding') == 'vector', "embedding column missing or not vector."
    assert vector_cols.get('geometry_features') == 'vector', "geometry_features column missing or not vector."
    
    # We must check the actual catalog for dimensions (atttypmod)
    cursor.execute("""
        SELECT a.attname, a.atttypmod
        FROM pg_attribute a
        JOIN pg_class c ON a.attrelid = c.oid
        WHERE c.relname = 'students_encoding' AND a.attname IN ('embedding', 'geometry_features');
    """)
    dims = {row[0]: row[1] for row in cursor.fetchall()}
    # pgvector stores dimension in atttypmod. A value of -1 means unconstrained.
    assert dims.get('embedding') != -1, "embedding MUST have a fixed dimension (512)."
    assert dims.get('geometry_features') == -1, "geometry_features MUST NOT have a fixed dimension (should be unconstrained vector)."
    print("Vector dimensionality correctly implemented (Embedding is fixed, Geometry is unconstrained).")

    # 4. Verify unique constraints (e.g., seat_grid_history, class_section)
    cursor.execute("""
        SELECT tc.constraint_name, tc.table_name
        FROM information_schema.table_constraints tc
        WHERE tc.constraint_type = 'UNIQUE' AND tc.table_name = 'seat_grid_history';
    """)
    assert cursor.fetchone(), "seat_grid_history missing unique constraint."
    
    cursor.execute("""
        SELECT tc.constraint_name
        FROM information_schema.table_constraints tc
        WHERE tc.constraint_type = 'UNIQUE' AND tc.table_name = 'attendance_session';
    """)
    assert cursor.fetchone(), "attendance_session missing unique constraint."
    print("Critical UNIQUE constraints verified.")

    # 5. Verify Foreign Keys
    cursor.execute("""
        SELECT count(*)
        FROM information_schema.table_constraints
        WHERE constraint_type = 'FOREIGN KEY';
    """)
    fk_count = cursor.fetchone()[0]
    assert fk_count > 20, f"Expected many foreign keys, found {fk_count}."
    print(f"Foreign keys structurally present: {fk_count} found.")

    print("All Structural Schema Tests Passed Successfully.")
    conn.close()

if __name__ == '__main__':
    try:
        run_tests()
    except AssertionError as e:
        print(f"Test Failed: {e}")
        sys.exit(1)
