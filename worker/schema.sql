CREATE TABLE IF NOT EXISTS highlight_flags (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_id TEXT NOT NULL,
  set_number INTEGER NOT NULL,
  event_id TEXT NOT NULL,
  current_player_id TEXT NOT NULL,
  current_category TEXT NOT NULL,
  current_outcome TEXT NOT NULL,
  timestamp_sec REAL NOT NULL,
  issue_type TEXT NOT NULL,
  suggested_player_id TEXT,
  note TEXT NOT NULL,
  reported_by TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  resolution_note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_flags_status ON highlight_flags(status);
CREATE INDEX IF NOT EXISTS idx_flags_match_event ON highlight_flags(match_id, event_id);
