-- 006_setup_e2.sql
-- Create initial model version for ArcFace (buffalo_l)
INSERT INTO model_versions (
    name, 
    embedding_dimensions, 
    geometry_dimensions, 
    model_file_hash, 
    notes
) VALUES (
    'insightface_buffalo_l_v1', 
    512, 
    5, 
    'insightface-native-112x112', 
    'ArcFace model pack buffalo_l, 5-D dlib geometry v1 pose-variant, onnxruntime-cpu'
);

-- Alter geometry_features column to enforce the 5-D vector length
ALTER TABLE students_encoding ALTER COLUMN geometry_features TYPE vector(5);
