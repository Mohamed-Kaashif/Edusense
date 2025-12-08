# --- encode_faces.py ---

import face_recognition
import pandas as pd
import os

MASTER_FILE = 'data/students_master.csv'
IMAGES_DIR = 'D:/Programming/EduSense/data/images/'

def generate_and_update_encodings():
    """
    Reads images from the 'images' folder, computes their face encodings,
    and updates the master CSV file.
    """
    try:
        master_df = pd.read_csv(MASTER_FILE)
    except FileNotFoundError:
        print("Error: students_master.csv not found. Run app.py once to generate it.")
        return

    # Create a list to hold all student IDs with their new encodings
    new_encodings = []

    for filename in os.listdir(IMAGES_DIR):
        if filename.endswith((".jpg", ".jpeg", ".png")):
            # Extract student ID from the filename (e.g., S1001.jpg -> S1001)
            student_id = os.path.splitext(filename)[0]
            image_path = os.path.join(IMAGES_DIR, filename)
            
            print(f"Processing {student_id}...")

            # 1. Load the image
            image = face_recognition.load_image_file(image_path)
            
            # 2. Extract face encodings (dlib 128-vector)
            encodings = face_recognition.face_encodings(image)

            if len(encodings) > 0:
                # Use the first face found
                encoding = encodings[0].tolist() 
                new_encodings.append({'student_id': student_id, 'face_encoding': encoding})
            else:
                print(f"Warning: No face found in {filename}. Skipping.")

    if not new_encodings:
        print("No faces were successfully encoded.")
        return
        
    # --- Update DataFrame ---
    encoding_df = pd.DataFrame(new_encodings)
    
    # Merge new encodings into the existing master DataFrame
    # Note: 'face_encoding' is currently just a placeholder string in your CSV
    master_df = master_df.drop(columns=['face_encoding'], errors='ignore') 
    master_df = master_df.merge(encoding_df, on='student_id', how='left')
    
    # Fill NaN face_encodings with an empty list/placeholder for students without images
    master_df['face_encoding'] = master_df['face_encoding'].apply(
        lambda x: x if isinstance(x, list) else []
    )

    # Save the updated DataFrame back to the master file
    master_df.to_csv(MASTER_FILE, index=False)
    print(f"✅ Successfully updated {len(new_encodings)} student encodings in {MASTER_FILE}.")


if __name__ == '__main__':
    generate_and_update_encodings()