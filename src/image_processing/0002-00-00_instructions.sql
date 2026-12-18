-- Create base instructions table
CREATE TABLE IF NOT EXISTS base_instructions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);

-- Create index for better performance
CREATE INDEX IF NOT EXISTS idx_base_instructions_title ON base_instructions(title);
CREATE INDEX IF NOT EXISTS idx_base_instructions_active ON base_instructions(is_active);
