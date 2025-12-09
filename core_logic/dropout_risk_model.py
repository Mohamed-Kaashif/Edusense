# --- core_logic/dropout_risk_model.py (FINAL DEFINITIVE FIX) ---

import pandas as pd
import os
import pickle
import numpy as np 
# No need for dill if model was saved with pickle

# --- Configuration ---
# Path relative to the core_logic directory
MODEL_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'dropout_model.pkl')

# Define column lists for mandatory type casting (Based on master_df structure)
CATEGORICAL_COLUMNS = ['parental_education', 'department', 'gender'] 
INTEGER_COLUMNS = ['scholarship', 'sports_participation', 'extra_curricular', 'total_activities', 'past_failures', 'attendance_count', 'total_days', 'assignments_submitted', 'projects_completed']
NUMERIC_COLUMNS_FOR_CLEANING = ['age', 'cgpa', 'family_income', 'study_hours_per_week']


# Define the FULL list of features expected by your trained model.
# 🔥 CRITICAL: THIS ORDER MUST MATCH THE TRAINING PIPELINE (NUMERICAL THEN CATEGORICAL)
REQUIRED_COLUMNS = [
    # 1. NUMERICAL FEATURES (9 features)
    'age', 
    'cgpa', 
    'family_income', 
    'past_failures', 
    'study_hours_per_week', 
    'assignments_submitted', 
    'projects_completed', 
    'total_activities', 
    'attendance_rate', # Derived Feature

    # 2. CATEGORICAL FEATURES (6 features)
    'gender', 
    'department', 
    'scholarship', 
    'parental_education', 
    'extra_curricular',
    'sports_participation' 
]

# Global variable to hold the loaded model
DROPOUT_MODEL = None
RISK_THRESHOLD = 0.75 

# --- Model Loading (Executed Once at App Startup) ---
try:
    if os.path.exists(MODEL_PATH):
        with open(MODEL_PATH, 'rb') as file:
            DROPOUT_MODEL = pickle.load(file)
        print(f"✅ Dropout model loaded successfully.")
    else:
        print(f"⚠️ Warning: Model file not found at {MODEL_PATH}. Using mock logic.")
except Exception as e:
    print(f"❌ Error loading model (Prediction will fail): {e}")
    DROPOUT_MODEL = None


# --- Calculation Function ---
def calculate_dropout_risk(master_df: pd.DataFrame) -> dict:
    """
    Cleans data, runs the prediction model if loaded, calculates the risk score, 
    and updates master_df['risk_score'].
    """
    if master_df.empty:
        return {"count": 0, "message": "No student data available."}

    # --- STEP 1: CRITICAL DATA CLEANING/TYPE CASTING ---
    # Coercion of types is done here to prepare the data for the pipeline.
    for col in CATEGORICAL_COLUMNS:
        if col in master_df.columns: master_df[col] = master_df[col].astype(str).str.strip() # Strip whitespace 
    for col in INTEGER_COLUMNS:
        if col in master_df.columns: master_df[col] = pd.to_numeric(master_df[col], errors='coerce').fillna(0).astype(int)
    for col in NUMERIC_COLUMNS_FOR_CLEANING:
        if col in master_df.columns: master_df[col] = pd.to_numeric(master_df[col], errors='coerce').fillna(0)
            
    # Calculate the required derived feature
    if 'attendance_count' in master_df.columns and 'total_days' in master_df.columns and master_df['total_days'].sum() > 0:
        master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']
    else:
        master_df['attendance_rate'] = 0.0
        
    # --- STEP 2: PREDICTION LOGIC ---
    risk_count = 0
    message = "All students are currently in a low-risk category."
    master_df['risk_score'] = 0.0 

    if DROPOUT_MODEL:
        try:
            # 🔥 CRITICAL FIX: Enforce Column Selection, Order, and Final Type Coercion 🔥
            
            # 1. Select and Reindex to enforce correct order (Handling potential missing columns with None)
            features = master_df.reindex(columns=REQUIRED_COLUMNS) 
            
            # 2. Final type coercion for Categorical features (needed right before pipeline execution)
            for col in ['gender', 'department', 'scholarship', 'parental_education', 'extra_curricular', 'sports_participation']:
                 if col in features.columns:
                     features[col] = features[col].astype(str)

            # 3. Fill remaining NaNs (for safety before prediction)
            features = features.fillna(0)

            # 4. Run prediction
            risk_probabilities = DROPOUT_MODEL.predict_proba(features)[:, 1]
            master_df['risk_score'] = risk_probabilities
            
            RISK_ALERT_THRESHOLD = 0.50 
            at_risk_students = master_df[master_df['risk_score'] >= RISK_ALERT_THRESHOLD]
            risk_count = len(at_risk_students)
            
            if risk_count > 0:
                top_risk_index = master_df['risk_score'].idxmax()
                top_risk_name = master_df.loc[top_risk_index, 'name']
                message = f"Top risk: {top_risk_name} ({risk_count} total)"

        except Exception as e:
            # Catch all prediction related errors (this is why the dashboard shows 'FAILED')
            print(f"❌ ERROR during prediction: {e}")
            message = "MODEL EXECUTION FAILED."
            risk_count = 0

    # --- STEP 3: FALLBACK LOGIC (Unchanged) ---
    else:
        if 'attendance_rate' in master_df.columns:
            at_risk_students = master_df[master_df['attendance_rate'] < RISK_THRESHOLD]
            risk_count = len(at_risk_students)
            if risk_count > 0:
                message = f"Mock risk alert: {at_risk_students.iloc[0]['name']} ({risk_count} total)"

    # --- STEP 4: RETURN ---
    return {
        "count": risk_count,
        "message": message
    }