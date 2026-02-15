-- Agent profile (single-row per instance) for agent personal/contact info and settings.

CREATE TABLE IF NOT EXISTS agent_profiles (
  id INTEGER PRIMARY KEY,
  user_id INTEGER UNIQUE NULL,

  full_name VARCHAR(255) DEFAULT '',
  title VARCHAR(255) DEFAULT 'Real Estate Agent',
  license_number VARCHAR(100) NULL,
  agency_name VARCHAR(255) NULL,
  photo_url TEXT NULL,

  email VARCHAR(255) NULL,
  phone VARCHAR(50) NULL,
  office_phone VARCHAR(50) NULL,
  whatsapp VARCHAR(50) NULL,

  linkedin_url TEXT NULL,
  instagram_url TEXT NULL,
  twitter_url TEXT NULL,
  facebook_url TEXT NULL,

  bio TEXT NULL,

  ai_settings JSON NULL,
  notification_settings JSON NULL,

  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

