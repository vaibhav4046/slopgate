-- SlopGate Postgres schema (pgvector). Run on first boot via compose.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  report_text TEXT NOT NULL,
  repo_url TEXT NOT NULL,
  commit TEXT,
  verdict TEXT NOT NULL,
  confidence REAL,
  evidence JSONB,
  receipt JSONB,
  embedding vector(384),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS reports_embedding_idx
  ON reports USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS reports_verdict_idx ON reports (verdict);
CREATE INDEX IF NOT EXISTS reports_created_idx ON reports (created_at DESC);
