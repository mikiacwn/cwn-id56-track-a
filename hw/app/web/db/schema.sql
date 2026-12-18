-- BloodCount schema (DESIGN.md §2, §6) · ไม่ใช้ float: ทุกตัวเลขเป็น INTEGER/BIGINT
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS users (
  id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('staff','reviewer','admin')),
  unit          TEXT CHECK (unit IN ('U1','U2'))
);

CREATE TABLE IF NOT EXISTS batches (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    INTEGER NOT NULL REFERENCES users(id),
  unit       TEXT,
  urgent     BOOLEAN NOT NULL DEFAULT false,
  size       INTEGER NOT NULL CHECK (size BETWEEN 1 AND 30),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS items (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  batch_id        UUID NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
  unit            TEXT,
  urgent          BOOLEAN NOT NULL DEFAULT false,
  enqueue_order   INTEGER NOT NULL,
  filename        TEXT NOT NULL,
  file_path       TEXT NOT NULL,
  size_bytes      INTEGER NOT NULL,
  status          TEXT NOT NULL DEFAULT 'QUEUED'
                  CHECK (status IN ('QUEUED','PROCESSING','OK','WARN','ALERT','INVALID','ERROR')),
  original_status TEXT,
  rbc             INTEGER,
  wbc             INTEGER,
  plt             INTEGER,
  raw             JSONB,
  attempts        INTEGER NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
  seq             INTEGER,
  upstream        TEXT,
  request_id      TEXT,
  last_error      TEXT,
  lease_until     TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  picked_at       TIMESTAMPTZ,
  finished_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS items_pick_idx ON items (status, urgent, created_at, enqueue_order);
CREATE INDEX IF NOT EXISTS items_unit_idx ON items (unit, created_at);
CREATE INDEX IF NOT EXISTS items_batch_idx ON items (batch_id);
CREATE INDEX IF NOT EXISTS items_lease_idx ON items (lease_until) WHERE status = 'PROCESSING';

-- outbox: งานรอส่งไป upstream (1 แถวต่อ 1 item) เขียนใน transaction เดียวกับ INSERT items
CREATE TABLE IF NOT EXISTS outbox (
  id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  item_id      UUID NOT NULL UNIQUE REFERENCES items(id) ON DELETE CASCADE,
  urgent       BOOLEAN NOT NULL DEFAULT false,
  state        TEXT NOT NULL DEFAULT 'PENDING' CHECK (state IN ('PENDING','CLAIMED','DONE','FAILED')),
  attempts     INTEGER NOT NULL DEFAULT 0,
  lease_until  TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  processed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS outbox_pending_idx ON outbox (state, urgent, id);

CREATE TABLE IF NOT EXISTS overrides (
  id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  item_id     UUID NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  reviewer_id INTEGER NOT NULL REFERENCES users(id),
  old_status  TEXT NOT NULL,
  new_status  TEXT NOT NULL,
  reason      TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- dispatcher_state: แถวเดียว id = 1 · advisory lock key 56 ใช้ใน dispatcher/submit (G6)
CREATE TABLE IF NOT EXISTS dispatcher_state (
  id                 INTEGER PRIMARY KEY CHECK (id = 1),
  paused             BOOLEAN NOT NULL DEFAULT false,
  consecutive_urgent INTEGER NOT NULL DEFAULT 0,
  next_seq           INTEGER NOT NULL DEFAULT 1
);
INSERT INTO dispatcher_state (id, paused, consecutive_urgent, next_seq)
VALUES (1, false, 0, 1) ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS upstream_stats (
  upstream         TEXT PRIMARY KEY,
  response_count   INTEGER NOT NULL DEFAULT 0,
  last_response_at TIMESTAMPTZ,
  last_ok_at       TIMESTAMPTZ,
  last_fail_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit (
  id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id    INTEGER REFERENCES users(id),
  action     TEXT NOT NULL,
  item_id    UUID,
  detail     JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_created_idx ON audit (created_at);
