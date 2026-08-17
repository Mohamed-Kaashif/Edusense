from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import MetaData
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from pgvector.sqlalchemy import Vector

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False)
    is_active = db.Column(db.Boolean, default=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

class MasterStudent(db.Model):
    __tablename__ = 'master_student'
    usn = db.Column(db.String(20), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    gender = db.Column(db.String(50))
    enrollment_status = db.Column(db.String(50))
    consent_given_at = db.Column(db.DateTime)
    partial_face_covering_policy_flag = db.Column(db.Boolean, default=False)
    profile_image_path = db.Column(db.Text)

    user = db.relationship('User', backref=db.backref('student', uselist=False))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

class MasterFaculty(db.Model):
    __tablename__ = 'master_faculty'
    faculty_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    is_class_teacher = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)

    user = db.relationship('User', backref=db.backref('faculty', uselist=False))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

class StudentProfileSurvey(db.Model):
    __tablename__ = 'student_profile_survey'
    id = db.Column(db.Integer, primary_key=True)
    usn = db.Column(db.String(20), db.ForeignKey('master_student.usn'), unique=True, nullable=False)
    family_income_bracket = db.Column(db.String(100))
    parental_education_level = db.Column(db.String(100))
    scholarship_status = db.Column(db.String(50))
    extra_curricular_participation = db.Column(db.Float)
    sports_participation = db.Column(db.Float)
    study_hours_per_week_self_reported = db.Column(db.Float)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

class ModelVersion(db.Model):
    __tablename__ = 'model_versions'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    embedding_dimensions = db.Column(db.Integer)
    geometry_dimensions = db.Column(db.Integer)
    model_file_hash = db.Column(db.Text)
    notes = db.Column(db.Text)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

class EnrollmentSession(db.Model):
    __tablename__ = 'enrollment_sessions'
    id = db.Column(db.Integer, primary_key=True)
    usn = db.Column(db.String(20), db.ForeignKey('master_student.usn'))
    model_version_id = db.Column(db.Integer, db.ForeignKey('model_versions.id'))
    status = db.Column(db.String(50))
    rejection_reason = db.Column(db.Text)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

class StudentsEncoding(db.Model):
    __tablename__ = 'students_encoding'
    id = db.Column(db.Integer, primary_key=True)
    usn = db.Column(db.String(20), db.ForeignKey('master_student.usn'))
    enrollment_session_id = db.Column(db.Integer, db.ForeignKey('enrollment_sessions.id'))
    model_version_id = db.Column(db.Integer, db.ForeignKey('model_versions.id'))
    embedding = db.Column(Vector(512))
    geometry_features = db.Column(Vector)
    pose_label = db.Column(db.String(50))
    is_representative = db.Column(db.Boolean)
    quality_score = db.Column(db.Float)
    is_active = db.Column(db.Boolean)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
