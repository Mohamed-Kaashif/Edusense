-- 002_add_profile_image.sql
ALTER TABLE Master_Student ADD COLUMN IF NOT EXISTS profile_image_path TEXT;
