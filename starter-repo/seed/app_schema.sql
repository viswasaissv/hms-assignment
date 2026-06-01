-- Application tables: property config, idempotency, events, queue
-- Run after schema.sql + data.sql

CREATE TABLE IF NOT EXISTS property_config (
  property_id TEXT PRIMARY KEY REFERENCES properties(property_id),
  name TEXT,
  language TEXT DEFAULT 'en',
  config JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS processed_messages (
  message_id TEXT PRIMARY KEY,
  property_id TEXT NOT NULL REFERENCES properties(property_id),
  guest_id TEXT,
  intent TEXT,
  confidence FLOAT,
  status TEXT NOT NULL,
  response JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS events (
  event_id TEXT PRIMARY KEY,
  property_id TEXT NOT NULL REFERENCES properties(property_id),
  event_type TEXT NOT NULL,
  payload JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_events_property ON events(property_id, created_at DESC);

CREATE TABLE IF NOT EXISTS queue_jobs (
  job_id TEXT PRIMARY KEY,
  property_id TEXT NOT NULL REFERENCES properties(property_id),
  job_type TEXT NOT NULL,
  payload JSONB DEFAULT '{}',
  status TEXT DEFAULT 'pending',
  attempts INT DEFAULT 0,
  last_error TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  processed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_queue_pending ON queue_jobs(status, created_at) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS classify_metrics (
  id SERIAL PRIMARY KEY,
  message_id TEXT,
  latency_ms FLOAT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Bootstrap property_config rows for seeded tenants
INSERT INTO property_config (property_id, name, language, config)
SELECT property_id, name, 'en', '{}'::jsonb FROM properties
ON CONFLICT (property_id) DO NOTHING;
