-- Store bot replies alongside user messages so the AI keeps its own context.
ALTER TABLE messages ADD COLUMN role TEXT NOT NULL DEFAULT 'user';

CREATE INDEX IF NOT EXISTS idx_messages_chat_recent
  ON messages (chat_id, message_id DESC);
