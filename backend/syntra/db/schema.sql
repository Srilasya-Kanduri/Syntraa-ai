-- SYNTRA schema (SQLite). Kept to portable SQL so PostgreSQL can be introduced later.
-- Every event-data table carries workspace_id: that column is the isolation boundary.

CREATE TABLE IF NOT EXISTS workspaces (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, organisation TEXT NOT NULL,
  event_type TEXT NOT NULL, description TEXT NOT NULL,
  start_date TEXT NOT NULL, end_date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS venues (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  name TEXT NOT NULL, capacity INTEGER NOT NULL, equipment TEXT NOT NULL,   -- JSON array
  open_time TEXT NOT NULL, close_time TEXT NOT NULL                          -- HH:MM
);
CREATE TABLE IF NOT EXISTS teams (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  name TEXT NOT NULL, required_size INTEGER NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending','confirmed','rejected'))
);
CREATE TABLE IF NOT EXISTS events (        -- competitions, talks, workshops, presentations
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  name TEXT NOT NULL, category TEXT NOT NULL, expected_participants INTEGER NOT NULL,
  equipment TEXT NOT NULL, duration_min INTEGER NOT NULL,
  team_id TEXT REFERENCES teams(id),
  venue_id TEXT REFERENCES venues(id), start_time TEXT, end_time TEXT       -- NULL = not decided
);
CREATE TABLE IF NOT EXISTS people (        -- judges, speakers, mentors, volunteers
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  name TEXT NOT NULL, kind TEXT NOT NULL,
  available_from TEXT NOT NULL, available_to TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assignments (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  event_id TEXT NOT NULL REFERENCES events(id), person_id TEXT NOT NULL REFERENCES people(id),
  role TEXT NOT NULL, UNIQUE (event_id, person_id, role)
);
CREATE TABLE IF NOT EXISTS participants (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  name TEXT NOT NULL, email TEXT, phone TEXT, college TEXT,
  team_id TEXT REFERENCES teams(id)
);
CREATE TABLE IF NOT EXISTS registrations (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  participant_id TEXT NOT NULL REFERENCES participants(id),
  event_id TEXT NOT NULL REFERENCES events(id),
  status TEXT NOT NULL CHECK (status IN ('pending','confirmed','rejected'))
);
CREATE TABLE IF NOT EXISTS submissions (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  team_id TEXT NOT NULL REFERENCES teams(id), problem_statement TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending','submitted')), link TEXT
);
CREATE TABLE IF NOT EXISTS checklist (     -- organiser to-do items
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  title TEXT NOT NULL, owner TEXT NOT NULL, due_date TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('open','in_progress','done'))
);
CREATE TABLE IF NOT EXISTS announcements (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  title TEXT NOT NULL, body TEXT NOT NULL, audience TEXT NOT NULL,
  recipient_count INTEGER NOT NULL, send_at TEXT,
  delivery_status TEXT NOT NULL,           -- published / queued_not_sent (no sending integration)
  created_at TEXT NOT NULL
);

-- ---------------------------------------------------------------- execution history
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, command TEXT NOT NULL,
  status TEXT NOT NULL, plan TEXT, result TEXT, error TEXT, model TEXT,
  input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS agent_tasks (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), task_key TEXT NOT NULL,
  agent TEXT NOT NULL, instruction TEXT NOT NULL, depends_on TEXT NOT NULL,
  input_context TEXT, output TEXT, status TEXT NOT NULL, error TEXT,
  created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS tool_calls (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL, task_id TEXT NOT NULL, agent TEXT NOT NULL,
  tool TEXT NOT NULL, arguments TEXT NOT NULL, result TEXT NOT NULL,
  status TEXT NOT NULL,                    -- ok / error / pending_approval
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_events (    -- append-only stream that drives the Theatre
  seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
  type TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, run_id TEXT, task_id TEXT, agent TEXT NOT NULL,
  tool TEXT NOT NULL, arguments TEXT NOT NULL, original_arguments TEXT,
  summary TEXT NOT NULL, reason TEXT NOT NULL,
  status TEXT NOT NULL,                    -- pending / executing / executed / rejected / failed
  decided_by TEXT, decided_at TEXT, outcome TEXT, created_at TEXT NOT NULL
);
-- At most one open proposal for the same operation.
CREATE UNIQUE INDEX IF NOT EXISTS uniq_pending_approval
  ON approvals (workspace_id, tool, arguments) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT NOT NULL, actor TEXT NOT NULL,
  action TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_events ON run_events (run_id, seq);
