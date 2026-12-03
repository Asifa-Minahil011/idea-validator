CREATE TABLE IF NOT EXISTS cards (
    id           text PRIMARY KEY,
    name         text NOT NULL,
    summary      text,
    problem      text,
    customer     text,
    niche_tags   text[] DEFAULT '{}',
    stage        text DEFAULT 'unknown',
    funding_usd  bigint,
    source       text NOT NULL,
    url          text NOT NULL UNIQUE,
    published_at date,
    fetched_at   date NOT NULL,
    text         text NOT NULL
);

CREATE TABLE IF NOT EXISTS card_sources (
    card_id    text REFERENCES cards(id),
    platform   text NOT NULL,
    url        text NOT NULL,
    fetched_at date NOT NULL,
    PRIMARY KEY (card_id, platform)
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id     serial PRIMARY KEY,
    source     text NOT NULL,
    records    int NOT NULL,
    added      int NOT NULL,
    dropped    int NOT NULL,
    started_at timestamptz DEFAULT now()
);

-- Keyword search (used by M6 /search)
ALTER TABLE cards ADD COLUMN IF NOT EXISTS tsv tsvector
  GENERATED ALWAYS AS (to_tsvector('english', coalesce(name,'') || ' ' || coalesce(text,''))) STORED;
CREATE INDEX IF NOT EXISTS cards_tsv_idx ON cards USING GIN (tsv);
