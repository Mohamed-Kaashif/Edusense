# --- app.py (FINAL INTEGRATED CODE) ---

import os
from datetime import datetime
import json
import time
import pandas as pd
import subprocess 
import random 
import ast 
import threading # <-- Added for file locking
# You need to define the file lock globally for the helper function to use it
FILE_LOCK = threading.Lock() 

# ⬇️ REQUIRED IMPORTS
import cv2
import numpy as np 
import face_recognition 

from flask import Flask, render_template, request, jsonify, send_from_directory, Response 
from mobile_camera import MobileCamera, get_camera_instance 
from datetime import datetime, timedelta
# --- Custom Module Imports ---
from core_logic.dropout_risk_model import calculate_dropout_risk
from chatbot.chatbot_engine import get_bot_response

# --- FLASK CONFIGURATION ---
app = Flask(__name__)
DATA_DIR = 'data'
MASTER_FILE = os.path.join(DATA_DIR, 'students_master.csv')

# --- GLOBAL CONFIGURATION ---
MOBILE_STREAM_URL = "http://10.19.162.171:8080/video" 

# --- LOW-CPU FACE DETECTION SETUP ---
CASCADE_PATH = os.path.join(DATA_DIR, 'haarcascade_frontalface_default.xml')
face_detector = cv2.CascadeClassifier(CASCADE_PATH)

# --- RECOGNITION DATA SETUP ---
known_face_encodings = []
known_face_names = []

# --- PANDAS/ML TYPE DEFINITIONS ---
CATEGORICAL_COLUMNS = ['parental_education', 'department', 'gender']
INTEGER_COLUMNS = ['scholarship', 'sports_participation', 'extra_curricular', 'total_activities',
                   'past_failures', 'attendance_count', 'total_days',
                   'assignments_submitted', 'projects_completed']

# ---------------------------
# HELPER FUNCTIONS (Including the new logging helper)
# ---------------------------

def log_attendance_entry(student_id: str, student_name: str) -> dict:
    """Logs a single attendance record for a detected student, using a file lock."""
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = os.path.join(DATA_DIR, f"attendance_{today}.csv")
    
    log_df = get_daily_attendance_df(today)
    
    # Check for duplicate entry today
    if not log_df[log_df['student_id'] == student_id].empty:
        return {"status": "warning", "message": f"Attendance for {student_name} already logged today."}
        
    new_entry = pd.DataFrame([{'student_id': student_id, 'name': student_name, 
                               'timestamp': datetime.now().strftime("%H:%M:%S"), 
                               'status': 'Present'}])
    
    # 🔥 Use FILE_LOCK to prevent concurrency issues when writing to the CSV
    with FILE_LOCK: 
        log_df = pd.concat([log_df, new_entry], ignore_index=True)
        log_df.to_csv(log_file, index=False)
    
    return {"status": "success", "message": f"Attendance logged successfully for {student_name}."}


def load_master_data():
    # ... (Your load_master_data logic here, ensure face_encoding is loaded as string '[]')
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
            'face_encoding': ['[]', '[]', '[]', '[]', '[]'],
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
        if col in df.columns: df[col] = df[col].astype(str)
    for col in INTEGER_COLUMNS:
        if col in df.columns: df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)

    return df

def load_recognition_data(master_df):
    # ... (rest of load_recognition_data function)
    global known_face_encodings, known_face_names
    
    known_face_encodings = []
    known_face_names = []

    valid_students = master_df[master_df['face_encoding'].astype(str).str.len() > 10]
    
    for index, row in valid_students.iterrows():
        try:
            encoding_list = ast.literal_eval(row['face_encoding'])
            if len(encoding_list) > 100: 
                known_face_encodings.append(np.array(encoding_list))
                known_face_names.append(row['name'])
        except Exception:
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


def generate_report_data(master_df: pd.DataFrame):
    # ... (rest of generate_report_data function)
    if master_df.empty:
        return {"summary": {}, "detail_html": "<tr><td colspan='5'>No student data to report.</td></tr>"}

    # 1. Calculate Dropout Risk (to ensure risk_score is present)
    risk_data = calculate_dropout_risk(master_df)
    
    # 2. Calculate Overall Attendance Metrics for Pie Chart
    present_total = master_df['attendance_count'].sum()
    total_possible = master_df['total_days'].sum()
    
    if total_possible == 0:
        absent_total = 0
    else:
        absent_total = total_possible - present_total
        
    present_total = int(present_total)
    absent_total = int(absent_total)
    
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
    if 'attendance_rate' not in master_df.columns:
        master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']
        
    if 'risk_score' not in master_df.columns:
        master_df['risk_score'] = 0.0 

    report_df = master_df[[
        'student_id', 
        'name', 
        'attendance_rate', 
        'attendance_count',
        'risk_score'
    ]].copy()
    
    report_df['Attendance %'] = (report_df['attendance_rate'] * 100).map('{:.1f}%'.format)
    report_df['Dropout Risk %'] = (report_df['risk_score'] * 100).map('{:.1f}%'.format)
    report_df['Attendance Count'] = report_df['attendance_count'].astype(str)
    
    detail_df = report_df[['student_id', 'name', 'Attendance Count', 'Attendance %', 'Dropout Risk %']]
    
    detail_html = detail_df.to_html(classes='table table-striped table-hover', index=False)
    
    return {
        "pie_json": json.dumps(pie_data),
        "detail_html": detail_html
    }


# ---------------------------
# FLASK ROUTES
# ---------------------------


@app.route('/')
@app.route('/dashboard')
def dashboard():
    # 1. Load the data needed for the function
    master_df = load_master_data() 
    metrics = calculate_metrics(master_df)
    risk_data = calculate_dropout_risk(master_df)

    # 2. Call the helper function, passing the required master_df argument
    historical_data = get_historical_attendance_data(master_df, days_back=7)

    fig_data = {
        'data': [
            {'x': historical_data['labels'], 'y': historical_data['present'], 
             'mode': 'lines+markers', 'name': 'Present'},
            {'x': historical_data['labels'], 'y': historical_data['absent'], 
             'mode': 'lines+markers', 'name': 'Absent'}
        ],
        'layout': {
             'title': 'Attendance Trend (Last 7 Days)',
             'yaxis': {'rangemode': 'tozero', 'title': 'Student Count'},
             'xaxis': {'title': 'Date'}
        }
    }

    return render_template('dashboard.html', metrics=metrics, chart_json=json.dumps(fig_data), risk_data=risk_data)

def get_historical_attendance_data(master_df: pd.DataFrame, days_back=7):
    """Loads and aggregates attendance data for the last N days."""
    
    # 1. Generate the last N days' date strings
    # Starts from 6 days ago up to today (7 total days)
    date_range = [datetime.now() - timedelta(days=i) for i in range(days_back - 1, -1, -1)]
    date_labels = [dt.strftime("%b %d") for dt in date_range]
    date_filenames = [dt.strftime("%Y-%m-%d") for dt in date_range]
    
    total_roster = len(master_df)
    
    daily_present = []
    daily_absent = []
    
    # 2. Loop through each day and load the attendance log
    for date_str in date_filenames:
        log_file = os.path.join(DATA_DIR, f"attendance_{date_str}.csv")
        
        if os.path.exists(log_file):
            # Use get_daily_attendance_df to ensure correct loading structure
            df_log = get_daily_attendance_df(date_str) 
            present_count = len(df_log['student_id'].unique())
        else:
            # If log file doesn't exist, assume 0 present
            present_count = 0
            
        daily_present.append(present_count)
        daily_absent.append(total_roster - present_count)
        
    return {
        'labels': date_labels,
        'present': daily_present,
        'absent': daily_absent
    }

@app.route('/webcam')
def webcam():
    return render_template('webcam.html')


@app.route('/mobile_face_feed')
def mobile_face_feed():
    camera = get_camera_instance(MOBILE_STREAM_URL) 
    master_df = load_master_data() # Load master data to get student IDs
    
    frame_counter = 0
    current_detections = [] 
    PROCESS_SCALE_FACTOR = 0.5 

    def generate():
        nonlocal frame_counter, current_detections
        
        while True:
            frame = camera.get_frame() 
            frame_counter += 1
            
            if frame is None or face_detector.empty():
                blank_image = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(blank_image, "STREAM OFFLINE/LOADING ASSETS...", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                _, buffer = cv2.imencode('.jpg', blank_image)
                frame_bytes = buffer.tobytes()
                yield (b'--frame\r\n' + b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
                time.sleep(0.1) 
                continue 

            else:
                H, W = frame.shape[:2]
                processed_frame = frame.copy()
                
                if frame_counter % 10 == 0:
                    small_frame = cv2.resize(frame, (0, 0), fx=PROCESS_SCALE_FACTOR, fy=PROCESS_SCALE_FACTOR)
                    
                    faces = face_detector.detectMultiScale(cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY), scaleFactor=1.1, minNeighbors=5, minSize=(20, 20))
                    
                    new_recognition_locations = []
                    new_boxes = [] 
                    current_detections = [] 

                    if len(faces) > 0:
                        
                        for (x, y, w, h) in faces:
                            x, y, w, h = [int(v / PROCESS_SCALE_FACTOR) for v in (x, y, w, h)]
                            top, right, bottom, left = y, x + w, y + h, x
                            
                            new_recognition_locations.append((top, right, bottom, left))
                            new_boxes.append((top, right, bottom, left)) 

                        face_encodings = face_recognition.face_encodings(frame, new_recognition_locations)
                        
                        for i, face_encoding in enumerate(face_encodings):
                            name = "Unknown"
                            
                            if known_face_encodings:
                                matches = face_recognition.compare_faces(known_face_encodings, face_encoding)
                                
                                if True in matches:
                                    match_index = matches.index(True)
                                    identified_name = known_face_names[match_index]
                                    
                                    # --- AUTO-ATTENDANCE TRIGGER ---
                                    student_row = master_df[master_df['name'] == identified_name].iloc[0]
                                    student_id = student_row['student_id']
                                    
                                    log_result = log_attendance_entry(student_id, identified_name)
                                    
                                    if log_result['status'] == 'success':
                                        name = f"{identified_name} (LOGGED!)"
                                    elif log_result['status'] == 'warning':
                                        name = f"{identified_name} (PRESENT)"
                                    else:
                                        name = identified_name
                                
                                else:
                                    name = "Unknown"
                            
                            current_detections.append((name, new_boxes[i]))
                    
                    frame_counter = 0

                # 4. Draw All Boxes and Name Tags (Uses cached data on every frame)
                if current_detections:
                    for name, box in current_detections:
                        top, right, bottom, left = box
                        
                        cv2.rectangle(processed_frame, (left, top), (right, bottom), (0, 255, 0), 2)
                        cv2.rectangle(processed_frame, (left, bottom - 35), (right, bottom), (0, 255, 0), cv2.FILLED)
                        cv2.putText(processed_frame, name, (left + 6, bottom - 6), cv2.FONT_HERSHEY_DUPLEX, 1.0, (0, 0, 0), 1)

                _, buffer = cv2.imencode('.jpg', processed_frame)
                frame_bytes = buffer.tobytes()

            yield (b'--frame\r\n' + b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.001) 

    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/reports')
def reports():
    master_df = load_master_data()
    report_data = generate_report_data(master_df)
    
    return render_template('reports.html', report_data=report_data)

# --- Replace generate_report_data(master_df) in app.py ---

def generate_report_data(master_df: pd.DataFrame):
    """
    Aggregates data for the Reports page: Only the Detailed Risk Table is returned.
    """
    if master_df.empty:
        return {"detail_html": "<tr><td colspan='5'>No student data to report.</td></tr>"}

    # Simulate calculate_dropout_risk to ensure risk_score is present
    risk_data = calculate_dropout_risk(master_df) 
    
    # --- Detailed Student Report Table ---
    if 'attendance_rate' not in master_df.columns:
        master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']
    if 'risk_score' not in master_df.columns:
        master_df['risk_score'] = 0.0

    report_df = master_df[['student_id', 'name', 'attendance_rate', 'attendance_count', 'risk_score']].copy()
    
    # Format data for display
    report_df['Attendance %'] = (report_df['attendance_rate'] * 100).map('{:.1f}%'.format)
    report_df['Dropout Risk %'] = (report_df['risk_score'] * 100).map('{:.1f}%'.format)
    report_df['Attendance Count'] = report_df['attendance_count'].astype(str)
    
    # Sort by Dropout Risk (Highest to Lowest) to make it look professional
    report_df = report_df.sort_values(by='risk_score', ascending=False)
    
    # Select final columns
    detail_df = report_df[['student_id', 'name', 'Attendance Count', 'Attendance %', 'Dropout Risk %']]
    
    # Generate HTML
    detail_html = detail_df.to_html(classes='table table-striped table-hover table-sm', index=False)
    
    return {
        "detail_html": detail_html
    }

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


@app.route('/api/chatbot', methods=['POST'])
def chatbot_api():
    # Load required data for the chatbot
    master_df = load_master_data()
    today = datetime.now().strftime("%Y-%m-%d")
    daily_df = get_daily_attendance_df(today) # Assumes this returns today's attendance log

    data = request.get_json()
    user_query = data.get('query', '')
    
    # Pass DataFrames to the chatbot engine
    response = get_bot_response(user_query, master_df, daily_df)
    
    return jsonify({"response": response})


@app.route('/api/upload_frame', methods=['POST'])
def upload_frame():
    """API for external device (mobile app) to submit attendance data."""
    if request.files or request.form:
        master_df = load_master_data()
        
        # MOCK: Assume random student was detected (or parse real data if sent)
        detected_student = master_df.sample(1).iloc[0]
        student_id = detected_student['student_id']
        detected_name = detected_student['name']
        
        # CALL HELPER
        result = log_attendance_entry(student_id, detected_name) 
        return jsonify(result)
    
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
