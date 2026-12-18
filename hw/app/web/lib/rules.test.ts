import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import {
  alertColor,
  bugMode,
  evaluateStatus,
  formatOkRate,
  isRedAlert,
  isValidBatchSize,
  isValidFileSize,
  isValidReason,
  isValidUrgentBatch,
  normalQueueAccepts,
  normalQueueCap,
  okRateTenths,
  parseMockFilename,
  reasonLength,
  retryAfterSeconds,
  summarizeDay,
  totalMax,
  wbcAlertMin,
  type Status,
} from './rules';

const ORIGINAL_BUG_MODE = process.env.BUG_MODE;
function setBugMode(v: string | undefined) {
  if (v === undefined) delete process.env.BUG_MODE;
  else process.env.BUG_MODE = v;
}

const statusOf = (file: string): Status => evaluateStatus(parseMockFilename(file));

// TEST-DATA.md §2 (every boundary of PROBLEM.md §5 table)
const STATUS_CASES: Array<[string, string, Status]> = [
  ['TC-R1-1', 'r11_w1_p1.jpg', 'OK'],
  ['TC-R1-2', 'r11_w2_p1.jpg', 'WARN'],
  ['TC-R1-3', 'r11_w3_p1.jpg', 'ALERT'],
  ['TC-R1-4', 'r11_w4_p1.jpg', 'ALERT'],
  ['TC-R2-1', 'r11_w1_p3.jpg', 'OK'],
  ['TC-R2-2', 'r11_w1_p4.jpg', 'WARN'],
  ['TC-R2-3', 'r11_w1_p5.jpg', 'WARN'],
  ['TC-R3-1', 'r4_w1_p1.jpg', 'ALERT'],
  ['TC-R3-2', 'r5_w1_p1.jpg', 'WARN'],
  ['TC-R3-3', 'r6_w1_p1.jpg', 'WARN'],
  ['TC-R3-4', 'r7_w1_p1.jpg', 'WARN'],
  ['TC-R3-5', 'r8_w1_p1.jpg', 'OK'],
  ['TC-R3-6', 'r9_w1_p1.jpg', 'OK'],
  ['TC-R4-1', 'r0_w0_p0.jpg', 'INVALID'],
  ['TC-R4-2', 'r0_w1_p0.jpg', 'ALERT'],
  ['TC-R4-2b', 'r0_w1_p1.jpg', 'ALERT'],
  ['TC-R4-3', 'r37_w1_p1.jpg', 'OK'],
  ['TC-R4-4', 'r38_w1_p1.jpg', 'OK'],
  ['TC-R4-5', 'r39_w1_p1.jpg', 'INVALID'],
  ['TC-PRI-1', 'r39_w3_p0.jpg', 'INVALID'],
  ['TC-PRI-2', 'r6_w3_p1.jpg', 'ALERT'],
  ['TC-PRI-3', 'r11_w3_p4.jpg', 'ALERT'],
  ['TC-PRI-4', 'r6_w2_p4.jpg', 'WARN'],
  ['TC-MOCK-1', 'slide.jpg', 'OK'],
  ['TC-MOCK-2', 'r11_w2_p1_a.jpg', 'WARN'],
];

describe('BUG_MODE=0 (correct rules)', () => {
  beforeEach(() => setBugMode('0'));
  afterEach(() => setBugMode(ORIGINAL_BUG_MODE));

  describe('R1–R4 · G7 · MOCK (TEST-DATA §2)', () => {
    it.each(STATUS_CASES)('%s %s → %s', (_id, file, expected) => {
      expect(statusOf(file)).toBe(expected);
    });

    it('T values of TC-R4 cases match the boundary table', () => {
      const T = (f: string) => {
        const c = parseMockFilename(f);
        return c.rbc + c.wbc + c.plt;
      };
      expect([T('r0_w0_p0'), T('r0_w1_p0'), T('r37_w1_p1'), T('r38_w1_p1'), T('r39_w1_p1'), T('r39_w3_p0')]).toEqual([
        0, 1, 39, 40, 41, 42,
      ]);
    });

    it('rejects non-integer / negative counts', () => {
      expect(() => evaluateStatus({ rbc: -1, wbc: 1, plt: 1 })).toThrow(RangeError);
      expect(() => evaluateStatus({ rbc: 1.5, wbc: 1, plt: 1 })).toThrow(RangeError);
      expect(() => evaluateStatus({ rbc: NaN, wbc: 1, plt: 1 })).toThrow(RangeError);
    });
  });

  describe('MOCK filename parsing', () => {
    it('TC-MOCK-1 default r12_w1_p1 for non-matching names', () => {
      expect(parseMockFilename('slide.jpg')).toEqual({ rbc: 12, wbc: 1, plt: 1 });
      expect(parseMockFilename('xr11_w1_p1.jpg')).toEqual({ rbc: 12, wbc: 1, plt: 1 });
      expect(parseMockFilename('r11_w1.jpg')).toEqual({ rbc: 12, wbc: 1, plt: 1 });
    });
    it('TC-MOCK-2 reads only the prefix · suffixes allowed', () => {
      expect(parseMockFilename('r11_w2_p1_a.jpg')).toEqual({ rbc: 11, wbc: 2, plt: 1 });
      expect(parseMockFilename('r11_w1_p1_fail2.jpg')).toEqual({ rbc: 11, wbc: 1, plt: 1 });
      expect(parseMockFilename('r11_w1_p1_poison_3.jpg')).toEqual({ rbc: 11, wbc: 1, plt: 1 });
      expect(parseMockFilename('r11_w1_p1_30.jpg')).toEqual({ rbc: 11, wbc: 1, plt: 1 });
      expect(parseMockFilename('/tmp/up/r4_w3_p0.png')).toEqual({ rbc: 4, wbc: 3, plt: 0 });
    });
  });

  describe('G8 reason length (code points, trimmed)', () => {
    it('TC-G8-1 9 chars → reject', () => expect(isValidReason('abcdefghi')).toBe(false));
    it('TC-G8-2 10 chars → accept', () => {
      expect(isValidReason('abcdefghij')).toBe(true);
      expect(reasonLength('ภาพไม่ชัดๆ')).toBe(10);
      expect(isValidReason('ภาพไม่ชัดๆ')).toBe(true);
    });
    it('TC-G8-3 11 chars → accept', () => expect(isValidReason('abcdefghijk')).toBe(true));
    it('trims surrounding whitespace before counting', () => {
      expect(isValidReason('   abcdefghi   ')).toBe(false);
      expect(isValidReason('\tabcdefghij\n')).toBe(true);
      expect(isValidReason('          ')).toBe(false);
    });
    it('counting unit is the code point, not the grapheme cluster', () => {
      // HOMEWORK-README L386 · REQUIREMENTS L5 · DESIGN V12 · TC-G8-2: Thai vowels and tone marks count 1 each.
      const thai10 = 'ภาพไม่ชัดๆ';
      const graphemes = [...new Intl.Segmenter('th', { granularity: 'grapheme' }).segment(thai10)].length;
      expect(graphemes).toBe(8); // grapheme counting would reject TC-G8-2 → wrong
      expect(reasonLength(thai10)).toBe(10);
      expect(isValidReason(thai10)).toBe(true);
      // 9 code points (drop ๆ) → reject at the boundary
      expect(reasonLength('ภาพไม่ชัด')).toBe(9);
      expect(isValidReason('ภาพไม่ชัด')).toBe(false);
      // combining mark counts separately: e + U+0301 = 2 code points
      expect(reasonLength('e\u0301'.repeat(5))).toBe(10);
      expect(isValidReason('e\u0301'.repeat(5))).toBe(true);
    });
    it('astral characters count as 1 code point each', () => {
      expect(reasonLength('😀'.repeat(10))).toBe(10);
      expect(isValidReason('😀'.repeat(9))).toBe(false);
    });
    it('null / undefined → reject', () => {
      expect(isValidReason(undefined)).toBe(false);
      expect(isValidReason(null)).toBe(false);
    });
  });

  describe('G9 ok-rate (integer round half up)', () => {
    it('TC-G9-1 no items → NA', () => {
      expect(okRateTenths(0, 0, 0)).toBeNull();
      expect(formatOkRate(null)).toBe('NA');
      expect(summarizeDay({ ok: 0, warn: 0, alert: 0, invalid: 0, error: 0 })).toEqual({
        total: 0,
        okRateTenths: null,
        okRate: 'NA',
        alert: 'none',
      });
    });
    it('only INVALID / ERROR → NA', () => {
      expect(summarizeDay({ ok: 0, warn: 0, alert: 0, invalid: 2, error: 1 }).okRate).toBe('NA');
    });
    it('TC-G9-2 OK 7 · WARN 3 · INVALID 2 · ERROR 1 → 70.0 · total 13', () => {
      expect(summarizeDay({ ok: 7, warn: 3, alert: 0, invalid: 2, error: 1 })).toEqual({
        total: 13,
        okRateTenths: 700,
        okRate: '70.0',
        alert: 'none',
      });
    });
    it('TC-G9-3 after override OK→WARN: OK 6 · WARN 4 → 60.0', () => {
      expect(formatOkRate(okRateTenths(6, 4, 0))).toBe('60.0');
    });
    it('half rounds up: 1399/2000 (69.95) → 70.0', () => {
      expect(okRateTenths(1399, 601, 0)).toBe(700);
      expect(formatOkRate(okRateTenths(1399, 601, 0))).toBe('70.0');
    });
    it('2/3 (66.666…) → 66.7 · 1/3 → 33.3 · 1/8 (12.5) → 12.5', () => {
      expect(formatOkRate(okRateTenths(2, 1, 0))).toBe('66.7');
      expect(formatOkRate(okRateTenths(1, 2, 0))).toBe('33.3');
      expect(formatOkRate(okRateTenths(1, 7, 0))).toBe('12.5');
    });
    it('1/16 (6.25) → 6.3 · 100% → 100.0 · 0% → 0.0', () => {
      expect(formatOkRate(okRateTenths(1, 15, 0))).toBe('6.3');
      expect(formatOkRate(okRateTenths(5, 0, 0))).toBe('100.0');
      expect(formatOkRate(okRateTenths(0, 3, 2))).toBe('0.0');
    });
    it('ALERT counts in the denominator', () => {
      expect(formatOkRate(okRateTenths(7, 2, 1))).toBe('70.0');
    });
  });

  describe('G10 red below 70.0', () => {
    it('TC-G10-1 OK 51 · WARN 22 → 69.9 red', () => {
      const t = okRateTenths(51, 22, 0);
      expect(formatOkRate(t)).toBe('69.9');
      expect(alertColor(t)).toBe('red');
    });
    it('TC-G10-2 OK 7 · WARN 3 → 70.0 none', () => {
      const t = okRateTenths(7, 3, 0);
      expect(formatOkRate(t)).toBe('70.0');
      expect(alertColor(t)).toBe('none');
    });
    it('TC-G10-3 OK 47 · WARN 20 → 70.1 none', () => {
      const t = okRateTenths(47, 20, 0);
      expect(formatOkRate(t)).toBe('70.1');
      expect(alertColor(t)).toBe('none');
    });
    it('69.95 rounds to 70.0 → not red · NA → not red', () => {
      expect(isRedAlert(okRateTenths(1399, 601, 0))).toBe(false);
      expect(isRedAlert(null)).toBe(false);
      expect(isRedAlert(699)).toBe(true);
    });
  });

  describe('G1 · G2 · G3 · G6 boundaries', () => {
    it('G1 batch size 0 / 1 / 30 / 31', () => {
      expect([0, 1, 30, 31].map(isValidBatchSize)).toEqual([false, true, true, false]);
    });
    it('G2 file size 5,242,879 / 5,242,880 / 5,242,881', () => {
      expect([5_242_879, 5_242_880, 5_242_881].map(isValidFileSize)).toEqual([true, true, false]);
    });
    it('G3 urgent batch 4 / 5 / 6', () => {
      expect([4, 5, 6].map(isValidUrgentBatch)).toEqual([true, true, false]);
      expect([0, 1, 2.5].map(isValidUrgentBatch)).toEqual([false, true, false]);
    });
    it('G6 P + n = 199 / 200 accepted · 201 rejected', () => {
      expect(normalQueueCap()).toBe(200);
      expect(normalQueueAccepts(198, 1)).toBe(true);
      expect(normalQueueAccepts(199, 1)).toBe(true);
      expect(normalQueueAccepts(200, 1)).toBe(false);
    });
    it('G6 Retry-After: 201 → 60 · 208 → 60 · 209 → 120', () => {
      expect(retryAfterSeconds(200, 1)).toBe(60);
      expect(retryAfterSeconds(200, 8)).toBe(60);
      expect(retryAfterSeconds(200, 9)).toBe(120);
      expect(retryAfterSeconds(150, 30)).toBe(60);
    });
  });
});

describe('BUG_MODE is read at call time', () => {
  afterEach(() => setBugMode(ORIGINAL_BUG_MODE));

  it('unset / 0 / other → 0 · "1" (trimmed) → 1', () => {
    setBugMode(undefined);
    expect(bugMode()).toBe(0);
    setBugMode('0');
    expect(bugMode()).toBe(0);
    setBugMode('true');
    expect(bugMode()).toBe(0);
    setBugMode(' 1\n');
    expect(bugMode()).toBe(1);
  });

  it('toggling env without re-import changes results', () => {
    setBugMode('0');
    expect(statusOf('r11_w3_p1.jpg')).toBe('ALERT');
    setBugMode('1');
    expect(statusOf('r11_w3_p1.jpg')).toBe('WARN');
    setBugMode('0');
    expect(statusOf('r11_w3_p1.jpg')).toBe('ALERT');
  });
});

describe('BUG_MODE=1 (BUGS-SECRET.md · exactly 3 off-by-one bugs)', () => {
  beforeEach(() => setBugMode('1'));
  afterEach(() => setBugMode(ORIGINAL_BUG_MODE));

  it('thresholds shift', () => {
    expect(wbcAlertMin()).toBe(4);
    expect(totalMax()).toBe(41);
    expect(normalQueueCap()).toBe(199);
  });

  it('BUG-01 R1: r11_w3_p1 → WARN (should be ALERT) · neighbours still right', () => {
    expect(statusOf('r11_w3_p1.jpg')).toBe('WARN');
    expect(statusOf('r11_w2_p1.jpg')).toBe('WARN');
    expect(statusOf('r11_w4_p1.jpg')).toBe('ALERT');
  });

  it('BUG-02 R4: r39_w1_p1 (T 41) → OK (should be INVALID) · neighbours still right', () => {
    expect(statusOf('r39_w1_p1.jpg')).toBe('OK');
    expect(statusOf('r38_w1_p1.jpg')).toBe('OK');
    expect(statusOf('r39_w3_p0.jpg')).toBe('INVALID');
  });

  it('BUG-03 G6: P + n = 200 → rejected (should be accepted) · 199 / 201 still right', () => {
    expect(normalQueueAccepts(199, 1)).toBe(false);
    expect(normalQueueAccepts(198, 1)).toBe(true);
    expect(normalQueueAccepts(200, 1)).toBe(false);
  });

  it('Retry-After formula is unchanged (still uses 200)', () => {
    expect(retryAfterSeconds(200, 1)).toBe(60);
    expect(retryAfterSeconds(200, 9)).toBe(120);
  });

  it('only wbc = 3 and T = 41 boundary cases change (V1 slide.jpg still OK)', () => {
    const changed = STATUS_CASES.filter(([, file, expected]) => statusOf(file) !== expected).map(([id]) => id);
    // TC-PRI-2 (r6_w3_p1) and TC-PRI-3 (r11_w3_p4) also sit on the BUG-01 line wbc = 3 → WARN
    expect(changed).toEqual(['TC-R1-3', 'TC-R4-5', 'TC-PRI-2', 'TC-PRI-3']);
    expect(statusOf('slide.jpg')).toBe('OK');
  });

  it('non-bug rules are unaffected (G8 · G9 · G10)', () => {
    expect(isValidReason('abcdefghij')).toBe(true);
    expect(isValidReason('abcdefghi')).toBe(false);
    expect(formatOkRate(okRateTenths(1399, 601, 0))).toBe('70.0');
    expect(alertColor(okRateTenths(51, 22, 0))).toBe('red');
  });
});
