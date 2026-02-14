CREATE TABLE IF NOT EXISTS ai_actions (
    id SERIAL PRIMARY KEY,
    lead_id INTEGER REFERENCES leads(id),
    action_type VARCHAR(50) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'scheduled',
    scheduled_time TIMESTAMP,
    completed_time TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ai_actions_status ON ai_actions(status);
CREATE INDEX IF NOT EXISTS idx_ai_actions_time ON ai_actions(completed_time DESC);
