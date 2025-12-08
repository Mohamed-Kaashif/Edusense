# --- app.py (FINAL STABLE VERSION: Uses Low-CPU Haar Detection) ---

import os
from datetime import datetime
import json
import time
import pandas as pd
import subprocess 
import random 
import ast # Used to safely evaluate encoding string

# ⬇️ REQUIRED IMPORTS
import cv2
import numpy as np 
import face_recognition # Added for recognition capability

from flask import Flask, render_template, request, jsonify, send_from_directory, Response 
from mobile_camera import MobileCamera, get_camera_instance 

# --- Custom Module Imports ---
from core_logic.dropout_risk_model import calculate_dropout_risk
from chatbot.chatbot_engine import get_bot_response

# --- FLASK CONFIGURATION ---
app = Flask(__name__)
DATA_DIR = 'data'
MASTER_FILE = os.path.join(DATA_DIR, 'students_master.csv')

# --- GLOBAL CONFIGURATION ---
MOBILE_STREAM_URL = "http://172.25.142.61:8080/video" 

# --- LOW-CPU FACE DETECTION SETUP ---
# You must download 'haarcascade_frontalface_default.xml' and place it in 'data/'
CASCADE_PATH = os.path.join(DATA_DIR, 'haarcascade_frontalface_default.xml')
face_detector = cv2.CascadeClassifier(CASCADE_PATH)

# --- RECOGNITION DATA SETUP (Will be populated at startup) ---
known_face_encodings = []
known_face_names = []

# --- PANDAS/ML TYPE DEFINITIONS (Unchanged) ---
CATEGORICAL_COLUMNS = ['parental_education', 'department', 'gender']
INTEGER_COLUMNS = ['scholarship', 'sports_participation', 'extra_curricular', 'total_activities',
                   'past_failures', 'attendance_count', 'total_days',
                   'assignments_submitted', 'projects_completed']

# ---------------------------
# HELPER FUNCTIONS
# ---------------------------

def load_master_data():
    # ... (Your load_master_data logic here)
    df = None
    if os.path.exists(MASTER_FILE) and os.path.getsize(MASTER_FILE) > 0:
        try:
            df = pd.read_csv(MASTER_FILE)
        except Exception:
            df = None

    if df is None:
        if not os.path.exists(DATA_DIR): os.makedirs(DATA_DIR)
        data = {
            'student_id': ['S1001', 'S1002', 'S1003', 'S1004', 'S1005'],
            'name': ['Mohamed Kaashif', 'Kavita', 'Neha H R', 'Sameena', 'Mohammmed Kamil'],
            'face_encoding': ['[]', '[]', '[]', '[]', '[]'], # MUST be a string representation of an empty list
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
        print("Created new students_master.csv with dummy data.")

    # Explicit Type Casting
    for col in CATEGORICAL_COLUMNS:
        if col in df.columns: df[col] = df[col].astype(str)
    for col in INTEGER_COLUMNS:
        if col in df.columns: df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)

    return df

def load_recognition_data(master_df):
    """Loads all known face encodings and names from the master DataFrame."""
    global known_face_encodings, known_face_names
    
    known_face_encodings = []
    known_face_names = []

    valid_students = master_df[master_df['face_encoding'].astype(str).str.len() > 10]
    
    for index, row in valid_students.iterrows():
        try:
            # Use ast.literal_eval for safe string-to-list conversion
            encoding_list = ast.literal_eval(row['face_encoding'])
            if len(encoding_list) > 100: # Check if it's a full vector
                known_face_encodings.append(np.array(encoding_list))
                known_face_names.append(row['name'])
        except Exception as e:
            # print(f"Error loading encoding for {row['name']}: {e}")
            pass
    print(f"Loaded {len(known_face_names)} known faces for recognition.")


def get_daily_attendance_df(date_str):
    # ... (rest of get_daily_attendance_df function)
    log_file = os.path.join(DATA_DIR, f"attendance_{date_str}.csv")
    if os.path.exists(log_file):
        return pd.read_csv(log_file)
    return pd.DataFrame(columns=['student_id', 'name', 'timestamp', 'status'])

def calculate_metrics(master_df):
    # ... (rest of calculate_metrics function)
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
# FLASK ROUTES
# ---------------------------

@app.route('/')
@app.route('/dashboard')
def dashboard():
    master_df = load_master_data()
    metrics = calculate_metrics(master_df)
    risk_data = calculate_dropout_risk(master_df)

    # ... (chart data logic)
    time_data = ["08:00", "09:00", "10:00", "11:00", "12:00", "01:00", "02:00"]
    present = [int(metrics['present_today'])] + [random.randint(20, 100) for _ in range(6)]
    absent = [int(metrics['absent_today'])] + [random.randint(5, 20) for _ in range(6)]

    fig_data = {
        'data': [{'x': time_data, 'y': present, 'mode': 'lines+markers', 'name': 'Present'},
                 {'x': time_data, 'y': absent, 'mode': 'lines+markers', 'name': 'Absent'}],
        'layout': {}
    }

    return render_template('dashboard.html', metrics=metrics, chart_json=json.dumps(fig_data), risk_data=risk_data)

@app.route('/webcam')
def webcam():
    return render_template('webcam.html')


# ------------------------------------------------------
# 🚀 MOBILE CAMERA + FACE RECOGNITION ENDPOINT
# ------------------------------------------------------

@app.route('/mobile_face_feed')
def mobile_face_feed():
    camera = get_camera_instance(MOBILE_STREAM_URL)

    frame_counter = 0
    current_name = "Detecting..."
    current_box = None
    last_logged = {}  # Prevent duplicate logging
    PROCESS_SCALE_FACTOR = 0.5

    def log_attendance(name):
        """Write attendance instantly when recognized."""
        today = datetime.now().strftime("%Y-%m-%d")
        log_file = os.path.join(DATA_DIR, f"attendance_{today}.csv")

        # Load or create attendance sheet
        if os.path.exists(log_file):
            df = pd.read_csv(log_file)
        else:
            df = pd.DataFrame(columns=['student_id', 'name', 'timestamp', 'status'])

        # Get student ID from master file
        master_df = load_master_data()
        row = master_df[master_df['name'] == name]
        if row.empty:
            return  # Unknown face

        student_id = row.iloc[0]['student_id']

        # Prevent duplicate logging
        if student_id in last_logged:
            return

        # Check if already logged today
        if not df[df['student_id'] == student_id].empty:
            last_logged[student_id] = True
            return

        # Create new entry
        new_entry = {
            'student_id': student_id,
            'name': name,
            'timestamp': datetime.now().strftime("%H:%M:%S"),
            'status': 'Present'
        }

        df = pd.concat([df, pd.DataFrame([new_entry])], ignore_index=True)
        df.to_csv(log_file, index=False)
        last_logged[student_id] = True
        print(f"[ATTENDANCE LOGGED] {name} - {new_entry['timestamp']}")

    def generate():
        nonlocal frame_counter, current_name, current_box

        while True:
            frame = camera.get_frame()
            frame_counter += 1

            if frame is None:
                continue

            processed_frame = frame.copy()

            # Recognition every 10 frames
            if frame_counter % 10 == 0:
                small = cv2.resize(frame, (0, 0), fx=PROCESS_SCALE_FACTOR, fy=PROCESS_SCALE_FACTOR)
                grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

                faces = face_detector.detectMultiScale(grey, scaleFactor=1.1, minNeighbors=5, minSize=(20, 20))
                current_box = None
                current_name = "Unknown"

                if len(faces) > 0:
                    (x, y, w, h) = faces[0]
                    x, y, w, h = [int(v / PROCESS_SCALE_FACTOR) for v in (x, y, w, h)]
                    top, right, bottom, left = y, x + w, y + h, x
                    current_box = (top, right, bottom, left)

                    enc = face_recognition.face_encodings(frame, [(top, right, bottom, left)])
                    if enc:
                        face_enc = enc[0]

                        if known_face_encodings:
                            matches = face_recognition.compare_faces(known_face_encodings, face_enc)
                            if True in matches:
                                idx = matches.index(True)
                                current_name = known_face_names[idx]

                                # 🔥 REAL-TIME ATTENDANCE LOGGING
                                log_attendance(current_name)

                frame_counter = 0

            # draw box
            if current_box:
                top, right, bottom, left = current_box
                cv2.rectangle(processed_frame, (left, top), (right, bottom), (0, 255, 0), 2)
                cv2.rectangle(processed_frame, (left, bottom - 35), (right, bottom), (0, 255, 0), cv2.FILLED)
                cv2.putText(processed_frame, current_name, (left + 6, bottom - 6),
                            cv2.FONT_HERSHEY_DUPLEX, 1.0, (0, 0, 0), 1)

            _, buffer = cv2.imencode('.jpg', processed_frame)
            frame_bytes = buffer.tobytes()

            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

            time.sleep(0.001)

    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')



@app.route('/attendance')
# ... (rest of routes)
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

# --- ADD THIS NEW HELPER FUNCTION TO app.py ---

def generate_report_data(master_df: pd.DataFrame):
    """
    Aggregates data for the Reports page: Attendance summary and detailed student risk/attendance.
    """
    if master_df.empty:
        return {"summary": {}, "detail_html": "<tr><td colspan='5'>No student data to report.</td></tr>"}

    # 1. Calculate Dropout Risk (to ensure risk_score is present)
    risk_data = calculate_dropout_risk(master_df)
    
    # 2. Calculate Overall Attendance Metrics for Pie Chart
    present_total = master_df['attendance_count'].sum()
    total_possible = master_df['total_days'].sum()
    absent_total = total_possible - present_total
    
    if total_possible == 0:
        absent_total = 0
    else:
        absent_total = total_possible - present_total
        
    present_total = int(present_total)
    absent_total = int(absent_total)
    # Pie Chart Data (Attendance Summary)
    pie_data = {
        'data': [{
            'labels': ['Days Present', 'Days Absent'],
            'values': [present_total, absent_total],
            'type': 'pie',
            'hovertemplate': '%{label}<br>Count: %{value}<br>%{percent}<extra></extra>'
        }],
        'layout': {
            'title': 'Overall Attendance Distribution',
            'height': 300,
            'margin': {'l': 30, 'r': 30, 'b': 30, 't': 50}
        }
    }
    
    # 3. Detailed Student Report Table
    # Ensure all required columns exist, calculating attendance_rate if needed
    if 'attendance_rate' not in master_df.columns:
        master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']
        
    # Ensure risk_score is available (comes from calculate_dropout_risk)
    if 'risk_score' not in master_df.columns:
        master_df['risk_score'] = 0.0 # Placeholder if risk calculation failed

    # Select and format columns for the report table
    report_df = master_df[[
        'student_id', 
        'name', 
        'attendance_rate', 
        'attendance_count',
        'risk_score'
    ]].copy()
    
    # Format percentages and risk score for display
    report_df['Attendance %'] = (report_df['attendance_rate'] * 100).map('{:.1f}%'.format)
    report_df['Dropout Risk %'] = (report_df['risk_score'] * 100).map('{:.1f}%'.format)
    report_df['Attendance Count'] = report_df['attendance_count'].astype(str)
    
    # Select final columns for HTML output
    detail_df = report_df[['student_id', 'name', 'Attendance Count', 'Attendance %', 'Dropout Risk %']]
    
    detail_html = detail_df.to_html(classes='table table-striped table-hover', index=False)
    
    return {
        "pie_json": json.dumps(pie_data),
        "detail_html": detail_html
    }


# --- UPDATE the /reports ROUTE in app.py ---

@app.route('/reports')
def reports():
    master_df = load_master_data()
    report_data = generate_report_data(master_df)
    
    return render_template('reports.html', report_data=report_data)




@app.route('/api/chatbot', methods=['POST'])
def chatbot_api():
    data = request.get_json()
    user_query = data.get('query', '')
    response = get_bot_response(user_query)
    return jsonify({"response": response})


@app.route('/api/upload_frame', methods=['POST'])
def upload_frame():
    # ... (content of upload_frame API route)
    if request.files or request.form:
        today = datetime.now().strftime("%Y-%m-%d")
        master_df = load_master_data()
        
        detected_student = master_df.sample(1).iloc[0]
        student_id = detected_student['student_id']
        detected_name = detected_student['name']
        
        log_df = get_daily_attendance_df(today)
        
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
    master_df = load_master_data()
    load_recognition_data(master_df) # Load recognition data at startup
    print("Flask App Running → http://127.0.0.1:5000/")
    app.run(debug=True, threaded=True)