-- idx_messages_created and idx_messages_chat_recent are redundant: the primary key
-- (chat_id, message_id) serves the same scans (verified with EXPLAIN QUERY PLAN),
-- and no query filters messages by created_at alone. Each extra index costs a
-- write on every saved message.
DROP INDEX IF EXISTS idx_messages_created;
DROP INDEX IF EXISTS idx_messages_chat_recent;
