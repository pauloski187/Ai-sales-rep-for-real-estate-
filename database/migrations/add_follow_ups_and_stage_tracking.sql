-- Lead stage tracking fields
ALTER TABLE leads
ADD COLUMN IF NOT EXISTS current_stage VARCHAR(30) DEFAULT 'new_inquiry' NOT NULL;

ALTER TABLE leads
ADD COLUMN IF NOT EXISTS stage_changed_at TIMESTAMP NULL;

ALTER TABLE leads
ADD COLUMN IF NOT EXISTS last_contact_at TIMESTAMP NULL;

ALTER TABLE leads
ADD COLUMN IF NOT EXISTS next_follow_up_at TIMESTAMP NULL;

-- Follow-ups table
CREATE TABLE IF NOT EXISTS follow_ups (
    id SERIAL PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    stage VARCHAR(30) NOT NULL,
    follow_up_type VARCHAR(30) NOT NULL,
    scheduled_at TIMESTAMP NOT NULL,
    sent_at TIMESTAMP NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    message_template VARCHAR(100) NOT NULL,
    metadata JSONB NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_follow_ups_lead_id ON follow_ups(lead_id);
CREATE INDEX IF NOT EXISTS idx_follow_ups_status ON follow_ups(status);
CREATE INDEX IF NOT EXISTS idx_follow_ups_scheduled_at ON follow_ups(scheduled_at);
