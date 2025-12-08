# --- app.py ---

import os
from datetime import datetime
import json
import time
import pandas as pd
import subprocess 
import random 

# ⬇️ REQUIRED IMPORTS
import cv2
import mediapipe as mp
import numpy as np # Already needed due to pandas, but useful here too

from flask import Flask, render_template, request, jsonify, send_from_directory, Response # FIX: Added Response
from mobile_camera import MobileCamera, get_camera_instance # FIX: Added MobileCamera import

# --- Custom Module Imports ---
from core_logic.dropout_risk_model import calculate_dropout_risk
from chatbot.chatbot_engine import get_bot_response

# --- FLASK CONFIGURATION ---
app = Flask(__name__)
DATA_DIR = 'data'
MASTER_FILE = os.path.join(DATA_DIR, 'students_master.csv')

# ⬇️ YOUR PHONE STREAM URL HERE
MOBILE_STREAM_URL = "http://172.25.142.61:8080/video" # Using the user's provided URL

# --- MEDIAPIPE SETUP (Global Instance) ---
mp_face_mesh = mp.solutions.face_mesh
mp_drawing = mp.solutions.drawing_utils
mp_styles = mp.solutions.drawing_styles

face_mesh = mp_face_mesh.FaceMesh(
    refine_landmarks=True,
    max_num_faces=1,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

# ---------------------------
# EXISTING HELPER FUNCTIONS (Untouched, assuming they are correct)
# ---------------------------
CATEGORICAL_COLUMNS = ['parental_education', 'department', 'gender']
INTEGER_COLUMNS = ['scholarship', 'sports_participation', 'extra_curricular', 'total_activities',
                   'past_failures', 'attendance_count', 'total_days',
                   'assignments_submitted', 'projects_completed']

def load_master_data():
    # ... (content of load_master_data function)
    # NOTE: This function's code should be the full, correct version from the last successful exchange
    df = None
    if os.path.exists(MASTER_FILE) and os.path.getsize(MASTER_FILE) > 0:
        try:
            df = pd.read_csv(MASTER_FILE)
        except Exception:
            df = None

    if df is None:
        if not os.path.exists(DATA_DIR):
            os.makedirs(DATA_DIR)
        data = {
            'student_id': ['S1001', 'S1002', 'S1003', 'S1004', 'S1005'],
            'name': ['Alice Johnson', 'Bob Smith', 'Charlie Brown', 'Diana Prince', 'Evan Green'],
            'face_encoding': ['enc1', 'enc2', 'enc3', 'enc4', 'enc5'],
            'attendance_count': [45, 30, 49, 20, 48],
            'total_days': [50, 50, 50, 50, 50],
            'age': [20, 21, 19, 22, 20],
            'cgpa': [8.5, 6.2, 9.1, 5.5, 8.8],
            'study_hours_per_week': [15, 5, 20, 3, 18],
            'assignments_submitted': [10, 8, 12, 5, 11],
            'projects_completed': [3, 1, 4, 1, 3],
            'past_failures': [0, 1, 0, 2, 0],
            'family_income': [50000.0, 30000.0, 75000.0, 20000.0, 60000.0],
            'parental_education': ['Bachelors', 'High School', 'Masters', 'High School', 'Bachelors'],
            'department': ['CS', 'ME', 'CS', 'EE', 'EC'],
            'gender': ['F', 'M', 'M', 'F', 'M'],
            'scholarship': [1, 0, 1, 0, 1],
            'sports_participation': [1, 0, 0, 1, 1],
            'extra_curricular': [1, 0, 1, 0, 1],
            'total_activities': [4, 1, 5, 2, 4],
        }
        df = pd.DataFrame(data)
        df.to_csv(MASTER_FILE, index=False)

    for col in CATEGORICAL_COLUMNS:
        if col in df.columns:
            df[col] = df[col].astype(str)
    for col in INTEGER_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)

    return df

def get_daily_attendance_df(date_str):
    # ... (content of get_daily_attendance_df function)
    log_file = os.path.join(DATA_DIR, f"attendance_{date_str}.csv")
    if os.path.exists(log_file):
        return pd.read_csv(log_file)
    return pd.DataFrame(columns=['student_id', 'name', 'timestamp', 'status'])

def calculate_metrics(master_df):
    # ... (content of calculate_metrics function)
    today = datetime.now().strftime("%Y-%m-%d")
    daily_df = get_daily_attendance_df(today)

    total_roster = len(master_df)
    present_today = len(daily_df[daily_df['status'] == 'Present'].student_id.unique())
    absent_today = total_roster - present_today

    total_count = master_df['attendance_count'].sum()
    total_possible = master_df['total_days'].sum()

    monthly_avg_pct = (total_count / total_possible) * 100 if total_possible > 0 else 0

    return {
        "present_today": str(present_today),
        "present_change": "+12%",
        "absent_today": str(absent_today),
        "absent_change": "-5%",
        "attendance_month": f"{monthly_avg_pct:.1f}%",
        "attendance_change": "+4%"
    }
# ---------------------------
# END OF EXISTING HELPERS
# ---------------------------


# --- FLASK ROUTES ---

@app.route('/')
@app.route('/dashboard')
def dashboard():
    master_df = load_master_data()
    metrics = calculate_metrics(master_df)
    risk_data = calculate_dropout_risk(master_df)

    time = ["08:00", "09:00", "10:00", "11:00", "12:00", "01:00", "02:00"]
    present = [int(metrics['present_today'])] + [random.randint(20, 100) for _ in range(6)]
    absent = [int(metrics['absent_today'])] + [random.randint(5, 20) for _ in range(6)]

    fig_data = {
        'data': [
            {'x': time, 'y': present, 'mode': 'lines+markers', 'name': 'Present'},
            {'x': time, 'y': absent, 'mode': 'lines+markers', 'name': 'Absent'},
        ],
        'layout': {}
    }

    return render_template(
        'dashboard.html',
        metrics=metrics,
        chart_json=json.dumps(fig_data),
        risk_data=risk_data
    )


@app.route('/webcam')
def webcam():
    return render_template('webcam.html')


# ------------------------------------------------------
# 🚀 MOBILE CAMERA + FACE MESH STREAM ENDPOINT
# ------------------------------------------------------

@app.route('/mobile_face_feed')
def mobile_face_feed():
    # We use the threaded singleton camera object for stability
    camera = get_camera_instance(MOBILE_STREAM_URL) 

    def generate():
        while True:
            # 1. Get the latest frame from the stable background thread
            frame = camera.get_frame() 
            
            if frame is None:
                # If frame is None, send static error image.
                blank_image = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(blank_image, "STREAM OFFLINE (NO MEDIAPIPE)", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                _, buffer = cv2.imencode('.jpg', blank_image)
                frame_bytes = buffer.tobytes()
            else:
                # --- SIMPLE ENCODING (SKIP PROCESSING) ---
                # We just encode the raw BGR frame directly
                _, buffer = cv2.imencode('.jpg', frame)
                frame_bytes = buffer.tobytes()

            # Send the frame
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            
            # Use minimal sleep
            time.sleep(0.001) 

    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

# ... (rest of app.py remains the same)

# ------------------------------------------------------
# OTHER EXISTING ROUTES
# ------------------------------------------------------
@app.route('/attendance')
def attendance():
    today = datetime.now().strftime("%Y-%m-%d")
    df = get_daily_attendance_df(today)
    table_html = df.to_html(classes='table table-striped', index=False)
    return render_template('attendance.html', table_html=table_html, today=today)


@app.route('/students')
def students():
    master_df = load_master_data()
    table_html = master_df.to_html(classes='table table-striped',
                                   index=False,
                                   columns=['student_id', 'name', 'attendance_count', 'total_days', 'cgpa', 'department'])
    return render_template('students.html', table_html=table_html)


@app.route('/reports')
def reports():
    return render_template('reports.html')


@app.route('/api/chatbot', methods=['POST'])
def chatbot_api():
    data = request.get_json()
    user_query = data.get('query', '')
    response = get_bot_response(user_query)
    return jsonify({"response": response})


@app.route('/api/upload_frame', methods=['POST'])
def upload_frame():
    """API for external device (mobile app) to submit attendance data."""
    if request.files or request.form:
        today = datetime.now().strftime("%Y-%m-%d")
        master_df = load_master_data()
        
        # MOCK: Assume random student was detected
        detected_student = master_df.sample(1).iloc[0]
        student_id = detected_student['student_id']
        detected_name = detected_student['name']
        
        log_df = get_daily_attendance_df(today)
        
        # Check for duplicate entry today
        if not log_df[log_df['student_id'] == student_id].empty:
             return jsonify({"status": "warning", "message": f"Attendance for {detected_name} already logged today."})
             
        new_entry = pd.DataFrame([{'student_id': student_id, 'name': detected_name, 'timestamp': datetime.now().strftime("%H:%M:%S"), 'status': 'Present'}])
        log_df = pd.concat([log_df, new_entry], ignore_index=True)
        log_df.to_csv(os.path.join(DATA_DIR, f"attendance_{today}.csv"), index=False)
        
        return jsonify({"status": "success", "message": f"Attendance logged successfully for {detected_name}."})
    
    return jsonify({"status": "error", "message": "No frame data received."}), 400

@app.route('/download_attendance')
def download_attendance():
    today = datetime.now().strftime("%Y-%m-%d")
    df = get_daily_attendance_df(today)
    csv_filename = f"EduSense_Attendance_{today}.csv"
    download_path = os.path.join(DATA_DIR, csv_filename)
    df.to_csv(download_path, index=False)
    
    return send_from_directory(DATA_DIR, csv_filename, as_attachment=True)


if __name__ == '__main__':
    load_master_data()
    print("Flask App Running → http://127.0.0.1:5000/")
    app.run(debug=True, threaded=True)