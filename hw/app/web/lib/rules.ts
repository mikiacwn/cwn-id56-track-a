/**
 * BloodCount · business rules (R1–R4 · G1–G3 · G5–G10) · single source of truth
 *
 * Every threshold used by the web app / API / dispatcher lives in this file so
 * that BUG_MODE=1 can shift exactly three boundaries in one place
 * (BUGS-SECRET.md: BUG-01 R1 · BUG-02 R4 · BUG-03 G6).
 *
 * BUG_MODE is read from process.env **each time a function is called**
 * (never cached at import time), so tests and a running server pick up the
 * current value.
 */

export type Status = 'OK' | 'WARN' | 'ALERT' | 'INVALID';
export type FinalStatus = Status | 'ERROR';
export interface Counts {
  rbc: number;
  wbc: number;
  plt: number;
}

/* ------------------------------------------------------------------ */
/* BUG_MODE (read at call time)                                        */
/* ------------------------------------------------------------------ */

export function bugMode(): 0 | 1 {
  return process.env.BUG_MODE?.trim() === '1' ? 1 : 0;
}

/** R1 ALERT line · correct: wbc ≥ 3 · BUG-01 (BUG_MODE=1): wbc ≥ 4 */
export function wbcAlertMin(): number {
  return 3 + bugMode();
}

/** R4 upper line · correct: T > 40 → INVALID · BUG-02 (BUG_MODE=1): T > 41 */
export function totalMax(): number {
  return 40 + bugMode();
}

/** G6 normal-queue cap · correct: P + n ≤ 200 · BUG-03 (BUG_MODE=1): ≤ 199 */
export function normalQueueCap(): number {
  return 200 - bugMode();
}

/* ------------------------------------------------------------------ */
/* Fixed thresholds (never affected by BUG_MODE)                       */
/* ------------------------------------------------------------------ */

export const WBC_WARN = 2; // R1: wbc = 2 → WARN
export const PLT_WARN_MIN = 4; // R2: plt ≥ 4 → at least WARN
export const RBC_ALERT_BELOW = 5; // R3: rbc < 5 → ALERT
export const RBC_WARN_MAX = 7; // R3: 5 ≤ rbc ≤ 7 → WARN

export const BATCH_MIN = 1; // G1
export const BATCH_MAX = 30; // G1
export const MAX_FILE_BYTES = 5_242_880; // G2 (5 MB, inclusive)
export const URGENT_BATCH_MAX = 5; // G3
export const MAX_URGENT_STREAK = 4; // G4
export const MAX_ATTEMPTS = 3; // G5
export const ATTEMPT_TIMEOUT_MS = 60_000; // G5
/** G6 Retry-After formula always uses 200 (BUGS-SECRET: bug lives in one place only) */
export const RETRY_AFTER_BASE_CAP = 200;
export const DISPATCH_RATE_PER_MIN = 8; // G6 Retry-After divisor
export const REASON_MIN_CHARS = 10; // G8
export const RED_BELOW_TENTHS = 700; // G10: ok-rate < 70.0 → red

/* ------------------------------------------------------------------ */
/* R1–R4 + G7                                                          */
/* ------------------------------------------------------------------ */

export const STATUS_RANK: Record<Status, number> = { OK: 0, WARN: 1, ALERT: 2, INVALID: 3 };

function assertCount(name: string, v: unknown): asserts v is number {
  if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) {
    throw new RangeError(`${name} must be a non-negative integer`);
  }
}

/** G7: pick the most severe status · INVALID > ALERT > WARN > OK */
export function mostSevere(statuses: readonly Status[]): Status {
  return statuses.reduce<Status>((a, b) => (STATUS_RANK[b] > STATUS_RANK[a] ? b : a), 'OK');
}

/** Status from counts (DESIGN.md §4.1) · R1–R4 combined with G7. */
export function evaluateStatus({ rbc, wbc, plt }: Counts): Status {
  assertCount('rbc', rbc);
  assertCount('wbc', wbc);
  assertCount('plt', plt);

  const T = rbc + wbc + plt;
  const hits: Status[] = ['OK'];
  if (T === 0 || T > totalMax()) hits.push('INVALID'); // R4
  if (wbc >= wbcAlertMin()) hits.push('ALERT'); // R1
  else if (wbc >= WBC_WARN) hits.push('WARN'); // == (wbc === 2) when BUG_MODE=0; BUG-01 turns wbc 3 into WARN
  if (plt >= PLT_WARN_MIN) hits.push('WARN'); // R2 (at least WARN)
  if (rbc < RBC_ALERT_BELOW) hits.push('ALERT'); // R3
  else if (rbc <= RBC_WARN_MAX) hits.push('WARN');
  return mostSevere(hits); // G7
}

/* ------------------------------------------------------------------ */
/* Mock filename convention (AI_MODE=mock)                             */
/* ------------------------------------------------------------------ */

export const MOCK_DEFAULT: Readonly<Counts> = Object.freeze({ rbc: 12, wbc: 1, plt: 1 });
const MOCK_RE = /^r(\d+)_w(\d+)_p(\d+)(?!\d)/;

/** `r<rbc>_w<wbc>_p<plt>` prefix (suffix allowed) · anything else → r12_w1_p1 */
export function parseMockFilename(filename: string): Counts {
  const base = filename.split(/[\\/]/).pop() ?? '';
  const m = MOCK_RE.exec(base);
  if (!m) return { ...MOCK_DEFAULT };
  return { rbc: Number(m[1]), wbc: Number(m[2]), plt: Number(m[3]) };
}

/* ------------------------------------------------------------------ */
/* G1–G3 · G6 batch checks                                             */
/* ------------------------------------------------------------------ */

export function isValidBatchSize(n: number): boolean {
  return Number.isInteger(n) && n >= BATCH_MIN && n <= BATCH_MAX;
}

export function isValidFileSize(bytes: number): boolean {
  return Number.isInteger(bytes) && bytes > 0 && bytes <= MAX_FILE_BYTES;
}

/** G3: urgent batch 1–5 (G1 lower bound still applies). */
export function isValidUrgentBatch(n: number): boolean {
  return Number.isInteger(n) && n >= BATCH_MIN && n <= URGENT_BATCH_MAX;
}

/** G6: accept a normal batch of n when P + n ≤ cap (urgent batches are never checked). */
export function normalQueueAccepts(pending: number, n: number): boolean {
  return pending + n <= normalQueueCap();
}

/** G6: Retry-After (seconds) = max(60, ceil((P + n − 200) / 8) × 60) · integer arithmetic. */
export function retryAfterSeconds(pending: number, n: number): number {
  const over = pending + n - RETRY_AFTER_BASE_CAP;
  const minutes = over > 0 ? Math.floor((over + DISPATCH_RATE_PER_MIN - 1) / DISPATCH_RATE_PER_MIN) : 0;
  return Math.max(60, minutes * 60);
}

/* ------------------------------------------------------------------ */
/* G8 · override reason                                                */
/* ------------------------------------------------------------------ */

/**
 * Character count of a reason: Unicode **code points** after trimming
 * leading/trailing whitespace (REQUIREMENTS.md header · DESIGN.md V12 ·
 * TEST-DATA TC-G8-2 `ภาพไม่ชัดๆ` = 10 code points → accepted; it is only
 * 8 grapheme clusters, so grapheme counting would wrongly reject it).
 *
 * Same unit as HOMEWORK-README L386 ("สระและวรรณยุกต์ไทยนับเป็น 1 ตัวอักษรต่อ 1 ตัว"),
 * REQUIREMENTS L5, DESIGN V12 and the B04 brief. Code points are
 * still not UTF-16 units: an emoji (surrogate pair) counts as 1.
 */
export function reasonLength(reason: string | null | undefined): number {
  if (typeof reason !== 'string') return 0;
  return Array.from(reason.trim()).length;
}

/** G8: reason ≥ 10 characters (code points, trimmed). */
export function isValidReason(reason: string | null | undefined): boolean {
  return reasonLength(reason) >= REASON_MIN_CHARS;
}

/* ------------------------------------------------------------------ */
/* G9 · G10 · daily ok-rate                                            */
/* ------------------------------------------------------------------ */

/**
 * G9: ok-rate in tenths of a percent (e.g. 700 = 70.0) or null (= NA).
 * round_half_up(ok × 1000 ÷ (ok + warn + alert)) using integers only.
 * INVALID and ERROR are not part of the denominator.
 */
export function okRateTenths(ok: number, warn: number, alert: number): number | null {
  for (const [k, v] of [['ok', ok], ['warn', warn], ['alert', alert]] as const) assertCount(k, v);
  const denom = ok + warn + alert;
  if (denom === 0) return null;
  // floor((2·ok·1000 + denom) / (2·denom)) == round_half_up(ok·1000/denom) for non-negative ints
  if (ok * 2000 + denom <= Number.MAX_SAFE_INTEGER) {
    return Math.floor((ok * 2000 + denom) / (2 * denom));
  }
  return Number((BigInt(ok) * 2000n + BigInt(denom)) / (2n * BigInt(denom)));
}

/** G9 display string: `70.0` · `66.7` · `NA` */
export function formatOkRate(tenths: number | null): string {
  if (tenths === null) return 'NA';
  return `${Math.floor(tenths / 10)}.${tenths % 10}`;
}

/** G10: red when ok-rate < 70.0 (NA is never red). */
export function isRedAlert(tenths: number | null): boolean {
  return tenths !== null && tenths < RED_BELOW_TENTHS;
}

export function alertColor(tenths: number | null): 'red' | 'none' {
  return isRedAlert(tenths) ? 'red' : 'none';
}

export interface DailyCounts {
  ok: number;
  warn: number;
  alert: number;
  invalid: number;
  error: number;
}

/** Convenience for report rows / CSV (G9 · G10 · G11). */
export function summarizeDay(c: DailyCounts) {
  const tenths = okRateTenths(c.ok, c.warn, c.alert);
  return {
    total: c.ok + c.warn + c.alert + c.invalid + c.error,
    okRateTenths: tenths,
    okRate: formatOkRate(tenths),
    alert: alertColor(tenths),
  };
}
