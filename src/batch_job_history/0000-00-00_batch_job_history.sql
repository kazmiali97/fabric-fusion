-- Batch job history table (never pruned). Same schema as dashboard_jobs.
-- One row per batch; synced from dashboard_jobs on create/update.
CREATE TABLE IF NOT EXISTS batch_job_history (
    batch_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    progress INTEGER DEFAULT 0,
    user_email TEXT NOT NULL,
    model_image_name TEXT NOT NULL,
    model_image_path TEXT NOT NULL,
    model_image_url TEXT NOT NULL,
    swatch_image_name TEXT NOT NULL,
    swatch_image_path TEXT NOT NULL,
    swatch_image_url TEXT NOT NULL,
    cad_design_name TEXT NOT NULL,
    cad_design_path TEXT NOT NULL,
    cad_design_url TEXT NOT NULL,
    instructions TEXT,
    instruction_id INTEGER,
    quantity INTEGER NOT NULL,
    timeout_minutes INTEGER DEFAULT 4,
    generated_images TEXT,
    error_message TEXT,
    matrix_combinations TEXT,
    queue_position INTEGER,
    queued_at TEXT,
    started_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_batch_job_history_user_email ON batch_job_history(user_email);
CREATE INDEX IF NOT EXISTS idx_batch_job_history_status ON batch_job_history(status);
CREATE INDEX IF NOT EXISTS idx_batch_job_history_created_at ON batch_job_history(created_at);
