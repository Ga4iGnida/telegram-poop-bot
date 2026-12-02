-- Owner-written notes about chat participants, fed into the AI prompt as a roster.
CREATE TABLE IF NOT EXISTS ai_people (
  chat_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  note TEXT NOT NULL,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (chat_id, user_id)
);
