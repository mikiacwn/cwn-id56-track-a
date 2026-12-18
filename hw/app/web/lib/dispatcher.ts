/**
 * BloodCount · Outbox Dispatcher (DESIGN.md §3 · §4 · §6 · G3–G6) + telemetry
 *
 * - `items` is the Outbox (DESIGN §2). A claim runs in one transaction:
 *   `pg_advisory_xact_lock(56)` → `dispatcher_state FOR UPDATE` → pick the
 *   oldest item of the chosen lane with `FOR UPDATE SKIP LOCKED LIMIT 1` →
 *   `PROCESSING · seq = next_seq · attempts = 1 · picked_at · lease_until`.
 *   The HTTP call happens after COMMIT, outside the transaction (§6.3).
 * - G4: at most MAX_URGENT_STREAK (4) urgent claims in a row while a normal
 *   item waits; `seq` is assigned once, on the first claim, and kept on retry.
 * - G5: up to MAX_ATTEMPTS (3) sends with `X-Attempt: 1|2|3`, then ERROR.
 * - G6: `admitBatch()` takes advisory lock 56 inside the caller's transaction,
 *   counts P and returns 429 + Retry-After (§6.2) via `queueFullResponse()`.
 * - Crash recovery: PROCESSING items whose `lease_until` has passed are taken
 *   back (`FOR UPDATE SKIP LOCKED`); the lost send counts as a failed attempt.
 * - Telemetry: every HTTP answer updates `upstream_stats` from `X-Upstream`
 *   (§6.5); `getTelemetry()` returns pending + up/down rows for /telemetry.
 *
 * Every threshold comes from `./rules` (BUG_MODE lives there only).
 *
 * Start it once per web process, e.g. in `web/instrumentation.ts`:
 *   export async function register() {
 *     if (process.env.NEXT_RUNTIME === 'nodejs') {
 *       const { startDispatcher } = await import('./lib/dispatcher');
 *       startDispatcher();
 *     }
 *   }
 * `ensureDispatcherStarted()` is idempotent and safe to call from any API route.
 */

import { readFile } from 'node:fs/promises';
import {
  ATTEMPT_TIMEOUT_MS,
  MAX_ATTEMPTS,
  MAX_URGENT_STREAK,
  evaluateStatus,
  normalQueueAccepts,
  retryAfterSeconds,
  type Counts,
  type FinalStatus,
} from './rules';

/* ------------------------------------------------------------------ */
/* Constants                                                           */
/* ------------------------------------------------------------------ */

/** Advisory lock key shared by submit (G6) and claim (G4) · DESIGN §6.2. */
export const ADVISORY_LOCK_KEY = 56;
/** Lease per attempt: the HTTP timeout plus a margin. */
export const LEASE_MS = ATTEMPT_TIMEOUT_MS + 15_000;
export const PAUSED_POLL_MS = 100; // §6.3 step 1
export const IDLE_POLL_MS = 200;
/** เวลารอก่อนส่งซ้ำ (G5): หลังครั้งที่ 1 ล้มรอ 2 วินาที · หลังครั้งที่ 2 รอ 4 วินาที
 *  นานกว่า fail_timeout 5s ของ NGINX เพื่อให้ upstream ที่เพิ่งกลับมาถูกลองใหม่ก่อนครั้งสุดท้าย */
export const RETRY_BACKOFF_MS = [2_000, 4_000] as const;
export function retryDelayMs(failedAttempt: number): number {
  return RETRY_BACKOFF_MS[Math.min(Math.max(failedAttempt, 1), RETRY_BACKOFF_MS.length) - 1];
}
/** §6.5: an upstream with no answer for 30 s while another has one is `down`. */
export const UPSTREAM_SILENT_MS = 30_000;
export const DEFAULT_WORKERS = 4;
export const PENDING_STATUSES = ['QUEUED', 'PROCESSING'] as const;

/* ------------------------------------------------------------------ */
/* Minimal DB interface (node-postgres Pool / PoolClient satisfy it)   */
/* ------------------------------------------------------------------ */

export interface QueryResultLike<R = any> {
  rows: R[];
  rowCount: number | null;
}
export interface Queryable {
  query<R = any>(text: string, values?: unknown[]): Promise<QueryResultLike<R>>;
}
export interface DbClient extends Queryable {
  release(err?: unknown): void;
}
export interface DbPool extends Queryable {
  connect(): Promise<DbClient>;
}

type G = typeof globalThis & {
  __bcDispatcherPool?: DbPool;
  __bcDispatcherPoolPromise?: Promise<DbPool>;
  __bcDispatcher?: DispatcherHandle;
};
const g = globalThis as G;

/** Share the web app's pool instead of creating a second one (optional). */
export function setDispatcherPool(pool: DbPool): void {
  g.__bcDispatcherPool = pool;
}

export async function getPool(): Promise<DbPool> {
  if (g.__bcDispatcherPool) return g.__bcDispatcherPool;
  if (!g.__bcDispatcherPoolPromise) {
    g.__bcDispatcherPoolPromise = (async () => {
      // Loaded lazily so the pure helpers (and their unit tests) need no `pg`.
      // @ts-ignore -- `pg` types are optional here
      const mod: any = await import('pg');
      const Pool = mod.Pool ?? mod.default?.Pool;
      const pool: DbPool = new Pool({
        connectionString: process.env.DATABASE_URL,
        max: Number(process.env.DISPATCHER_DB_POOL ?? 8),
      });
      (pool as any).on?.('error', (e: unknown) => log('pool error', e));
      g.__bcDispatcherPool = pool;
      return pool;
    })();
  }
  return g.__bcDispatcherPoolPromise;
}

async function inTx<T>(pool: DbPool, fn: (c: DbClient) => Promise<T>): Promise<T> {
  const c = await pool.connect();
  try {
    await c.query('BEGIN');
    const out = await fn(c);
    await c.query('COMMIT');
    return out;
  } catch (e) {
    try {
      await c.query('ROLLBACK');
    } catch {
      /* connection already broken */
    }
    throw e;
  } finally {
    c.release();
  }
}

function log(...args: unknown[]): void {
  if (process.env.DISPATCHER_SILENT === '1') return;
  console.log('[dispatcher]', ...args);
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/* ------------------------------------------------------------------ */
/* G4 · lane choice (pure)                                             */
/* ------------------------------------------------------------------ */

export type Lane = 'urgent' | 'normal';

export interface LaneInput {
  consecutiveUrgent: number;
  urgentWaiting: boolean;
  normalWaiting: boolean;
}

/**
 * DESIGN §6.3 steps 2–4: a normal item waits and the urgent streak has
 * reached 4 → normal; otherwise urgent first, normal when no urgent waits.
 */
export function chooseLane({ consecutiveUrgent, urgentWaiting, normalWaiting }: LaneInput): Lane | null {
  if (normalWaiting && consecutiveUrgent >= MAX_URGENT_STREAK) return 'normal';
  if (urgentWaiting) return 'urgent';
  if (normalWaiting) return 'normal';
  return null;
}

/** New `consecutive_urgent` after claiming from `lane`. */
export function nextStreak(lane: Lane, consecutiveUrgent: number): number {
  return lane === 'urgent' ? consecutiveUrgent + 1 : 0;
}

/**
 * Order in which a fixed queue would be claimed (no new arrivals). Pure
 * mirror of `claimNext()` used by tests and for documentation.
 */
export function planClaimOrder<T extends { urgent: boolean }>(queue: readonly T[], startStreak = 0): T[] {
  const urgent = queue.filter((q) => q.urgent);
  const normal = queue.filter((q) => !q.urgent);
  const out: T[] = [];
  let streak = startStreak;
  for (;;) {
    const lane = chooseLane({ consecutiveUrgent: streak, urgentWaiting: urgent.length > 0, normalWaiting: normal.length > 0 });
    if (!lane) return out;
    out.push((lane === 'urgent' ? urgent : normal).shift()!);
    streak = nextStreak(lane, streak);
  }
}

/* ------------------------------------------------------------------ */
/* G6 · queue cap + 429 (pure + transactional)                         */
/* ------------------------------------------------------------------ */

export type Admission =
  | { ok: true; pending: number | null }
  | { ok: false; status: 429; pending: number; retryAfter: number; message: string };

/** G6 decision for a batch of n given P normal items pending. Urgent batches always pass. */
export function capDecision(pending: number, n: number, urgent: boolean): Admission {
  if (urgent) return { ok: true, pending: null };
  if (normalQueueAccepts(pending, n)) return { ok: true, pending };
  const retryAfter = retryAfterSeconds(pending, n);
  return {
    ok: false,
    status: 429,
    pending,
    retryAfter,
    message: `คิวงานปกติเต็ม (รอ ${pending} รายการ) กรุณาส่งใหม่ในอีก ${retryAfter} วินาที`,
  };
}

/** P = normal items QUEUED + PROCESSING (system-wide). */
export async function countNormalPending(db: Queryable): Promise<number> {
  const r = await db.query<{ p: number }>(
    `SELECT count(*)::int AS p FROM items WHERE urgent = false AND status IN ('QUEUED','PROCESSING')`,
  );
  return Number(r.rows[0]?.p ?? 0);
}

/**
 * DESIGN §6.2 steps 1–3. Call inside the submit transaction (after BEGIN,
 * before INSERT). The advisory lock is held until COMMIT/ROLLBACK, so two
 * units cannot count P at the same time. On `{ ok: false }` the caller must
 * ROLLBACK and return `queueFullResponse(result)`.
 */
export async function admitBatch(tx: Queryable, opts: { urgent: boolean; n: number }): Promise<Admission> {
  await tx.query('SELECT pg_advisory_xact_lock($1)', [ADVISORY_LOCK_KEY]);
  if (opts.urgent) return { ok: true, pending: null };
  const pending = await countNormalPending(tx);
  return capDecision(pending, opts.n, false);
}

/** HTTP 429 with `Retry-After` (seconds) and the `submit-error` text. */
export function queueFullResponse(a: { retryAfter: number; message?: string; pending?: number }): Response {
  const message = a.message ?? `คิวงานปกติเต็ม กรุณาส่งใหม่ในอีก ${a.retryAfter} วินาที`;
  return new Response(JSON.stringify({ error: message, retryAfter: a.retryAfter }), {
    status: 429,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Retry-After': String(a.retryAfter),
    },
  });
}

/* ------------------------------------------------------------------ */
/* Claim (G4) and lease recovery                                       */
/* ------------------------------------------------------------------ */

export interface Job {
  id: string;
  filename: string;
  filePath: string;
  urgent: boolean;
  seq: number;
  attempt: number; // 1..3 · value sent in X-Attempt
}

interface ItemRow {
  id: string;
  filename: string;
  file_path: string;
  urgent: boolean;
  seq: number;
  attempts: number;
}

const toJob = (r: ItemRow): Job => ({
  id: r.id,
  filename: r.filename,
  filePath: r.file_path,
  urgent: r.urgent,
  seq: Number(r.seq),
  attempt: Number(r.attempts),
});

function pickSql(urgent: boolean): string {
  return `SELECT id FROM items
           WHERE status = 'QUEUED' AND urgent = ${urgent ? 'true' : 'false'}
           ORDER BY created_at, enqueue_order, id
           FOR UPDATE SKIP LOCKED
           LIMIT 1`;
}

export type ClaimResult = { kind: 'job'; job: Job } | { kind: 'paused' } | { kind: 'empty' };

/** DESIGN §6.3 claim transaction. */
export async function claimNext(pool: DbPool): Promise<ClaimResult> {
  return inTx(pool, async (c) => {
    await c.query('SELECT pg_advisory_xact_lock($1)', [ADVISORY_LOCK_KEY]);
    const st = await c.query<{ paused: boolean; consecutive_urgent: number }>(
      `SELECT paused, consecutive_urgent FROM dispatcher_state WHERE id = 1 FOR UPDATE`,
    );
    if (st.rows.length === 0) {
      await c.query(
        `INSERT INTO dispatcher_state (id, paused, consecutive_urgent, next_seq) VALUES (1, false, 0, 1)
         ON CONFLICT (id) DO NOTHING`,
      );
      return { kind: 'empty' } as const;
    }
    if (st.rows[0].paused) return { kind: 'paused' } as const;
    const streak = Number(st.rows[0].consecutive_urgent);

    const w = await c.query<{ u: boolean; n: boolean }>(
      `SELECT EXISTS (SELECT 1 FROM items WHERE status = 'QUEUED' AND urgent = true)  AS u,
              EXISTS (SELECT 1 FROM items WHERE status = 'QUEUED' AND urgent = false) AS n`,
    );
    const lane = chooseLane({ consecutiveUrgent: streak, urgentWaiting: w.rows[0].u, normalWaiting: w.rows[0].n });
    if (!lane) return { kind: 'empty' } as const;

    let usedLane: Lane = lane;
    let picked = await c.query<{ id: string }>(pickSql(lane === 'urgent'));
    if (picked.rows.length === 0) {
      // Only possible when the row is locked by someone else; fall back to the other lane.
      usedLane = lane === 'urgent' ? 'normal' : 'urgent';
      picked = await c.query<{ id: string }>(pickSql(usedLane === 'urgent'));
      if (picked.rows.length === 0) return { kind: 'empty' } as const;
    }

    const s = await c.query<{ seq: number }>(
      `UPDATE dispatcher_state
          SET next_seq = next_seq + 1, consecutive_urgent = $1
        WHERE id = 1
        RETURNING next_seq - 1 AS seq`,
      [nextStreak(usedLane, streak)],
    );
    const row = await c.query<ItemRow>(
      `UPDATE items
          SET status = 'PROCESSING', seq = $2, attempts = 1, picked_at = now(),
              lease_until = now() + ($3::int * interval '1 millisecond')
        WHERE id = $1
        RETURNING id, filename, file_path, urgent, seq, attempts`,
      [picked.rows[0].id, s.rows[0].seq, LEASE_MS],
    );
    await syncOutbox(c, picked.rows[0].id, 'CLAIMED', 1);
    return { kind: 'job', job: toJob(row.rows[0]) } as const;
  });
}

/**
 * Take back one PROCESSING item whose lease has expired (worker/process died
 * mid-send). The lost send counts as a failed attempt: attempts < 3 → resend
 * with the next X-Attempt (same seq, no G4 claim); attempts = 3 → ERROR.
 */
export async function recoverExpired(pool: DbPool): Promise<Job | null> {
  for (;;) {
    const res = await inTx(pool, async (c) => {
      const r = await c.query<ItemRow>(
        `SELECT id, filename, file_path, urgent, seq, attempts FROM items
          WHERE status = 'PROCESSING' AND lease_until < now()
          ORDER BY lease_until
          FOR UPDATE SKIP LOCKED
          LIMIT 1`,
      );
      if (r.rows.length === 0) return null;
      const it = r.rows[0];
      if (Number(it.attempts) >= MAX_ATTEMPTS) {
        await c.query(
          `UPDATE items SET status = 'ERROR', original_status = 'ERROR', finished_at = now(),
                  lease_until = NULL, last_error = coalesce(last_error, 'lease expired')
            WHERE id = $1`,
          [it.id],
        );
        await syncOutbox(c, it.id, 'FAILED', Number(it.attempts));
        return 'ended' as const;
      }
      const u = await c.query<ItemRow>(
        `UPDATE items SET attempts = attempts + 1, last_error = 'lease expired',
                lease_until = now() + ($2::int * interval '1 millisecond')
          WHERE id = $1
          RETURNING id, filename, file_path, urgent, seq, attempts`,
        [it.id, LEASE_MS],
      );
      await syncOutbox(c, it.id, 'CLAIMED', Number(u.rows[0].attempts));
      return toJob(u.rows[0]);
    });
    if (res !== 'ended') return res;
  }
}

/** Keep the optional `outbox` table (schema.sql) in step with `items`; no-op without a row. */
async function syncOutbox(c: Queryable, itemId: string, state: 'CLAIMED' | 'DONE' | 'FAILED', attempts: number) {
  const done = state !== 'CLAIMED';
  await c.query(
    `UPDATE outbox
        SET state = $2, attempts = $3,
            lease_until = CASE WHEN $4 THEN NULL ELSE now() + ($5::int * interval '1 millisecond') END,
            processed_at = CASE WHEN $4 THEN now() ELSE processed_at END
      WHERE item_id = $1`,
    [itemId, state, attempts, done, LEASE_MS],
  );
}

/* ------------------------------------------------------------------ */
/* Upstream call (DESIGN §5) and response validation (§6.4)            */
/* ------------------------------------------------------------------ */

export interface CountBox {
  cls: string;
  conf: number;
  xyxy?: number[];
}
export interface CountRaw {
  boxes: CountBox[];
  conf_threshold: number;
  imgsz?: number;
  [k: string]: unknown;
}
export interface CountResponse {
  raw: CountRaw;
  answer: Counts;
  [k: string]: unknown;
}

const CLASS_KEY: Record<string, keyof Counts> = { RBC: 'rbc', WBC: 'wbc', Platelets: 'plt' };

/** Recount `answer` from `raw` (class names, not ids · conf ≥ conf_threshold). */
export function answerFromRaw(raw: CountRaw): Counts {
  const out: Counts = { rbc: 0, wbc: 0, plt: 0 };
  for (const b of raw.boxes) {
    const k = CLASS_KEY[b.cls];
    if (k && b.conf >= raw.conf_threshold) out[k] += 1;
  }
  return out;
}

const isCount = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= 999;

/** Parse + validate a 200 body. Returns an error string when it must count as a failure. */
export function validateCountBody(body: unknown): { ok: true; value: CountResponse } | { ok: false; error: string } {
  if (!body || typeof body !== 'object') return { ok: false, error: 'bad json: not an object' };
  const b = body as Record<string, any>;
  const a = b.answer;
  if (!a || !isCount(a.rbc) || !isCount(a.wbc) || !isCount(a.plt)) return { ok: false, error: 'bad answer' };
  const raw = b.raw;
  if (!raw || !Array.isArray(raw.boxes) || typeof raw.conf_threshold !== 'number') {
    return { ok: false, error: 'bad raw' };
  }
  for (const box of raw.boxes) {
    if (!box || typeof box.cls !== 'string' || typeof box.conf !== 'number') return { ok: false, error: 'bad raw box' };
  }
  const re = answerFromRaw(raw as CountRaw);
  if (re.rbc !== a.rbc || re.wbc !== a.wbc || re.plt !== a.plt) {
    return { ok: false, error: `answer != raw (${a.rbc},${a.wbc},${a.plt} vs ${re.rbc},${re.wbc},${re.plt})` };
  }
  return { ok: true, value: { ...b, raw: raw as CountRaw, answer: { rbc: a.rbc, wbc: a.wbc, plt: a.plt } } };
}

export interface AttemptResult {
  ok: boolean;
  httpStatus: number | null; // null = no HTTP answer (connect error / timeout)
  upstream: string | null; // X-Upstream as received
  requestId: string | null; // X-Request-Id
  value?: CountResponse;
  error?: string;
}

export function aiBaseUrl(): string {
  return (process.env.AI_BASE_URL || 'http://nginx:8080').replace(/\/+$/, '');
}

function mimeOf(buf: Uint8Array): string {
  if (buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) return 'image/png';
  return 'image/jpeg';
}

/** One `POST /v1/count` (DESIGN §5.2) with a 60 s timeout. Never throws. */
export async function sendAttempt(job: Job, fetchImpl: typeof fetch = fetch): Promise<AttemptResult> {
  let bytes: Buffer;
  try {
    bytes = await readFile(job.filePath);
  } catch (e) {
    return { ok: false, httpStatus: null, upstream: null, requestId: null, error: `file: ${errText(e)}` };
  }
  const form = new FormData();
  form.append('file', new Blob([new Uint8Array(bytes)], { type: mimeOf(bytes) }), job.filename);

  let res: Response;
  try {
    res = await fetchImpl(`${aiBaseUrl()}/v1/count`, {
      method: 'POST',
      body: form,
      headers: {
        Authorization: `Bearer ${process.env.AI_API_KEY ?? ''}`,
        'X-Attempt': String(job.attempt),
        'X-Item-Id': job.id,
      },
      signal: AbortSignal.timeout(ATTEMPT_TIMEOUT_MS),
    });
  } catch (e) {
    const timeout = (e as any)?.name === 'TimeoutError' || (e as any)?.name === 'AbortError';
    return { ok: false, httpStatus: null, upstream: null, requestId: null, error: timeout ? 'timeout 60s' : `connect: ${errText(e)}` };
  }
  const upstream = res.headers.get('x-upstream');
  const requestId = res.headers.get('x-request-id');
  let text: string;
  try {
    text = await res.text(); // still bound by the same 60 s signal
  } catch (e) {
    return { ok: false, httpStatus: res.status, upstream, requestId, error: `read: ${errText(e)}` };
  }
  if (res.status !== 200) {
    return { ok: false, httpStatus: res.status, upstream, requestId, error: `HTTP ${res.status} ${text.slice(0, 200)}`.trim() };
  }
  let body: unknown;
  try {
    body = JSON.parse(text);
  } catch {
    return { ok: false, httpStatus: 200, upstream, requestId, error: 'bad json' };
  }
  const v = validateCountBody(body);
  if (!v.ok) return { ok: false, httpStatus: 200, upstream, requestId, error: v.error };
  return { ok: true, httpStatus: 200, upstream, requestId, value: v.value };
}

function errText(e: unknown): string {
  const any = e as any;
  return String(any?.cause?.code ?? any?.code ?? any?.message ?? e);
}

/* ------------------------------------------------------------------ */
/* Recording results (G5) + upstream telemetry (§6.5)                  */
/* ------------------------------------------------------------------ */

/** Split `$upstream_addr` ("a, b" on retry · " : " on internal redirect). */
export function parseUpstreams(header: string | null | undefined): string[] {
  if (!header) return [];
  return header
    .split(/\s*,\s*|\s+:\s+/)
    .map((s) => s.trim())
    .filter((s) => /^[^\s:,]+:\d+$/.test(s)); // เฉพาะ host:port · ตัดชื่อกลุ่ม upstream (เช่น "bloodcount" เมื่อล่มทั้งกลุ่ม) และ "-"
}

/** upstream ที่ตอบจริง = ที่อยู่สุดท้ายใน $upstream_addr (ใช้เป็น data-upstream) · ไม่มีที่อยู่ที่ถูกต้อง → null */
export function answeredUpstream(header: string | null | undefined): string | null {
  const a = parseUpstreams(header);
  return a.length ? a[a.length - 1] : null;
}

export interface UpstreamEvent {
  upstream: string;
  responded: boolean; // gave an HTTP answer (counts toward response_count)
  ok: boolean;
}

/**
 * Which upstreams answered and how. NGINX lists every address it tried; all
 * but the last failed without an answer (proxy_next_upstream). A 502/504 with
 * addresses is produced by NGINX itself, so none of them answered.
 */
export function upstreamEvents(r: Pick<AttemptResult, 'ok' | 'httpStatus' | 'upstream'>): UpstreamEvent[] {
  const addrs = parseUpstreams(r.upstream);
  if (addrs.length === 0 || r.httpStatus === null) return [];
  const gatewayFail = r.httpStatus === 502 || r.httpStatus === 504;
  return addrs.map((upstream, i) => {
    const last = i === addrs.length - 1;
    const responded = last && !gatewayFail;
    return { upstream, responded, ok: responded && r.ok };
  });
}

export async function recordUpstream(db: Queryable, r: Pick<AttemptResult, 'ok' | 'httpStatus' | 'upstream'>): Promise<void> {
  for (const ev of upstreamEvents(r)) {
    await db.query(
      `INSERT INTO upstream_stats (upstream, response_count, last_response_at, last_ok_at, last_fail_at)
       VALUES ($1, $2::int, CASE WHEN $3 THEN now() END, CASE WHEN $4 THEN now() END, CASE WHEN $4 THEN NULL ELSE now() END)
       ON CONFLICT (upstream) DO UPDATE SET
         response_count   = upstream_stats.response_count + EXCLUDED.response_count,
         last_response_at = coalesce(EXCLUDED.last_response_at, upstream_stats.last_response_at),
         last_ok_at       = coalesce(EXCLUDED.last_ok_at, upstream_stats.last_ok_at),
         last_fail_at     = coalesce(EXCLUDED.last_fail_at, upstream_stats.last_fail_at)`,
      [ev.upstream, ev.responded ? 1 : 0, ev.responded, ev.ok],
    );
  }
}

/** Success: counts → status = original_status = evaluateStatus(...) (§6.4). */
async function finishOk(pool: DbPool, job: Job, r: AttemptResult): Promise<boolean> {
  const v = r.value!;
  const status = evaluateStatus(v.answer);
  return inTx(pool, async (c) => {
    const u = await c.query(
      `UPDATE items
          SET status = $3, original_status = $3, rbc = $4, wbc = $5, plt = $6, raw = $7::jsonb,
              upstream = $8, request_id = $9, finished_at = now(), lease_until = NULL
        WHERE id = $1 AND status = 'PROCESSING' AND attempts = $2`,
      [job.id, job.attempt, status, v.answer.rbc, v.answer.wbc, v.answer.plt, JSON.stringify(v.raw), answeredUpstream(r.upstream), r.requestId],
    );
    if (u.rowCount) await syncOutbox(c, job.id, 'DONE', job.attempt);
    return !!u.rowCount;
  });
}

/**
 * Failure: attempts < 3 → attempts + 1 and return the next job (same seq);
 * attempts = 3 → ERROR. Returns null when finished or when the item is no
 * longer ours (reset / lease taken over).
 */
async function finishFail(pool: DbPool, job: Job, r: AttemptResult): Promise<Job | null> {
  const err = (r.error ?? 'failed').slice(0, 500);
  return inTx(pool, async (c) => {
    if (job.attempt >= MAX_ATTEMPTS) {
      const u = await c.query(
        `UPDATE items
            SET status = 'ERROR', original_status = 'ERROR', last_error = $3,
                upstream = coalesce($4, upstream), request_id = coalesce($5, request_id),
                finished_at = now(), lease_until = NULL
          WHERE id = $1 AND status = 'PROCESSING' AND attempts = $2`,
        [job.id, job.attempt, err, answeredUpstream(r.upstream), r.requestId],
      );
      if (u.rowCount) await syncOutbox(c, job.id, 'FAILED', job.attempt);
      return null;
    }
    const u = await c.query<ItemRow>(
      `UPDATE items
          SET attempts = attempts + 1, last_error = $3,
              upstream = coalesce($4, upstream), request_id = coalesce($5, request_id),
              lease_until = now() + ($6::int * interval '1 millisecond')
        WHERE id = $1 AND status = 'PROCESSING' AND attempts = $2
        RETURNING id, filename, file_path, urgent, seq, attempts`,
      [job.id, job.attempt, err, answeredUpstream(r.upstream), r.requestId, LEASE_MS],
    );
    if (!u.rowCount) return null;
    await syncOutbox(c, job.id, 'CLAIMED', Number(u.rows[0].attempts));
    return toJob(u.rows[0]);
  });
}

/** Send a job until it succeeds or reaches MAX_ATTEMPTS (G5). */
export async function processJob(pool: DbPool, first: Job, fetchImpl: typeof fetch = fetch): Promise<FinalStatus | null> {
  let job: Job | null = first;
  while (job) {
    const r = await sendAttempt(job, fetchImpl);
    try {
      await recordUpstream(pool, r);
    } catch (e) {
      log('upstream_stats', errText(e));
    }
    if (r.ok) {
      return (await finishOk(pool, job, r)) ? evaluateStatus(r.value!.answer) : null;
    }
    log(`item ${job.id} seq ${job.seq} attempt ${job.attempt} failed: ${r.error}`);
    const next = await finishFail(pool, job, r);
    if (!next) return job.attempt >= MAX_ATTEMPTS ? 'ERROR' : null;
    await sleep(retryDelayMs(job.attempt));
    job = next;
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* Worker loop                                                         */
/* ------------------------------------------------------------------ */

export interface DispatcherHandle {
  workers: number;
  stop(): Promise<void>;
  kick(): void;
  running(): boolean;
}

export function startDispatcher(opts: { workers?: number; pool?: DbPool; fetchImpl?: typeof fetch } = {}): DispatcherHandle {
  if (g.__bcDispatcher?.running()) return g.__bcDispatcher;
  if (opts.pool) setDispatcherPool(opts.pool);
  const workers = Math.max(1, opts.workers ?? Number(process.env.DISPATCHER_WORKERS ?? DEFAULT_WORKERS));
  let stopping = false;
  let wake: Array<() => void> = [];

  const nap = (ms: number) =>
    new Promise<void>((resolve) => {
      const t = setTimeout(done, ms);
      function done() {
        clearTimeout(t);
        wake = wake.filter((f) => f !== done);
        resolve();
      }
      wake.push(done);
    });

  const loop = async (n: number) => {
    let backoff = IDLE_POLL_MS;
    while (!stopping) {
      try {
        const pool = await getPool();
        const recovered = await recoverExpired(pool);
        if (recovered) {
          log(`worker ${n} recovered item ${recovered.id} seq ${recovered.seq} attempt ${recovered.attempt}`);
          await processJob(pool, recovered, opts.fetchImpl);
          continue;
        }
        const c = await claimNext(pool);
        if (c.kind === 'job') {
          backoff = IDLE_POLL_MS;
          await processJob(pool, c.job, opts.fetchImpl);
        } else {
          await nap(c.kind === 'paused' ? PAUSED_POLL_MS : IDLE_POLL_MS);
        }
      } catch (e) {
        // DB not ready yet (startup) or transient error: back off up to 5 s.
        log(`worker ${n} error: ${errText(e)}`);
        await nap(backoff);
        backoff = Math.min(backoff * 2, 5_000);
      }
    }
  };

  const tasks = Array.from({ length: workers }, (_, i) => loop(i + 1));
  const handle: DispatcherHandle = {
    workers,
    running: () => !stopping,
    kick: () => wake.slice().forEach((f) => f()),
    stop: async () => {
      stopping = true;
      handle.kick();
      await Promise.allSettled(tasks);
      if (g.__bcDispatcher === handle) g.__bcDispatcher = undefined;
    },
  };
  g.__bcDispatcher = handle;
  log(`started ${workers} worker(s) → ${aiBaseUrl()}`);
  return handle;
}

/** Idempotent start (skipped during `next build` and when DISPATCHER_DISABLED=1). */
export function ensureDispatcherStarted(): DispatcherHandle | null {
  if (process.env.DISPATCHER_DISABLED === '1') return null;
  if (process.env.NEXT_PHASE === 'phase-production-build') return null;
  return startDispatcher();
}

/** Wake idle workers right after a submit COMMIT (optional; polling also works). */
export function kickDispatcher(): void {
  g.__bcDispatcher?.kick();
}

export async function stopDispatcher(): Promise<void> {
  await g.__bcDispatcher?.stop();
}

/* ------------------------------------------------------------------ */
/* Test API helpers (DESIGN §7 ส่วนที่ 3)                              */
/* ------------------------------------------------------------------ */

/** POST /api/test/dispatcher {"paused": bool} */
export async function setPaused(paused: boolean, db?: Queryable): Promise<void> {
  const q = db ?? (await getPool());
  await q.query(`UPDATE dispatcher_state SET paused = $1 WHERE id = 1`, [paused]);
  if (!paused) kickDispatcher();
}

/**
 * POST /api/test/reset: delete overrides · items · batches (and outbox),
 * clear upstream_stats, keep users, `paused = false · next_seq = 1 ·
 * consecutive_urgent = 0`. Runs under advisory lock 56 + the state row lock,
 * so it never interleaves with a claim: the first item claimed afterwards
 * gets seq 1.
 */
export async function resetDispatcherData(pool?: DbPool): Promise<void> {
  const p = pool ?? (await getPool());
  await inTx(p, async (c) => {
    await c.query('SELECT pg_advisory_xact_lock($1)', [ADVISORY_LOCK_KEY]);
    await c.query(`SELECT 1 FROM dispatcher_state WHERE id = 1 FOR UPDATE`);
    await c.query(`DELETE FROM overrides`);
    await c.query(`DELETE FROM outbox`);
    await c.query(`DELETE FROM items`);
    await c.query(`DELETE FROM batches`);
    await c.query(`DELETE FROM upstream_stats`);
    await c.query(
      `INSERT INTO dispatcher_state (id, paused, consecutive_urgent, next_seq) VALUES (1, false, 0, 1)
       ON CONFLICT (id) DO UPDATE SET paused = false, consecutive_urgent = 0, next_seq = 1`,
    );
  });
  kickDispatcher();
}

/* ------------------------------------------------------------------ */
/* Telemetry (/telemetry · DESIGN §6.5)                                */
/* ------------------------------------------------------------------ */

export interface UpstreamStatRow {
  upstream: string;
  response_count: number;
  last_response_at: Date | string | null;
  last_ok_at: Date | string | null;
  last_fail_at: Date | string | null;
}

export interface UpstreamView {
  upstream: string;
  state: 'up' | 'down';
  count: number;
  lastResponseAt: string | null;
  lastOkAt: string | null;
  lastFailAt: string | null;
}

const ms = (v: Date | string | null): number | null => (v == null ? null : new Date(v).getTime());
const iso = (v: Date | string | null): string | null => (v == null ? null : new Date(v).toISOString());

/**
 * §6.5 `down` when (a) the latest request to that upstream failed, or
 * (b) it has not answered in the last 30 s while another upstream has.
 */
export function upstreamStates(rows: readonly UpstreamStatRow[], nowMs: number = Date.now()): UpstreamView[] {
  const recent = (r: UpstreamStatRow) => {
    const t = ms(r.last_response_at);
    return t !== null && nowMs - t <= UPSTREAM_SILENT_MS;
  };
  return rows
    .map((r) => {
      const ok = ms(r.last_ok_at);
      const fail = ms(r.last_fail_at);
      const lastFailed = fail !== null && (ok === null || fail >= ok);
      const silent = !recent(r) && rows.some((o) => o.upstream !== r.upstream && recent(o));
      return {
        upstream: r.upstream,
        state: lastFailed || silent ? ('down' as const) : ('up' as const),
        count: Number(r.response_count),
        lastResponseAt: iso(r.last_response_at),
        lastOkAt: iso(r.last_ok_at),
        lastFailAt: iso(r.last_fail_at),
      };
    })
    .sort((a, b) => a.upstream.localeCompare(b.upstream));
}

export interface Telemetry {
  pending: number; // รายการปกติ QUEUED + PROCESSING → telemetry-pending (README ข้อกำหนดเว็บ ข้อ 4 · ไม่นับด่วน)
  queued: number;
  processing: number;
  normalPending: number; // P of G6
  urgentPending: number;
  paused: boolean;
  nextSeq: number;
  consecutiveUrgent: number;
  upstreams: UpstreamView[];
  dispatcherRunning: boolean;
  at: string;
}

export async function getTelemetry(db?: Queryable): Promise<Telemetry> {
  const q = db ?? (await getPool());
  const [counts, state, ups, clock] = await Promise.all([
    q.query<{ queued: number; processing: number; normal: number; urgent: number }>(
      `SELECT count(*) FILTER (WHERE status = 'QUEUED')::int                    AS queued,
              count(*) FILTER (WHERE status = 'PROCESSING')::int                AS processing,
              count(*) FILTER (WHERE urgent = false)::int                       AS normal,
              count(*) FILTER (WHERE urgent = true)::int                        AS urgent
         FROM items WHERE status IN ('QUEUED','PROCESSING')`,
    ),
    q.query<{ paused: boolean; next_seq: number; consecutive_urgent: number }>(
      `SELECT paused, next_seq, consecutive_urgent FROM dispatcher_state WHERE id = 1`,
    ),
    q.query<UpstreamStatRow>(
      `SELECT upstream, response_count, last_response_at, last_ok_at, last_fail_at FROM upstream_stats`,
    ),
    q.query<{ now: Date | string }>(`SELECT now() AS now`),
  ]);
  const c = counts.rows[0] ?? { queued: 0, processing: 0, normal: 0, urgent: 0 };
  const s = state.rows[0] ?? { paused: false, next_seq: 1, consecutive_urgent: 0 };
  const nowMs = ms(clock.rows[0]?.now ?? null) ?? Date.now(); // DB clock = same clock as the timestamps
  return {
    pending: Number(c.normal),
    queued: Number(c.queued),
    processing: Number(c.processing),
    normalPending: Number(c.normal),
    urgentPending: Number(c.urgent),
    paused: !!s.paused,
    nextSeq: Number(s.next_seq),
    consecutiveUrgent: Number(s.consecutive_urgent),
    upstreams: upstreamStates(ups.rows, nowMs),
    dispatcherRunning: !!g.__bcDispatcher?.running(),
    at: new Date(nowMs).toISOString(),
  };
}
