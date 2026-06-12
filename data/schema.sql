CREATE TABLE IF NOT EXISTS moderation_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp        DATETIME DEFAULT CURRENT_TIMESTAMP,
    session_id       TEXT,                  -- Browser session identifier for grouping
    user_text        TEXT NOT NULL,
    context_window   TEXT,                  -- JSON-serialised last-N messages
    toxicity_score   REAL,                  -- Model confidence float (0.0 – 1.0)
    xai_reason       TEXT,                  -- Explainable AI reasoning snippet
    ai_action        TEXT,                  -- 'Allowed' | 'Flagged' | 'Flagged_But_Overridden'
    moderator_status TEXT DEFAULT 'Pending' -- 'Pending' | 'Confirmed_Hate' | 'False_Positive' | 'Overridden_by_User'
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_moderator_status ON moderation_logs (moderator_status);
CREATE INDEX IF NOT EXISTS idx_timestamp        ON moderation_logs (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_session_id       ON moderation_logs (session_id);
CREATE INDEX IF NOT EXISTS idx_toxicity_score   ON moderation_logs (toxicity_score DESC);
