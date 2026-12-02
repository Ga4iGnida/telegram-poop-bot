-- Rolling long-term memory: older chat messages are compacted into this row.
CREATE TABLE IF NOT EXISTS ai_chat_memory (
  chat_id INTEGER PRIMARY KEY,
  summary TEXT NOT NULL,
  covered_message_id INTEGER NOT NULL,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
