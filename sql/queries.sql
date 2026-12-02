-- A few questions the tables can answer once more than one video has been scored.
-- Replace your_project before running.

-- Strongest selected clips from the last 30 days.
SELECT
  title,
  score,
  hook,
  payoff,
  start_seconds,
  end_seconds,
  run_id
FROM `your_project.clipfinder.clip_scores`
WHERE created_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
ORDER BY score DESC
LIMIT 50;

-- Opens that hook and then fail to land. Rewrite the ending, not the opening.
SELECT
  run_id,
  title,
  hook,
  payoff,
  text
FROM `your_project.clipfinder.clip_scores`
WHERE hook >= 0.7
  AND payoff <= 0.4
ORDER BY hook - payoff DESC;

-- Which scorer is actually shipping, and how the two scales compare.
SELECT
  scorer,
  COUNT(*) AS clips,
  AVG(score) AS avg_score,
  AVG(hook) AS avg_hook,
  AVG(payoff) AS avg_payoff
FROM `your_project.clipfinder.clip_scores`
GROUP BY scorer
ORDER BY clips DESC;
