-- Unified per-message conversation log (email + chat) for each lead.

CREATE TABLE IF NOT EXISTS conversation_messages (
  id INTEGER PRIMARY KEY,
  lead_id INTEGER NOT NULL,
  type VARCHAR(50) NOT NULL,       -- email_inbound, email_outbound, chat
  channel VARCHAR(50) NOT NULL,    -- gmail, website, sms
  direction VARCHAR(20) NOT NULL,  -- inbound, outbound
  sender VARCHAR(20) NOT NULL,     -- lead, ai, agent
  subject TEXT NULL,
  content TEXT NOT NULL,
  metadata JSON NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_conversation_messages_lead_id ON conversation_messages (lead_id);
CREATE INDEX IF NOT EXISTS ix_conversation_messages_created_at ON conversation_messages (created_at);

