import os
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

import pytest
import io
import numpy as np
from unittest.mock import patch, MagicMock
from app import app
from core_logic.db import db, User, MasterStudent, EnrollmentSession, StudentsEncoding

@pytest.fixture
def client():
    app.config['TESTING'] = True
    
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
            yield client
            db.session.remove()
            db.drop_all()

def test_signup_creates_user_and_student(client):
    response = client.post('/signup', data={
        'usn': '24AI001',
        'full_name': 'Test Student',
        'work_email': 'test@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    }, follow_redirects=True)
    
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        assert user is not None
        assert user.role == 'student'
        
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        assert student is not None
        assert student.name == 'Test Student'
        assert student.usn == '24AI001'

def test_biometric_consent_creates_session(client):
    # Setup user
    client.post('/signup', data={
        'usn': '24AI001',
        'full_name': 'Test Student',
        'work_email': 'test@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    
    # Post consent
    response = client.post('/biometric_consent', data={
        'consent': 'on'
    }, follow_redirects=True)
    
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        
        assert student.consent_given_at is not None
        
        enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).first()
        assert enroll_session is not None
        assert enroll_session.status == 'pending'

@patch('core_logic.enrollment_pipeline.os.path.exists')
@patch('core_logic.enrollment_pipeline.cv2.imread')
@patch('core_logic.enrollment_pipeline.extract_geometry_features_v1')
@patch('core_logic.enrollment_pipeline.ArcFaceEmbedder.get_instance')
def test_enrollment_process_pending_model(mock_embedder_get, mock_geom, mock_imread, mock_exists, client):
    # Mock implementations
    mock_exists.return_value = True
    mock_imread.return_value = np.zeros((112, 112, 3), dtype=np.uint8)
    
    mock_embedder = MagicMock()
    mock_embedder.generate_embedding.return_value = np.random.rand(512).astype(np.float32)
    mock_embedder_get.return_value = mock_embedder
    
    mock_geom.return_value = np.array([0.1, 0.2, 0.3, 0.4, 0.5], dtype=np.float32)
    # Setup user and consent
    client.post('/signup', data={
        'usn': '24AI001',
        'full_name': 'Test Student',
        'work_email': 'test@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    client.post('/biometric_consent', data={'consent': 'on'})
    
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).order_by(EnrollmentSession.id.desc()).first()
        
        # Ensure student has a profile image path
        student.profile_image_path = "fake_profile.jpg"
        db.session.commit()
        
        # Seed 5 mock checkpoints to simulate completed capture steps
        for pose in ['front', 'left', 'right', 'up', 'down']:
            encoding = StudentsEncoding(
                usn=student.usn,
                enrollment_session_id=enroll_session.id,
                model_version_id=enroll_session.model_version_id,
                pose_label=pose,
                is_representative=False,
                quality_score=0.9,
                is_active=False
            )
            db.session.add(encoding)
        db.session.commit()
        
    with client.session_transaction() as sess:
        sess['transition_candidates'] = {
            "front_left": [{'file_path': 'temp1.jpg', 'quality': 90.0, 'from': 'front', 'to': 'left'}, {'file_path': 'temp2.jpg', 'quality': 95.0, 'from': 'front', 'to': 'left'}],
            "left_right": [{'file_path': 'temp3.jpg', 'quality': 85.0, 'from': 'left', 'to': 'right'}, {'file_path': 'temp4.jpg', 'quality': 86.0, 'from': 'left', 'to': 'right'}],
            "right_up": [{'file_path': 'temp5.jpg', 'quality': 80.0, 'from': 'right', 'to': 'up'}, {'file_path': 'temp6.jpg', 'quality': 81.0, 'from': 'right', 'to': 'up'}],
            "up_down": [{'file_path': 'temp7.jpg', 'quality': 75.0, 'from': 'up', 'to': 'down'}, {'file_path': 'temp8.jpg', 'quality': 76.0, 'from': 'up', 'to': 'down'}]
        }
        
    response = client.post('/api/enrollment/process')
    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data['status'] == 'success'
    
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).order_by(EnrollmentSession.id.desc()).first()
        
        # Check that session completes and student is enrolled
        assert enroll_session.status == 'completed'
        assert student.enrollment_status == 'enrolled'
        
        # Verify 14 biometric records were created
        records = StudentsEncoding.query.filter_by(usn=student.usn).all()
        assert len(records) == 14
        
        for r in records:
            assert r.is_active is True
            assert r.embedding is not None
            assert len(r.embedding) == 512
            assert r.geometry_features is not None
            assert len(r.geometry_features) == 5

def test_profile_image_upload(client):
    # Setup user
    client.post('/signup', data={
        'usn': '24AI001',
        'full_name': 'Test Student',
        'work_email': 'test@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    
    # Upload profile picture
    data = {
        'profile_image': (io.BytesIO(b"fake image data"), 'avatar.jpg'),
        'gender': 'Male',
        'family_income': '100000',
        'parental_education': 'Bachelors'
    }
    
    response = client.post('/complete_profile', data=data, content_type='multipart/form-data', follow_redirects=True)
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        assert student.profile_image_path is not None
        assert student.profile_image_path.endswith('.jpg')
        assert student.usn in student.profile_image_path

def test_duplicate_enrollment_prevention(client):
    # Setup user
    client.post('/signup', data={
        'usn': '24AI001',
        'full_name': 'Test Student',
        'work_email': 'test@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        student.enrollment_status = 'enrolled'
        db.session.commit()
        
    # Post consent should fail or return already enrolled message
    response = client.post('/biometric_consent', data={
        'consent': 'on'
    }, follow_redirects=True)
    
    assert b"already completed biometric enrollment" in response.data

from core_logic.db import MasterFaculty

def test_teacher_signup(client):
    response = client.post('/signup', data={
        'role': 'teacher',
        'full_name': 'Test Teacher',
        'work_email': 'teacher@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    }, follow_redirects=True)
    
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='teacher@example.com').first()
        assert user is not None
        assert user.role == 'teacher'
        
        faculty = MasterFaculty.query.filter_by(user_id=user.id).first()
        assert faculty is not None
        assert faculty.name == 'Test Teacher'
        
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        assert student is None

def test_hod_signup(client):
    response = client.post('/signup', data={
        'role': 'hod',
        'full_name': 'Test HOD',
        'work_email': 'hod@example.com',
        'password': 'password123',
        'confirm_password': 'password123'
    }, follow_redirects=True)
    
    assert response.status_code == 200
    
    with app.app_context():
        user = User.query.filter_by(email='hod@example.com').first()
        assert user is not None
        assert user.role == 'hod'
        
        faculty = MasterFaculty.query.filter_by(user_id=user.id).first()
        assert faculty is not None
        assert faculty.name == 'Test HOD'
        
        student = MasterStudent.query.filter_by(user_id=user.id).first()
        assert student is None
