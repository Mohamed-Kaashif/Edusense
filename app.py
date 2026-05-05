import os
from datetime import datetime, timedelta
import json
import time
import pandas as pd
import threading
import ast
import random

from chatbot.chatbot_engine import get_bot_response

from flask import Flask, render_template, request, redirect, jsonify, Response, send_from_directory, session,redirect, url_for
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

DATA_DIR = 'data'
MASTER_FILE = os.path.join(DATA_DIR, 'students_master.csv')

FILE_LOCK = threading.Lock()

# ---------------- HELPER FUNCTIONS ----------------

def load_master_data():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)

    if not os.path.exists(MASTER_FILE):
        df = pd.DataFrame(columns=[
            'student_id','name','email','password',
            'attendance_count','total_days',
            'age','cgpa','study_hours_per_week',
            'assignments_submitted','projects_completed',
            'past_failures','family_income',
            'parental_education','department','gender',
            'scholarship','sports_participation',
            'extra_curricular','total_activities'
        ])
        df.to_csv(MASTER_FILE, index=False)
    else:
        df = pd.read_csv(MASTER_FILE)

    # Ensure required cols exist
    for col in ['email','password']:
        if col not in df.columns:
            df[col] = ''
    # REMOVE DUPLICATE COLUMNS
    df = df.loc[:, ~df.columns.duplicated()]

# FILL MISSING VALUES (VERY IMPORTANT FOR ML)
    df.fillna({
        'age': 20,
        'cgpa': 0,
        'study_hours_per_week': 0,
        'assignments_submitted': 0,
        'projects_completed': 0,
        'past_failures': 0,
        'family_income': 0,
        'parental_education': 'Unknown',
        'department': 'Unknown',
        'gender': 'Unknown',
        'scholarship': 0,
        'sports_participation': 0,
        'extra_curricular': 0,
        'total_activities': 0,
        'attendance_count': 0,
        'total_days': 1
    }, inplace=True)
    print(df.head())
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

known_encodings = []
known_names = []
known_ids = []

def load_known_faces():
    global known_encodings, known_names, known_ids

    df = load_master_data()

    if 'face_encoding' not in df.columns:
        print("⚠️ No face encodings found")
        return

    known_encodings = []
    known_names = []
    known_ids = []

    for _, row in df.iterrows():
        if pd.isna(row.get('face_encoding')):
            continue

        try:
            encoding = np.array(ast.literal_eval(row['face_encoding']))
            known_encodings.append(encoding)
            known_names.append(row['name'])
            known_ids.append(row['student_id'])
        except:
            continue

    print(f"✅ Loaded {len(known_encodings)} known faces")

# ---------------- ROUTES ----------------

@app.route('/')
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        identifier = request.form['identifier']
        password = request.form['password']

        df = load_master_data()

        user = df[df['email'] == identifier]

        if user.empty:
            user = df[df['student_id'] == identifier]

        if not user.empty:
            stored_password = user.iloc[0]['password']

            if check_password_hash(stored_password, password):
                session['user_email'] = user.iloc[0]['email']  # ✅ FIXED
                return redirect('/dashboard')
            else:
                return "Wrong password"

        return "User not found"

    return render_template('login.html')


# ---------------- SIGNUP ----------------

@app.route('/signup', methods=['GET','POST'])
def signup():
    if "user_email" not in session:
        return redirect(url_for("login"))
    if request.method == 'POST':
        name = request.form['full_name']
        email = request.form['work_email']
        password = request.form['password']

        df = load_master_data()

        if email in df['email'].values:
            return "User already exists"

        hashed_password = generate_password_hash(password)

        new_user = {
            "student_id": f"S{len(df)+1}",
            "name": name,
            "email": email,
            "password": hashed_password,
            "attendance_count": 0,
            "total_days": 1
        }

        df = pd.concat([df, pd.DataFrame([new_user])], ignore_index=True)
        df.to_csv(MASTER_FILE, index=False)

        # store in session
        session['user_email'] = email

        return redirect('/complete_profile')

    return render_template('signup.html')


# ---------------- COMPLETE PROFILE ----------------

@app.route('/complete_profile', methods=['GET','POST'])
def complete_profile():
    if "user_email" not in session:
        return redirect(url_for("login"))
    if request.method == 'POST':
        df = load_master_data()

        email = session.get('user_email')

        if not email:
            return "Session expired. Please login again."

        user_index = df[df['email'] == email].index

        if len(user_index) == 0:
            return "User not found"

        idx = user_index[0]

        df.at[idx, 'age'] = int(request.form['age'])
        df.at[idx, 'gender'] = request.form['gender']
        df.at[idx, 'cgpa'] = float(request.form['cgpa'])
        df.at[idx, 'study_hours_per_week'] = int(request.form['study_hours_per_week'])
        df.at[idx, 'department'] = request.form['department']
        df.at[idx, 'assignments_submitted'] = int(request.form['assignments_submitted'])
        df.at[idx, 'projects_completed'] = int(request.form['projects_completed'])
        df.at[idx, 'past_failures'] = int(request.form['past_failures'])
        df.at[idx, 'family_income'] = float(request.form['family_income'])
        df.at[idx, 'parental_education'] = request.form['parental_education']

        df.at[idx, 'scholarship'] = 1 if request.form['scholarship'] == 'Yes' else 0
        df.at[idx, 'sports_participation'] = 1 if request.form['sports_participation'] == 'Yes' else 0
        df.at[idx, 'extra_curricular'] = 1 if request.form['extra_curricular'] == 'Yes' else 0

        df.at[idx, 'total_activities'] = (
            df.at[idx, 'sports_participation'] +
            df.at[idx, 'extra_curricular']
        )

        df.to_csv(MASTER_FILE, index=False)

        return redirect('/dashboard')

    return render_template('complete_profile.html')


# ---------------- DASHBOARD ----------------

@app.route('/dashboard')
def dashboard():
    if "user_email" not in session:
        return redirect(url_for("login"))

    df = load_master_data()

    today = datetime.now().strftime("%Y-%m-%d")
    attendance_df = get_daily_attendance_df(today)

    total_students = len(df)
    present = len(attendance_df)

    attendance_percentage = round((present / total_students)*100, 2) if total_students else 0

    return render_template(
        'dashboard.html',
        total_students=total_students,
        present_today=present,
        attendance_percentage=attendance_percentage,
        today_date=datetime.now().strftime("%d %b %Y")
    )


# ---------------- REPORTS ----------------

@app.route('/reports')
def reports():
    if "user_email" not in session:
        return redirect(url_for("login"))
    try:
        df = load_master_data()

        df = df.loc[:, ~df.columns.duplicated()]

        # Remove unwanted columns
        df = df.drop(columns=[col for col in ['password','face_encoding'] if col in df.columns])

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
            risk_message = result[1]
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
    
def generate_frames(camera):
    load_known_faces()
    while True:
        frame = camera.get_frame()

        if frame is None:
            continue

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        face_locations = face_recognition.face_locations(rgb_frame)
        face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)

        for (top, right, bottom, left), face_encoding in zip(face_locations, face_encodings):

            name = "Unknown"
            student_id = None

            if len(known_encodings) > 0:
                matches = face_recognition.compare_faces(known_encodings, face_encoding, tolerance=0.7)
                face_distances = face_recognition.face_distance(known_encodings, face_encoding)

                if len(face_distances) > 0:
                    best_match_index = np.argmin(face_distances)

                    if face_distances[best_match_index] < 0.6:
                        name = known_names[best_match_index]
                        student_id = known_ids[best_match_index]

                        # ✅ Mark attendance
                        log_attendance_entry(student_id, name)

            # 🎯 Draw box
            cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2)

            # 🎯 Draw name
            cv2.putText(frame, name, (left, top - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 0), 2)

        ret, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.route('/mobile_face_feed')
def mobile_face_feed():
    if "user_email" not in session:
        return redirect(url_for("login"))

    camera = get_camera_instance("http://10.245.50.235:8080/video")  # ⚠️ CHANGE THIS

    return Response(
        generate_frames(camera),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )
@app.route('/live_camera')
def live_camera():
    if "user_email" not in session:
        return redirect(url_for("login"))

    return render_template("webcam.html")

# ---------------- ATTENDANCE ----------------

@app.route('/students')
def attendance():
    if "user_email" not in session:
        return redirect(url_for("login"))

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

        # Load your real data
        master_df = pd.read_csv("data/students_master.csv")

        # Get latest attendance file (you can improve later)
        daily_df = pd.read_csv("data/attendance_2025-12-09.csv")

        response = get_bot_response(query, master_df, daily_df)

        return jsonify({"reply": response})

    except Exception as e:
        return jsonify({"reply": f"Error: {str(e)}"})

@app.route('/api/chatbot', methods=['POST'])
def chatbot_api():
    df = load_master_data()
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
    session.pop("user", None)
    return redirect(url_for("login"))


# ---------------- RUN ----------------

if __name__ == '__main__':
    load_known_faces()
    print("🚀 Running on http://127.0.0.1:5000/")
    app.run(debug=True)