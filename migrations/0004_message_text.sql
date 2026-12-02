-- Chat history with text, used as LLM memory later. Rows are capped per chat in saveMessage().
ALTER TABLE messages ADD COLUMN text TEXT;
ALTER TABLE messages ADD COLUMN display_name TEXT;
