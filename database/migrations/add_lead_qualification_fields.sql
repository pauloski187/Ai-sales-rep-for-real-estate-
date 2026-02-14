-- Add lead qualification fields for scoring and follow-up workflow
ALTER TABLE leads
ADD COLUMN IF NOT EXISTS qualification_score INTEGER DEFAULT 0;

ALTER TABLE leads
ADD COLUMN IF NOT EXISTS temperature VARCHAR(20) DEFAULT 'cold' NOT NULL;

ALTER TABLE leads
ADD COLUMN IF NOT EXISTS qualification_status VARCHAR(30) DEFAULT 'unqualified' NOT NULL;

ALTER TABLE leads
ADD COLUMN IF NOT EXISTS missing_info JSONB;
