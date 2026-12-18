import { afterEach, describe, expect, it } from 'vitest';
import {
  admitBatch,
  answerFromRaw,
  capDecision,
  chooseLane,
  nextStreak,
  parseUpstreams,
  planClaimOrder,
  queueFullResponse,
  upstreamEvents,
  upstreamStates,
  validateCountBody,
  type Queryable,
} from './dispatcher';

const ORIGINAL_BUG_MODE = process.env.BUG_MODE;
afterEach(() => {
  if (ORIGINAL_BUG_MODE === undefined) delete process.env.BUG_MODE;
  else process.env.BUG_MODE = ORIGINAL_BUG_MODE;
});

const q = (spec: string) => spec.split('').map((c, i) => ({ urgent: c === 'U', i }));
const lanes = (xs: { urgent: boolean }[]) => xs.map((x) => (x.urgent ? 'U' : 'N')).join('');

describe('G4 · ลำดับด่วน : ปกติ 4 : 1', () => {
  it('ด่วนติดกัน 4 แล้วต้องเป็นปกติ เมื่อมีปกติรอ', () => {
    // 10 urgent + 3 normal queued at once
    expect(lanes(planClaimOrder(q('NNNUUUUUUUUUU')))).toBe('UUUUNUUUUNUUN');
  });

  it('ด่วนติดกัน 3 → ถัดไปเป็นด่วนได้', () => {
    expect(chooseLane({ consecutiveUrgent: 3, urgentWaiting: true, normalWaiting: true })).toBe('urgent');
  });

  it('ด่วนติดกัน 4 → ถัดไปต้องเป็นปกติ', () => {
    expect(chooseLane({ consecutiveUrgent: 4, urgentWaiting: true, normalWaiting: true })).toBe('normal');
  });

  it('ไม่มีปกติรอ → ด่วนติดกันกี่รายการก็ได้', () => {
    expect(chooseLane({ consecutiveUrgent: 9, urgentWaiting: true, normalWaiting: false })).toBe('urgent');
    expect(lanes(planClaimOrder(q('UUUUUUUUU')))).toBe('UUUUUUUUU');
  });

  it('ไม่มีด่วน → หยิบปกติ · คิวว่าง → null', () => {
    expect(chooseLane({ consecutiveUrgent: 0, urgentWaiting: false, normalWaiting: true })).toBe('normal');
    expect(chooseLane({ consecutiveUrgent: 2, urgentWaiting: false, normalWaiting: false })).toBeNull();
  });

  it('หยิบปกติรีเซ็ต streak เป็น 0 · หยิบด่วน +1', () => {
    expect(nextStreak('normal', 4)).toBe(0);
    expect(nextStreak('urgent', 3)).toBe(4);
  });

  it('ในกลุ่มเดียวกันเรียงตามเวลารับ (คงลำดับเดิม) และ streak ต่อจากรอบก่อน', () => {
    const order = planClaimOrder(q('NUNUUUUU'), 2);
    expect(lanes(order)).toBe('UUNUUUUN');
    expect(order.filter((x) => x.urgent).map((x) => x.i)).toEqual([1, 3, 4, 5, 6, 7]);
    expect(order.filter((x) => !x.urgent).map((x) => x.i)).toEqual([0, 2]);
  });

  it('ทุกช่วงที่ยังมีปกติรอ ไม่มีด่วนติดกันเกิน 4', () => {
    const order = lanes(planClaimOrder(q('N'.repeat(20) + 'U'.repeat(60))));
    const lastN = order.lastIndexOf('N');
    expect(order.slice(0, lastN)).not.toMatch(/UUUUU/);
  });
});

describe('G6 · เพดาน 200 · 429 + Retry-After (DESIGN 6.2)', () => {
  it.each([
    [190, 9, true, null], // P + n = 199
    [190, 10, true, null], // 200
    [190, 11, false, 60], // 201
    [199, 10, false, 120], // 209
    [200, 30, false, 240], // 230 → ceil(30/8)=4
    [0, 30, true, null],
  ])('P=%i n=%i → ok=%s Retry-After=%s', (P, n, ok, ra) => {
    process.env.BUG_MODE = '0';
    const d = capDecision(P, n, false);
    expect(d.ok).toBe(ok);
    if (!d.ok) {
      expect(d.status).toBe(429);
      expect(d.retryAfter).toBe(ra);
    }
  });

  it('ชุดด่วนไม่นับและไม่ถูกปฏิเสธ', () => {
    expect(capDecision(999, 5, true).ok).toBe(true);
  });

  it('BUG_MODE=1 → P + n = 200 ถูกปฏิเสธ (BUG-03) · Retry-After ยังเป็น 60', () => {
    process.env.BUG_MODE = '1';
    const d = capDecision(190, 10, false);
    expect(d.ok).toBe(false);
    if (!d.ok) expect(d.retryAfter).toBe(60);
  });

  it('queueFullResponse → 429 + header Retry-After', async () => {
    const res = queueFullResponse({ retryAfter: 120 });
    expect(res.status).toBe(429);
    expect(res.headers.get('Retry-After')).toBe('120');
    const body = await res.json();
    expect(body.retryAfter).toBe(120);
    expect(typeof body.error).toBe('string');
  });

  it('admitBatch ล็อก advisory 56 ก่อนนับ P', async () => {
    process.env.BUG_MODE = '0';
    const calls: Array<[string, unknown[] | undefined]> = [];
    const tx: Queryable = {
      async query(text: string, values?: unknown[]) {
        calls.push([text, values]);
        if (/count\(\*\)/.test(text)) return { rows: [{ p: 199 }], rowCount: 1 } as any;
        return { rows: [], rowCount: 0 } as any;
      },
    };
    const d = await admitBatch(tx, { urgent: false, n: 10 });
    expect(calls[0][0]).toMatch(/pg_advisory_xact_lock/);
    expect(calls[0][1]).toEqual([56]);
    expect(calls[1][0]).toMatch(/urgent = false AND status IN \('QUEUED','PROCESSING'\)/);
    expect(d).toMatchObject({ ok: false, status: 429, retryAfter: 120, pending: 199 });

    calls.length = 0;
    expect((await admitBatch(tx, { urgent: true, n: 5 })).ok).toBe(true);
    expect(calls).toHaveLength(1); // urgent: lock only, P not counted
  });
});

describe('G5 · ตรวจคำตอบ (answer ต้องตรงกับ raw)', () => {
  const box = (cls: string, conf = 0.9) => ({ cls, conf, xyxy: [0, 0, 1, 1] });
  const body = (answer: object, boxes = [box('RBC'), box('RBC'), box('WBC'), box('Platelets', 0.2)]) => ({
    raw: { boxes, conf_threshold: 0.25, imgsz: 640 },
    answer,
  });

  it('นับซ้ำจาก raw ตามชื่อคลาสและ conf_threshold', () => {
    expect(answerFromRaw(body({}).raw)).toEqual({ rbc: 2, wbc: 1, plt: 0 });
    expect(validateCountBody(body({ rbc: 2, wbc: 1, plt: 0 })).ok).toBe(true);
  });

  it('answer ไม่ตรง raw / JSON ผิดรูป → ล้มเหลว', () => {
    expect(validateCountBody(body({ rbc: 2, wbc: 1, plt: 1 })).ok).toBe(false);
    expect(validateCountBody({ answer: { rbc: 1, wbc: 0, plt: 0 } }).ok).toBe(false);
    expect(validateCountBody(null).ok).toBe(false);
    expect(validateCountBody(body({ rbc: -1, wbc: 1, plt: 0 })).ok).toBe(false);
  });
});

describe('telemetry · X-Upstream และ data-state (DESIGN 6.5)', () => {
  it('แยกหลายที่อยู่เมื่อ NGINX ลองซ้ำ', () => {
    expect(parseUpstreams('172.18.0.4:8000, 172.18.0.5:8000')).toEqual(['172.18.0.4:8000', '172.18.0.5:8000']);
    expect(parseUpstreams(null)).toEqual([]);
  });

  it('ตัวสุดท้ายคือผู้ตอบ ตัวก่อนหน้าล้มโดยไม่มีคำตอบ · 502 ไม่มีใครตอบ', () => {
    expect(upstreamEvents({ ok: true, httpStatus: 200, upstream: 'a:1, b:2' })).toEqual([
      { upstream: 'a:1', responded: false, ok: false },
      { upstream: 'b:2', responded: true, ok: true },
    ]);
    expect(upstreamEvents({ ok: false, httpStatus: 500, upstream: 'a:1' })).toEqual([
      { upstream: 'a:1', responded: true, ok: false },
    ]);
    expect(upstreamEvents({ ok: false, httpStatus: 502, upstream: 'a:1, b:2' }).every((e) => !e.responded)).toBe(true);
    expect(upstreamEvents({ ok: false, httpStatus: null, upstream: null })).toEqual([]);
  });

  it('down เมื่อคำขอล่าสุดล้ม หรือเงียบ 30 วินาทีขณะที่ตัวอื่นตอบ', () => {
    const now = Date.parse('2026-12-18T10:00:00Z');
    const t = (s: number) => new Date(now - s * 1000);
    const v = upstreamStates(
      [
        { upstream: 'a', response_count: 5, last_response_at: t(1), last_ok_at: t(1), last_fail_at: t(9) },
        { upstream: 'b', response_count: 3, last_response_at: t(2), last_ok_at: t(5), last_fail_at: t(2) },
        { upstream: 'c', response_count: 2, last_response_at: t(31), last_ok_at: t(31), last_fail_at: null },
      ],
      now,
    );
    expect(v.map((x) => [x.upstream, x.state, x.count])).toEqual([
      ['a', 'up', 5],
      ['b', 'down', 3],
      ['c', 'down', 2],
    ]);
    // alone and silent → still up (no other upstream answered)
    expect(upstreamStates([{ upstream: 'c', response_count: 2, last_response_at: t(99), last_ok_at: t(99), last_fail_at: null }], now)[0].state).toBe('up');
  });
});
