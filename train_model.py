# --- train_model.py (FINAL CORRECTED VERSION) ---

import pandas as pd
import numpy as np
import pickle
import os
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from imblearn.pipeline import Pipeline
from imblearn.over_sampling import SMOTE

# --- Configuration ---
DATASET_FILE = 'D:/Programming/Hackathon/data/cleaned_data.csv'  # <--- RENAME this path to your actual file name
MODEL_OUTPUT_FILE = 'data/dropout_model.pkl'

# Define features and target based on the inspection of cleaned_data.csv
TARGET_COLUMN = 'dropout' 

CATEGORICAL_FEATURES = [
    'gender', 
    'department', 
    'scholarship', 
    'parental_education', 
    'extra_curricular',
    'sports_participation'
]

NUMERICAL_FEATURES = [
    'age', 
    'cgpa', 
    'family_income', 
    'past_failures', 
    'study_hours_per_week', 
    'assignments_submitted', 
    'projects_completed', 
    'total_activities', 
    'attendance_rate'  # This feature is now read directly from the CSV!
]

def train_and_save_model():
    if not os.path.exists(DATASET_FILE):
        print(f"❌ Error: Dataset file not found at {DATASET_FILE}. Please check and update the DATASET_FILE path.")
        return

    # 1. Load Data
    try:
        df = pd.read_csv(DATASET_FILE)
    except Exception as e:
        print(f"❌ Error loading CSV: {e}")
        return

    # 2. Data Preparation
    
    # Ensure all target values are integers (0 or 1)
    df[TARGET_COLUMN] = df[TARGET_COLUMN].astype(int)
    
    # Drop rows where the target is missing
    df = df.dropna(subset=[TARGET_COLUMN])
    
    # Select features
    X = df[CATEGORICAL_FEATURES + NUMERICAL_FEATURES]
    y = df[TARGET_COLUMN]

    # Convert object/string columns to string for consistent encoding
    for col in CATEGORICAL_FEATURES:
        X[col] = X[col].astype(str)

    # 3. Define Preprocessing Pipeline
    numerical_transformer = Pipeline(steps=[
        ('scaler', StandardScaler())
    ])

    categorical_transformer = Pipeline(steps=[
        ('onehot', OneHotEncoder(handle_unknown='ignore'))
    ])

    preprocessor = ColumnTransformer(
        transformers=[
            ('num', numerical_transformer, NUMERICAL_FEATURES),
            ('cat', categorical_transformer, CATEGORICAL_FEATURES)
        ],
        remainder='passthrough'
    )

    # 4. Model Pipeline
    model = Pipeline(steps=[
        ('preprocessor', preprocessor),
        ('smote', SMOTE(random_state=42)),
        ('classifier', RandomForestClassifier(n_estimators=100, random_state=42, class_weight='balanced'))
    ])

    # 5. Train Model
    print("Training model...")
    model.fit(X, y)
    print("Training complete.")

    # 6. Save Model
    with open(MODEL_OUTPUT_FILE, 'wb') as file:
        pickle.dump(model, file)
    print(f"✅ New model saved successfully to {MODEL_OUTPUT_FILE}. Restart Flask app to use the new model.")

if __name__ == '__main__':
    train_and_save_model()