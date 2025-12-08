# --- core_logic/dropout_risk_model.py (Updated) ---

import pandas as pd
import os
import pickle
import numpy as np

# --- Configuration ---
MODEL_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'dropout_model.pkl')

# Define column lists for mandatory type casting
CATEGORICAL_COLUMNS = ['parental_education', 'department', 'gender'] 
INTEGER_COLUMNS = ['scholarship', 'sports_participation', 'extra_curricular', 'total_activities', 'past_failures', 'attendance_count', 'total_days', 'assignments_submitted', 'projects_completed']
NUMERIC_COLUMNS_FOR_CLEANING = ['age', 'cgpa', 'family_income', 'study_hours_per_week']

# Define the FULL list of features expected by your trained model
# NOTE: THIS LIST MUST BE IN THE EXACT SAME ORDER AS USED IN train_model.py's ColumnTransformer!
REQUIRED_COLUMNS = [
    # Numerical Features (Order from train_model.py)
    'age', 
    'cgpa', 
    'family_income', 
    'past_failures', 
    'study_hours_per_week', 
    'assignments_submitted', 
    'projects_completed', 
    'total_activities', 
    'attendance_rate', # Derived Feature
    
    # Categorical Features (Order from train_model.py)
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

# --- Model Loading ---
try:
    with open(MODEL_PATH, 'rb') as file:
        DROPOUT_MODEL = pickle.load(file)
    print(f"✅ Dropout model loaded successfully.")
except FileNotFoundError:
    print(f"⚠️ Warning: Model file not found at {MODEL_PATH}. Using mock logic.")
except Exception as e:
    print(f"❌ Error loading model: {e}. Using mock mock logic.")


# --- Calculation Function ---
def calculate_dropout_risk(master_df: pd.DataFrame) -> dict:
    """
    Calculates the current dropout risk metrics after cleaning and type-casting the data.
    """
    if master_df.empty:
        return {"count": 0, "message": "No student data available."}

    # --- STEP 1: CRITICAL DATA CLEANING/TYPE CASTING (Unchanged) ---
    
    # 1. Cast Categorical Columns to String
    for col in CATEGORICAL_COLUMNS:
        if col in master_df.columns:
            master_df[col] = master_df[col].astype(str) 
            
    # 2. Cast Integer Columns and fill NaNs safely
    for col in INTEGER_COLUMNS:
        if col in master_df.columns:
            master_df[col] = pd.to_numeric(master_df[col], errors='coerce').fillna(0).astype(int)
            
    # 3. Cast General Numeric Columns and fill NaNs safely
    for col in NUMERIC_COLUMNS_FOR_CLEANING:
        if col in master_df.columns:
            master_df[col] = pd.to_numeric(master_df[col], errors='coerce').fillna(0)
            
    # 4. Calculate the required derived feature
    if 'attendance_count' in master_df.columns and 'total_days' in master_df.columns and master_df['total_days'].sum() > 0:
        master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']
    else:
        master_df['attendance_rate'] = 0.0
    
    # --- STEP 2: PREDICTION LOGIC ---
    risk_count = 0
    message = "All students are currently in a low-risk category."

    if DROPOUT_MODEL:
        try:
            # 🔥 FIX: Use the .reindex(columns=REQUIRED_COLUMNS) method to FORCE the DataFrame order
            # This ensures the prediction data matches the training data order exactly.
            features = master_df[REQUIRED_COLUMNS].reindex(columns=REQUIRED_COLUMNS)
            
            # Fill remaining NaNs (for safety)
            features = features.fillna(0)

            # Run prediction
            risk_probabilities = DROPOUT_MODEL.predict_proba(features)[:, 1]
            master_df['risk_score'] = risk_probabilities
            
            RISK_ALERT_THRESHOLD = 0.50 
            at_risk_students = master_df[master_df['risk_score'] >= RISK_ALERT_THRESHOLD]
            risk_count = len(at_risk_students)
            
            if risk_count > 0:
                message = f"Top risk: {at_risk_students.iloc[0]['name']} ({risk_count} total)"

        except KeyError as e:
            print(f"ERROR: Missing column required by model: {e}")
            message = "MODEL ERROR: Master data structure mismatch. Check master CSV headers."
            risk_count = 0
        except Exception as e:
            print(f"ERROR during prediction: {e}")
            message = "MODEL EXECUTION FAILED."
            risk_count = 0

    # --- STEP 3: FALLBACK LOGIC (Unchanged) ---
    else:
        # Fall back to simple attendance threshold if the model is not loaded
        # The attendance_rate calculation above already ran, so this is safe.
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