import os
from dotenv import load_dotenv
load_dotenv()

from datetime import datetime, timedelta
import json
import time
import pandas as pd
import threading
import ast
import random

from flask import Flask, render_template, request, redirect, jsonify, Response, send_from_directory, session, url_for
from werkzeug.security import generate_password_hash, check_password_hash

# Optional (keep if using CV)
import cv2
import numpy as np
import face_recognition

from mobile_camera import get_camera_instance
from core_logic.dropout_risk_model import calculate_dropout_risk
from chatbot.chatbot_engine import get_bot_response

# ---------------- CONFIG ----------------
app = Flask(__name__)
app.secret_key = "supersecretkey"

# NEW DB CONFIG
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'postgresql://postgres:postgres@localhost:5432/postgres')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

from core_logic.db import db, User, MasterStudent, StudentProfileSurvey, EnrollmentSession, ModelVersion, StudentsEncoding, MasterFaculty
db.init_app(app)

DATA_DIR = 'data'
FILE_LOCK = threading.Lock()

# ---------------- HELPER FUNCTIONS ----------------

def get_students_dataframe():
    students = MasterStudent.query.all()
    rows = []
    for s in students:
        survey = StudentProfileSurvey.query.filter_by(usn=s.usn).first()
        email = s.user.email if s.user else ""
        
        family_income = 0.0
        if survey and survey.family_income_bracket:
            try:
                family_income = float(survey.family_income_bracket)
            except ValueError:
                pass
                
        parental_education = survey.parental_education_level if (survey and survey.parental_education_level) else 'Unknown'
        scholarship = 1 if (survey and survey.scholarship_status == 'Yes') else 0
        extra_curricular = int(survey.extra_curricular_participation or 0) if survey else 0
        sports_participation = int(survey.sports_participation or 0) if survey else 0
        study_hours = float(survey.study_hours_per_week_self_reported or 0) if survey else 0
        
        # Calculate attendance from daily CSV files
        attendance_count = 0
        total_days = 0
        
        if os.path.exists(DATA_DIR):
            for file in os.listdir(DATA_DIR):
                if file.startswith("attendance_") and file.endswith(".csv"):
                    total_days += 1
                    try:
                        att_df = pd.read_csv(os.path.join(DATA_DIR, file))
                        if 'student_id' in att_df.columns:
                            match = att_df[att_df['student_id'] == s.usn]
                            if not match.empty and str(match.iloc[0]['status']).strip().lower() == 'present':
                                attendance_count += 1
                    except Exception:
                        pass
                        
        if total_days == 0:
            total_days = 1
            
        row = {
            'student_id': s.usn,
            'name': s.name,
            'email': email,
            'attendance_count': attendance_count,
            'total_days': total_days,
            'age': 20.0,
            'cgpa': 0.0,
            'study_hours_per_week': study_hours,
            'assignments_submitted': 0,
            'projects_completed': 0,
            'past_failures': 0,
            'family_income': family_income,
            'parental_education': parental_education,
            'department': 'Unknown',
            'gender': s.gender or 'Unknown',
            'scholarship': scholarship,
            'sports_participation': sports_participation,
            'extra_curricular': extra_curricular,
            'total_activities': extra_curricular + sports_participation,
        }
        rows.append(row)
        
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=[
            'student_id','name','email',
            'attendance_count','total_days',
            'age','cgpa','study_hours_per_week',
            'assignments_submitted','projects_completed',
            'past_failures','family_income',
            'parental_education','department','gender',
            'scholarship','sports_participation',
            'extra_curricular','total_activities'
        ])
    return df



def get_daily_attendance_df(date_str):
    file = os.path.join(DATA_DIR, f"attendance_{date_str}.csv")
    if os.path.exists(file):
        return pd.read_csv(file)
    return pd.DataFrame(columns=['student_id','name','timestamp','status'])


def log_attendance_entry(student_id, student_name):
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = os.path.join(DATA_DIR, f"attendance_{today}.csv")

    df = get_daily_attendance_df(today)

    if student_id in df['student_id'].values:
        return {"status": "warning", "message": "Already marked"}

    new_entry = pd.DataFrame([{
        "student_id": student_id,
        "name": student_name,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "status": "Present"
    }])

    with FILE_LOCK:
        df = pd.concat([df, new_entry], ignore_index=True)
        df.to_csv(log_file, index=False)

    return {"status": "success"}

# Removed legacy global encodings

# ---------------- ROUTES ----------------

@app.route('/')
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']
        user = User.query.filter_by(email=identifier).first()
        if not user:
            # Try by USN
            student = MasterStudent.query.filter_by(usn=identifier).first()
            if student:
                user = student.user
        
        if user:
            if check_password_hash(user.password_hash, password):
                session['user_email'] = user.email
                session['user_id'] = user.id
                return redirect('/dashboard')
            else:
                return "Wrong password"
        return "User not found"
    return render_template('login.html')



# ---------------- SIGNUP ----------------

@app.route('/signup', methods=['GET','POST'])
def signup():
    if request.method == 'POST':
        role = request.form.get('role', 'student').strip()
        name = request.form.get('full_name', '').strip()
        email = request.form.get('work_email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if not name or not email or not password:
            return "All fields are required"
            
        if password != confirm_password:
            return "Passwords do not match"
            
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return "User with this email already exists"
            
        if role == 'student':
            usn = request.form.get('usn', '').strip()
            if not usn:
                return "USN is required for student accounts"
                
            existing_student = MasterStudent.query.filter_by(usn=usn).first()
            if existing_student:
                return "Student with this USN already exists"
                
            hashed_password = generate_password_hash(password)
            new_user = User(email=email, password_hash=hashed_password, role='student')
            db.session.add(new_user)
            db.session.flush()
            
            new_student = MasterStudent(usn=usn, user_id=new_user.id, name=name, enrollment_status='pending_biometric')
            db.session.add(new_student)
            
            try:
                db.session.commit()
                session['user_email'] = email
                session['user_id'] = new_user.id
                return redirect('/complete_profile')
            except Exception as e:
                db.session.rollback()
                return f"Error creating student account: {str(e)}"
        elif role in ['teacher', 'hod']:
            hashed_password = generate_password_hash(password)
            new_user = User(email=email, password_hash=hashed_password, role=role)
            db.session.add(new_user)
            db.session.flush()
            
            new_faculty = MasterFaculty(user_id=new_user.id, name=name, is_class_teacher=False, is_active=True)
            db.session.add(new_faculty)
            
            try:
                db.session.commit()
                session['user_email'] = email
                session['user_id'] = new_user.id
                return redirect('/dashboard')
            except Exception as e:
                db.session.rollback()
                return f"Error creating account: {str(e)}"
        else:
            return "Invalid role specified"
            
    return render_template('signup.html')



# ---------------- COMPLETE PROFILE ----------------

@app.route('/complete_profile', methods=['GET','POST'])
def complete_profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    user_id = session['user_id']
    user = User.query.get(user_id)
    if user and user.role != 'student':
        return redirect('/dashboard')
        
    student = MasterStudent.query.filter_by(user_id=user_id).first()
    if not student:
        return "Student record not found"
        
    if request.method == 'POST':
        student.gender = request.form.get('gender')
        
        # Create student profile survey
        survey = StudentProfileSurvey.query.filter_by(usn=student.usn).first()
        if not survey:
            survey = StudentProfileSurvey(usn=student.usn)
            db.session.add(survey)
            
        survey.family_income_bracket = request.form.get('family_income')
        survey.parental_education_level = request.form.get('parental_education')
        survey.scholarship_status = 'Yes' if request.form.get('scholarship') == 'Yes' else 'No'
        
        try:
            survey.extra_curricular_participation = float(1 if request.form.get('extra_curricular') == 'Yes' else 0)
            survey.sports_participation = float(1 if request.form.get('sports_participation') == 'Yes' else 0)
            survey.study_hours_per_week_self_reported = float(request.form.get('study_hours_per_week', 0))
        except ValueError:
            pass
            
        profile_image = request.files.get('profile_image')
        if profile_image and profile_image.filename:
            from werkzeug.utils import secure_filename
            import os
            
            ext = os.path.splitext(secure_filename(profile_image.filename))[1]
            if ext.lower() not in ['.png', '.jpg', '.jpeg']:
                return "Invalid image format. Use PNG or JPG."
                
            img_bytes = profile_image.read()
            profile_image.seek(0)
            
            nparr = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is not None:
                from core_logic.enrollment_pipeline import validate_profile_image
                is_valid, err_msg = validate_profile_image(img)
                if not is_valid:
                    return render_template('complete_profile.html', error=f"Profile image validation failed: {err_msg}")
                
                StudentsEncoding.query.filter_by(usn=student.usn, pose_label='uploaded_image').delete()
                
                new_encoding = StudentsEncoding(
                    usn=student.usn,
                    enrollment_session_id=None,
                    model_version_id=None,
                    pose_label='uploaded_image',
                    is_representative=True,
                    quality_score=1.0,
                    is_active=True
                )
                db.session.add(new_encoding)
            
            image_name = f"{student.usn}{ext}"
            image_dir = os.path.join(app.root_path, 'static', 'profile_images')
            os.makedirs(image_dir, exist_ok=True)
            image_path = os.path.join(image_dir, image_name)
            
            profile_image.save(image_path)
            student.profile_image_path = f"/static/profile_images/{image_name}"
        
        try:
            db.session.commit()
            return redirect('/biometric_consent')
        except Exception as e:
            db.session.rollback()
            return f"Error updating profile: {str(e)}"
            
    return render_template('complete_profile.html')



# ---------------- DASHBOARD ----------------

@app.route('/dashboard')
def dashboard():
    if "user_email" not in session:
        return redirect(url_for("login"))

    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user:
        return redirect(url_for("logout"))
        
    if user.role == 'student':
        student = MasterStudent.query.filter_by(user_id=user_id).first()
        if not student:
            return "Student record not found"
        # Check onboarding stages
        if not student.profile_image_path:
            return redirect('/complete_profile')
        if not student.consent_given_at:
            return redirect('/biometric_consent')
        if student.enrollment_status != 'enrolled':
            return redirect('/face_capture')
            
        return render_template(
            'dashboard.html',
            role='student',
            student=student,
            today_date=datetime.now().strftime("%d %b %Y")
        )
        
    # Faculty Dashboard
    total_students = MasterStudent.query.count()
    today = datetime.now().strftime("%Y-%m-%d")
    attendance_df = get_daily_attendance_df(today)
    present = len(attendance_df)
    attendance_percentage = round((present / total_students)*100, 2) if total_students else 0
    
    absent_count = total_students - present
    
    live_feed = []
    if not attendance_df.empty:
        live_feed = attendance_df.to_dict(orient='records')
        live_feed = sorted(live_feed, key=lambda x: x.get('timestamp', ''), reverse=True)
        
    faculty = MasterFaculty.query.filter_by(user_id=user_id).first()

    return render_template(
        'dashboard.html',
        role=user.role,
        faculty=faculty,
        total_students=total_students,
        present_today=present,
        absent_count=absent_count,
        late_count=0,
        attendance_percentage=attendance_percentage,
        today_date=datetime.now().strftime("%d %b %Y"),
        live_feed=live_feed
    )


# ---------------- REPORTS ----------------

@app.route('/reports')
def reports():
    if "user_email" not in session:
        return redirect(url_for("login"))
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or user.role == 'student':
        return "Unauthorized", 403
    try:
        df = get_students_dataframe()

        df = df.loc[:, ~df.columns.duplicated()]

        numeric_cols = [
            'attendance_count','total_days','cgpa',
            'study_hours_per_week','assignments_submitted',
            'projects_completed','past_failures','family_income'
        ]

        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

        df['total_days'] = df['total_days'].replace(0, 1)

        df['attendance_rate'] = df['attendance_count'] / df['total_days']

        result = calculate_dropout_risk(df)

        if isinstance(result, tuple):
            risk_message = result[1].get("message", "") if isinstance(result[1], dict) else str(result[1])
        else:
            risk_message = result.get("message", "")

        if 'risk_score' not in df.columns:
            df['risk_score'] = 0

        df['attendance_percent'] = (df['attendance_rate'] * 100).round(1)
        df['risk_percent'] = (df['risk_score'] * 100).round(1)

        students = df.to_dict(orient='records')

        # ✅ CLEAN NaN / None
        for s in students:
            for k, v in s.items():
                if pd.isna(v):
                    s[k] = 0

        return render_template(
            'reports.html',
            students=students,
            total_students=len(df),
            risk_message=risk_message
        )

    except Exception as e:
        return f"ERROR: {str(e)}"
    
# ---------------- CCTV RECOGNITION ENGINE ----------------

@app.route('/live_camera')
def live_camera():
    if "user_email" not in session:
        return redirect(url_for("login"))
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or user.role == 'student':
        return "Unauthorized", 403
    return render_template('webcam.html')

@app.route('/cctv_feed')
def cctv_feed():
    if "user_email" not in session:
        return "Unauthorized", 403
        
    from core_logic.cctv_pipeline import generate_cctv_mjpeg
    return Response(generate_cctv_mjpeg(app.app_context()), mimetype='multipart/x-mixed-replace; boundary=frame')
# ---------------- ATTENDANCE ----------------

@app.route('/students')
def attendance():
    if "user_email" not in session:
        return redirect(url_for("login"))
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    if not user or user.role == 'student':
        return "Unauthorized", 403

    today = datetime.now().strftime("%Y-%m-%d")
    df = get_daily_attendance_df(today)

    return render_template('students.html',
                           table_html=df.to_html(index=False),
                           today=today)


# ---------------- CHATBOT ----------------

@app.route('/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        query = data.get("message", "")

        # Load data from PostgreSQL
        master_df = get_students_dataframe()

        # Get latest attendance file (you can improve later)
        daily_df = pd.read_csv("data/attendance_2025-12-09.csv")

        response = get_bot_response(query, master_df, daily_df)

        return jsonify({"reply": response})

    except Exception as e:
        return jsonify({"reply": f"Error: {str(e)}"})

@app.route('/api/chatbot', methods=['POST'])
def chatbot_api():
    df = get_students_dataframe()
    today = datetime.now().strftime("%Y-%m-%d")
    attendance_df = get_daily_attendance_df(today)

    data = request.get_json()
    query = data.get('query')

    response = get_bot_response(query, df, attendance_df)

    return jsonify({"response": response})


# ---------------- DOWNLOAD ----------------

@app.route('/download_attendance')
def download_attendance():
    today = datetime.now().strftime("%Y-%m-%d")
    df = get_daily_attendance_df(today)

    file = f"attendance_{today}.csv"
    path = os.path.join(DATA_DIR, file)

    df.to_csv(path, index=False)

    return send_from_directory(DATA_DIR, file, as_attachment=True)

#----------------- Logout ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route('/biometric_consent', methods=['GET', 'POST'])
def biometric_consent():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    if request.method == 'POST':
        user_id = session['user_id']
        student = MasterStudent.query.filter_by(user_id=user_id).first()
        if not student:
            return "Student record not found"
            
        if student.enrollment_status == 'enrolled':
            return "You have already completed biometric enrollment."
            
        if request.form.get('consent'):
            # Check for existing pending session to avoid duplicates
            existing_session = EnrollmentSession.query.filter_by(usn=student.usn, status='pending').first()
            if not existing_session:
                new_session = EnrollmentSession(usn=student.usn, status='pending')
                db.session.add(new_session)
                
            try:
                # Record consent
                student.consent_given_at = datetime.utcnow()
                db.session.commit()
                return redirect('/face_capture')
            except Exception as e:
                db.session.rollback()
                return f"Error creating enrollment session: {str(e)}"
                
        return redirect('/dashboard')
        
    return render_template('biometric_consent.html')

@app.route('/face_capture')
def face_capture():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template('face_capture.html')

@app.route('/api/enrollment/status', methods=['GET'])
def enrollment_status():
    if "user_id" not in session:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    user_id = session['user_id']
    student = MasterStudent.query.filter_by(user_id=user_id).first()
    if not student:
        return jsonify({"status": "error", "message": "Student not found"}), 404
        
    enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).order_by(EnrollmentSession.id.desc()).first()
    if not enroll_session:
        return jsonify({"status": "error", "message": "No active enrollment session"}), 404
        
    from core_logic.enrollment_pipeline import get_active_checkpoint
    from core_logic.db import StudentsEncoding
    
    active_checkpoint = get_active_checkpoint(enroll_session.id)
    
    encodings = StudentsEncoding.query.filter_by(enrollment_session_id=enroll_session.id).all()
    completed_checkpoints = [enc.pose_label.upper() for enc in encodings]
    
    return jsonify({
        "status": "success",
        "current_checkpoint": active_checkpoint,
        "completed_checkpoints": completed_checkpoints,
        "enrollment_session_status": enroll_session.status
    })

@app.route('/api/enrollment/validate_frame', methods=['POST'])
def enrollment_validate_frame():
    if "user_id" not in session:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    user_id = session['user_id']
    student = MasterStudent.query.filter_by(user_id=user_id).first()
    if not student:
        return jsonify({"status": "error", "message": "Student not found"}), 404
        
    enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).order_by(EnrollmentSession.id.desc()).first()
    if not enroll_session or enroll_session.status not in ['pending', 'processing', 'failed']:
        return jsonify({"status": "error", "message": "Invalid session state"}), 400
        
    # Set to processing on first valid frames
    if enroll_session.status != 'processing':
        enroll_session.status = 'processing'
        db.session.commit()
        
    try:
        from core_logic.enrollment_pipeline import validate_and_save_frame
        result = validate_and_save_frame(request, enroll_session)
        return jsonify(result)
    except Exception as e:
        db.session.rollback()
        return jsonify({"status": "error", "message": str(e)}), 200

@app.route('/api/enrollment/retry', methods=['POST'])
def enrollment_retry():
    if "user_id" not in session:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    data = request.get_json() or {}
    failed_pose = data.get('failed_pose')
    
    from core_logic.enrollment_pipeline import reset_stability
    reset_stability()
    
    if failed_pose:
        if failed_pose.startswith('additional_'):
            t_key = failed_pose.replace('additional_', '')
            target_checkpoint = t_key.split('_')[1].upper()
            
            # Operate entirely on temporary workspace
            session['retry_target'] = target_checkpoint
            
            # Clear candidates for this transition group
            candidates = session.get('transition_candidates', {})
            candidates[t_key] = []
            session['transition_candidates'] = candidates
            session.modified = True
    else:
        if 'last_checkpoint' in session:
            del session['last_checkpoint']
        
    return jsonify({"status": "success", "message": "Current checkpoint reset successfully."})

@app.route('/api/enrollment/process', methods=['POST'])
def enrollment_process():
    if "user_id" not in session:
        return jsonify({"status": "error", "message": "Unauthorized"}), 401
        
    user_id = session['user_id']
    student = MasterStudent.query.filter_by(user_id=user_id).first()
    if not student:
        return jsonify({"status": "error", "message": "Student not found"}), 404
        
    enroll_session = EnrollmentSession.query.filter_by(usn=student.usn).order_by(EnrollmentSession.id.desc()).first()
    if not enroll_session or enroll_session.status not in ['pending', 'processing', 'failed']:
        return jsonify({"status": "error", "message": "Invalid session state"}), 400
        
    try:
        from core_logic.enrollment_pipeline import process_capture
        result = process_capture(request, enroll_session)
        return jsonify(result)
    except Exception as e:
        db.session.rollback()
        return jsonify({"status": "error", "message": str(e)}), 200

# ---------------- RUN ----------------

if __name__ == '__main__':
    with app.app_context():
        # Ensure database tables exist safely via migration script
        import subprocess
        try:
            subprocess.run(["python", "scripts/apply_migration.py"], check=True)
            print("Database initialized successfully.")
        except Exception as e:
            print(f"Error initializing database: {e}")
            
    print("Running on http://127.0.0.1:5000/")
    app.run(debug=True)
