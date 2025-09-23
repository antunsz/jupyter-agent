-- Development data for Jupyter Agent 2
-- Only runs in development environment

-- Check if we're in development (this will be handled by environment)
-- This file provides sample data for development and testing

-- Sample users (password is "password123" hashed with SHA-256)
-- INSERT INTO users (username, password_hash, is_active) VALUES 
-- ('admin', '8ca6c6e6d5a5b8e6c2b7b0e5b9e1a5b8c6d6f5e2c1b0a9e8d7c6b5a4e3d2c1b0', TRUE),
-- ('developer', '8ca6c6e6d5a5b8e6c2b7b0e5b9e1a5b8c6d6f5e2c1b0a9e8d7c6b5a4e3d2c1b0', TRUE),
-- ('tester', '8ca6c6e6d5a5b8e6c2b7b0e5b9e1a5b8c6d6f5e2c1b0a9e8d7c6b5a4e3d2c1b0', TRUE);

-- This file is intentionally minimal to avoid conflicts with existing data
-- The migration script will handle importing existing JSON data

-- Function to create sample development user if no users exist
CREATE OR REPLACE FUNCTION create_dev_user_if_empty()
RETURNS VOID AS $$
BEGIN
    -- Only create if no users exist (fresh database)
    IF NOT EXISTS (SELECT 1 FROM users LIMIT 1) THEN
        INSERT INTO users (username, password_hash, is_active) VALUES 
        ('dev_user', 'ef92b778bafe771e89245b89ecbc08a44a4e166c06659911881f383d4473e94f', TRUE);
        
        -- Create default workspace for dev user
        INSERT INTO workspaces (name, description, owner_id, owner_username)
        SELECT 'Development Workspace', 'Default workspace for development', id, username
        FROM users WHERE username = 'dev_user';
        
        RAISE NOTICE 'Created development user: dev_user (password: secret123)';
    END IF;
END;
$$ LANGUAGE plpgsql;

-- Create development user only if database is empty
SELECT create_dev_user_if_empty();

-- Clean up function
DROP FUNCTION create_dev_user_if_empty();

COMMIT;
