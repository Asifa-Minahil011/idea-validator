CREATE TABLE IF NOT EXISTS users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text UNIQUE NOT NULL,
  hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS profiles (
  user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  skills text[] NOT NULL DEFAULT '{}',
  hours_per_week int NOT NULL DEFAULT 10,
  weeks_available int NOT NULL DEFAULT 12,
  team_size int NOT NULL DEFAULT 1,
  compute text NOT NULL DEFAULT 'laptop',
  goal text NOT NULL DEFAULT 'course_project',
  interests text[] NOT NULL DEFAULT '{}',
  version int NOT NULL DEFAULT 1,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ideas (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title text NOT NULL,
  source text NOT NULL CHECK (source IN ('own', 'generated')),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS idea_versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  idea_id uuid NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
  version int NOT NULL,
  text text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (idea_id, version)
);

CREATE TABLE IF NOT EXISTS verdicts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  version_id uuid NOT NULL REFERENCES idea_versions(id) ON DELETE CASCADE,
  run_id text,
  verdict text NOT NULL CHECK (verdict IN ('GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE')),
  stability text,
  score numeric,
  confidence numeric,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS dimension_scores (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  verdict_id uuid NOT NULL REFERENCES verdicts(id) ON DELETE CASCADE,
  dimension text NOT NULL,
  score numeric,
  conf numeric,
  evidence jsonb NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS approvals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id text NOT NULL,
  action text NOT NULL,
  decision text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS traces_index (
  run_id text PRIMARY KEY,
  cost numeric NOT NULL DEFAULT 0,
  latency_ms int,
  status text NOT NULL DEFAULT 'running',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS conversations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  idea_id uuid REFERENCES ideas(id) ON DELETE CASCADE,
  turns jsonb NOT NULL DEFAULT '[]',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ideas_user ON ideas(user_id);
CREATE INDEX IF NOT EXISTS idx_versions_idea ON idea_versions(idea_id);
