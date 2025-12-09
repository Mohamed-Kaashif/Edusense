# --- chatbot/chatbot_engine.py (Updated with Data Analytics) ---

import pandas as pd
import re

def get_bot_response(query: str, master_df: pd.DataFrame, daily_df: pd.DataFrame) -> str:
    query = query.lower().strip()

    # --- Data Retrieval & Analytics Queries ---
    
    # Q1: Total students
    if "total students" in query or "how many students" in query or "roster size" in query:
        total = len(master_df)
        return f"The total number of students in the master roster is **{total}**."

    # Q2, Q3: Present and Absent today
    if "present today" in query or "absent today" in query or "attendance today" in query:
        total_roster = len(master_df)
        present_count = len(daily_df['student_id'].unique())
        absent_count = total_roster - present_count
        
        if "present" in query:
            return f"There are **{present_count}** students marked present today."
        if "absent" in query:
            return f"There are **{absent_count}** students currently absent today."
        return f"Today: **{present_count}** present, **{absent_count}** absent (Total: {total_roster})."

    # Q4, Q5: Attendance performance above/below threshold
    if "attendance above" in query or "attendance below" in query:
        
        # 1. Extract the numerical percentage threshold from the query
        match = re.search(r'(\d+)\s*%', query)
        if not match:
            return "Please specify the attendance percentage threshold you are asking about (e.g., 'attendance above 80%')."
        
        threshold = int(match.group(1)) / 100.0
        
        # 2. Calculate attendance rate if not present (using master_df)
        if 'attendance_rate' not in master_df.columns:
             # Defensively calculate the rate for analytical queries
             if master_df['total_days'].sum() > 0:
                 master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']
             else:
                 return "Cannot calculate attendance rate; no total days recorded."

        # 3. Filter students
        if "above" in query:
            filtered_students = master_df[master_df['attendance_rate'] >= threshold]
            condition = f"above {threshold*100:.0f}%"
        else: # "below"
            filtered_students = master_df[master_df['attendance_rate'] < threshold]
            condition = f"below {threshold*100:.0f}%"

        count = len(filtered_students)
        
        # 4. Format Output
        if count == 0:
            return f"No students found with attendance {condition}."
        
        # Limit the names list for readability
        names = filtered_students['name'].head(5).tolist() 
        name_list_str = ', '.join(names)
        
        if count > 5:
             name_list_str += f", and {count - 5} others."

        return f"Found **{count}** students with attendance {condition}: {name_list_str}"


    # --- Feature & Status Queries (General Topics) ---
    if ("attendance" in query and ("mark" in query or "log" in query or "record" in query)):
        return "To log attendance, navigate to the 'Webcam Mode' page. The system automatically logs attendance every time a recognized face is detected."
    
    if "risk" in query or "dropout" in query or "model" in query:
        return "The Dropout Risk Alert uses a predictive machine learning model to flag students at high risk based on attendance, CGPA, and historical data. Check the Reports tab for detailed scores."
    
    if "help" in query or "support" in query or "guide" in query or "hello" in query or "hi" in query:
        return "Hello! I am the EduSense AI assistant. I can help you with system features and data queries. Try asking: 'How many students are present today?'"
    
    # --- Default Response ---
    return "I'm sorry, I am a dedicated assistant for the EduSense app. I can only answer questions related to the system's features or data retrieval."