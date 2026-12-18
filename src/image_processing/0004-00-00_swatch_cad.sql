-- Create swatch_cad_combos table
CREATE TABLE IF NOT EXISTS swatch_cad_combos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    swatch_image_path TEXT NOT NULL,
    swatch_image_url TEXT NOT NULL,
    cad_image_path TEXT,
    cad_image_url TEXT,
    swatch_file_size INTEGER,
    cad_file_size INTEGER,
    swatch_mime_type TEXT,
    cad_mime_type TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);

-- Create indexes for better performance
CREATE INDEX IF NOT EXISTS idx_swatch_cad_name ON swatch_cad_combos(name);
CREATE INDEX IF NOT EXISTS idx_swatch_cad_active ON swatch_cad_combos(is_active);
CREATE INDEX IF NOT EXISTS idx_swatch_cad_created ON swatch_cad_combos(created_at);
