-- Clipfinder warehouse tables.
-- Replace your_project with the GCP project id, then run this file in BigQuery.
-- The writer does not create tables. It only inserts, and only when export is on.

CREATE TABLE IF NOT EXISTS `your_project.clipfinder.transcripts` (
  run_id STRING NOT NULL,
  source STRING NOT NULL,
  title STRING,
  video_id STRING,
  transcript_source STRING,
  language STRING,
  segment_index INT64 NOT NULL,
  text STRING,
  start_seconds FLOAT64,
  end_seconds FLOAT64,
  ingested_at TIMESTAMP NOT NULL
)
PARTITION BY DATE(ingested_at)
CLUSTER BY run_id;

CREATE TABLE IF NOT EXISTS `your_project.clipfinder.candidates` (
  run_id STRING NOT NULL,
  candidate_index INT64 NOT NULL,
  start_seconds FLOAT64,
  end_seconds FLOAT64,
  duration_seconds FLOAT64,
  text STRING,
  selected BOOL,
  rank INT64,
  score FLOAT64,
  hook FLOAT64,
  self_contained FLOAT64,
  payoff FLOAT64,
  emotion FLOAT64,
  quotability FLOAT64,
  title STRING,
  reason STRING,
  scorer STRING,
  created_at TIMESTAMP NOT NULL
)
PARTITION BY DATE(created_at)
CLUSTER BY run_id;

-- Selected clips, one row per published cut. Scores stay on the candidate row.
CREATE OR REPLACE VIEW `your_project.clipfinder.clip_scores` AS
SELECT
  run_id,
  candidate_index,
  rank,
  start_seconds,
  end_seconds,
  duration_seconds,
  score,
  hook,
  self_contained,
  payoff,
  emotion,
  quotability,
  title,
  reason,
  scorer,
  text,
  created_at
FROM `your_project.clipfinder.candidates`
WHERE selected;
