-- 003_add_faculty_name.sql
ALTER TABLE Master_Faculty ADD COLUMN IF NOT EXISTS name VARCHAR(255) NOT NULL DEFAULT 'Faculty Member';
