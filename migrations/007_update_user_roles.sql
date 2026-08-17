-- 007_update_user_roles.sql
-- Safely convert any existing test faculty to teacher
UPDATE users SET role = 'teacher' WHERE role = 'faculty';

-- Update the constraint
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check 
    CHECK (role IN ('student', 'teacher', 'hod', 'principal'));
