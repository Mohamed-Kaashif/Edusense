-- 004_extend_pose_labels.sql
ALTER TABLE Students_Encoding DROP CONSTRAINT IF EXISTS students_encoding_pose_label_check;
ALTER TABLE Students_Encoding ADD CONSTRAINT students_encoding_pose_label_check 
CHECK (pose_label IN ('front', 'left', 'right', 'up', 'down', 'other', 'representative', 'legacy', 'uploaded_image', 'additional'));
