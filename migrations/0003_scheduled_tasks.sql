-- Reminder queue drained by the per-minute Cron Trigger (see src/cron.ts).
CREATE TABLE IF NOT EXISTS scheduled_tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL,
  thread_id INTEGER,
  text TEXT NOT NULL,
  run_at INTEGER NOT NULL,
  created_by INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_due
  ON scheduled_tasks (status, run_at);
CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_author
  ON scheduled_tasks (created_by, status, run_at);
