import os
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

import pytest
import io
import cv2
import numpy as np
from unittest.mock import patch, MagicMock
from app import app
from core_logic.db import db, User, MasterStudent, MasterFaculty, StudentProfileSurvey, EnrollmentSession, StudentsEncoding

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
            yield client
            db.session.remove()
            db.drop_all()

# ==================================================
# A. Student Signup Tests
# ==================================================
def test_student_signup_success(client):
    response = client.post('/signup', data={
        'role': 'student',
        'usn': '24AI101',
        'full_name': 'Alice Student',
        'work_email': 'alice@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    }, follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='alice@college.edu').first()
        assert user is not None
        assert user.role == 'student'
        
        student = MasterStudent.query.filter_by(usn='24AI101').first()
        assert student is not None
        assert student.name == 'Alice Student'
        assert student.user_id == user.id

def test_student_signup_duplicate_usn(client):
    # Register first
    client.post('/signup', data={
        'role': 'student',
        'usn': '24AI101',
        'full_name': 'Alice Student',
        'work_email': 'alice@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    # Register duplicate USN
    response = client.post('/signup', data={
        'role': 'student',
        'usn': '24AI101',
        'full_name': 'Bob Student',
        'work_email': 'bob@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    assert b"Student with this USN already exists" in response.data

def test_student_signup_duplicate_email(client):
    client.post('/signup', data={
        'role': 'student',
        'usn': '24AI101',
        'full_name': 'Alice Student',
        'work_email': 'alice@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    response = client.post('/signup', data={
        'role': 'student',
        'usn': '24AI102',
        'full_name': 'Bob Student',
        'work_email': 'alice@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    assert b"User with this email already exists" in response.data

# ==================================================
# B. Faculty Signup Tests
# ==================================================
def test_faculty_signup_success(client):
    response = client.post('/signup', data={
        'role': 'faculty',
        'full_name': 'Professor Xavier',
        'work_email': 'xavier@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    }, follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='xavier@college.edu').first()
        assert user is not None
        assert user.role == 'faculty'
        
        faculty = MasterFaculty.query.filter_by(user_id=user.id).first()
        assert faculty is not None
        assert faculty.name == 'Professor Xavier'
        
        # Verify NO student records created
        assert MasterStudent.query.filter_by(user_id=user.id).first() is None
        assert StudentProfileSurvey.query.count() == 0
        assert EnrollmentSession.query.count() == 0

# ==================================================
# C. Profile Image Validation Tests
# ==================================================
@patch('face_recognition.face_locations')
@patch('face_recognition.face_landmarks')
@patch('cv2.Laplacian')
@patch('core_logic.pose_estimator.LandmarkPoseEstimator.estimate_pose')
def test_validate_profile_image_checks(mock_estimate, mock_laplacian, mock_landmarks, mock_locations):
    from core_logic.enrollment_pipeline import validate_profile_image
    mock_img = np.zeros((300, 300, 3), dtype=np.uint8) + 128
    
    # 1. No face
    mock_locations.return_value = []
    ok, err = validate_profile_image(mock_img)
    assert not ok
    assert "Could not detect a face" in err
    
    # 2. Multiple faces
    mock_locations.return_value = [(10, 50, 110, 10), (20, 80, 120, 20)]
    ok, err = validate_profile_image(mock_img)
    assert not ok
    assert "Multiple faces detected" in err
    
    # 3. Small face
    mock_locations.return_value = [(10, 20, 20, 10)] # height 10 in 300px image (10/300 < 0.15)
    ok, err = validate_profile_image(mock_img)
    assert not ok
    assert "more visible" in err
    
    # 4. Blur check
    mock_locations.return_value = [(10, 110, 110, 10)]
    mock_var = MagicMock()
    mock_var.var.return_value = 10.0 # blurry
    mock_laplacian.return_value = mock_var
    ok, err = validate_profile_image(mock_img)
    assert not ok
    assert "sharper photo" in err
    
    # 5. Correct/Acceptable face (no pose estimation required)
    mock_var.var.return_value = 100.0 # sharp
    ok, err = validate_profile_image(mock_img)
    assert ok

# ==================================================
# D. Transition Candidates Selection Tests
# ==================================================
def test_transition_candidate_selection_logic(client):
    # Seed a session
    with app.app_context():
        u = User(email='std@college.edu', password_hash='x', role='student')
        db.session.add(u)
        db.session.flush()
        s = MasterStudent(usn='24AI202', user_id=u.id, name='Charlie Student', enrollment_status='pending_biometric')
        db.session.add(s)
        db.session.flush()
        es = EnrollmentSession(usn=s.usn, model_version_id=None, status='pending')
        db.session.add(es)
        db.session.commit()
        
        # Add 5 standard poses
        for pose in ['front', 'left', 'right', 'up', 'down']:
            db.session.add(StudentsEncoding(usn=s.usn, enrollment_session_id=es.id, pose_label=pose, is_active=False))
        db.session.commit()
        
        # 1. Test validation failure when there are insufficient candidates in any transition path (e.g. front_left has only 1 candidate)
        insufficient_candidates = {
            "front_left": [{'file_path': 'temp1.jpg', 'quality': 90.0, 'from': 'front', 'to': 'left'}],
            "left_right": [{'file_path': 'temp3.jpg', 'quality': 85.0, 'from': 'left', 'to': 'right'}, {'file_path': 'temp4.jpg', 'quality': 86.0, 'from': 'left', 'to': 'right'}],
            "right_up": [{'file_path': 'temp5.jpg', 'quality': 80.0, 'from': 'right', 'to': 'up'}, {'file_path': 'temp6.jpg', 'quality': 81.0, 'from': 'right', 'to': 'up'}],
            "up_down": [{'file_path': 'temp7.jpg', 'quality': 75.0, 'from': 'up', 'to': 'down'}, {'file_path': 'temp8.jpg', 'quality': 76.0, 'from': 'up', 'to': 'down'}]
        }
        
        with app.test_request_context():
            from flask import session as f_session
            f_session['transition_candidates'] = insufficient_candidates
            
            from core_logic.enrollment_pipeline import process_capture
            res = process_capture(None, es)
            assert res['status'] == 'error'
            assert res['reason'] == 'insufficient_transition_candidates'
            assert res['retry_checkpoint'] == 'LEFT'
            
            # Verify the left checkpoint record was deleted
            left_record = StudentsEncoding.query.filter_by(enrollment_session_id=es.id, pose_label='left').first()
            assert left_record is None
            
        # Re-add 'left' checkpoint for the successful case test
        db.session.add(StudentsEncoding(usn=s.usn, enrollment_session_id=es.id, pose_label='left', is_active=False))
        db.session.commit()
        
        # 2. Test successful case when all transition groups have >= 2 candidates
        sufficient_candidates = {
            "front_left": [
                {'file_path': 'temp1.jpg', 'quality': 90.0, 'from': 'front', 'to': 'left'},
                {'file_path': 'temp2.jpg', 'quality': 95.0, 'from': 'front', 'to': 'left'}
            ],
            "left_right": [
                {'file_path': 'temp3.jpg', 'quality': 85.0, 'from': 'left', 'to': 'right'},
                {'file_path': 'temp4.jpg', 'quality': 86.0, 'from': 'left', 'to': 'right'}
            ],
            "right_up": [
                {'file_path': 'temp5.jpg', 'quality': 80.0, 'from': 'right', 'to': 'up'},
                {'file_path': 'temp6.jpg', 'quality': 81.0, 'from': 'right', 'to': 'up'}
            ],
            "up_down": [
                {'file_path': 'temp7.jpg', 'quality': 75.0, 'from': 'up', 'to': 'down'},
                {'file_path': 'temp8.jpg', 'quality': 76.0, 'from': 'up', 'to': 'down'}
            ]
        }
        
        with app.test_request_context():
            f_session['transition_candidates'] = sufficient_candidates
            
            res = process_capture(None, es)
            assert res['status'] == 'success'
            
            # Verify database has exactly 13 records (5 guided + 8 transition) plus 1 uploaded_image if uploaded
            total_records = StudentsEncoding.query.filter_by(usn=s.usn).count()
            # 5 standard checkpoints (front, left, right, up, down) + 8 transition additional records
            assert total_records == 13
            
            # Verify count of transition pose labels
            assert StudentsEncoding.query.filter_by(usn=s.usn, pose_label='additional_front_left').count() == 2
            assert StudentsEncoding.query.filter_by(usn=s.usn, pose_label='additional_left_right').count() == 2
            assert StudentsEncoding.query.filter_by(usn=s.usn, pose_label='additional_right_up').count() == 2
            assert StudentsEncoding.query.filter_by(usn=s.usn, pose_label='additional_up_down').count() == 2

# ==================================================
# E. Authentication & Redirection Tests
# ==================================================
def test_dashboard_redirects_for_student_vs_faculty(client):
    # 1. Student Onboarding Redirects
    client.post('/signup', data={
        'role': 'student',
        'usn': '24AI303',
        'full_name': 'Daisy Student',
        'work_email': 'daisy@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    # Login student
    client.post('/login', data={'identifier': 'daisy@college.edu', 'password': 'password123'})
    
    # Access dashboard -> should redirect to complete profile
    response = client.get('/dashboard')
    assert response.status_code == 302
    assert '/complete_profile' in response.headers['Location']
    
    # 2. Faculty Dashboard Direct
    client.post('/signup', data={
        'role': 'faculty',
        'full_name': 'Prof Xavier',
        'work_email': 'xavier2@college.edu',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    # Login faculty
    client.post('/login', data={'identifier': 'xavier2@college.edu', 'password': 'password123'})
    
    # Access dashboard -> should return 200 OK directly, no redirections
    response = client.get('/dashboard')
    assert response.status_code == 200
    assert b"Dashboard" in response.data
    # Faculty sees reports but not student
    assert b"Student List" in response.data
