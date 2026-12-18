import { test, expect } from '@playwright/test';
import { login, resetAll, submitBatch, expectAccepted, waitForFinal, one, makeFile } from '../helpers';

/**
 * R1–R4 · G7 · รูปแบบจำลอง (โจทย์ 9 หัวข้อ 4–5 และ 9)
 * 1 Test Case = 1 test = 1 วิดีโอ · ผู้ส่งงาน staff1 ส่ง 1 ไฟล์ แล้วรอสถานะสุดท้าย
 * ชื่อไฟล์เข้ารหัสผล mock: r<rbc>_w<wbc>_p<plt> · T = rbc + wbc + plt
 */
type Case = { id: string; title: string; file: string; expected: string };

const CASES: Case[] = [
  // R1 · wbc (rbc 11 · plt 1)
  { id: 'TC-R1-1', title: 'R1 wbc=1 (ต่ำกว่าเส้น wbc=2)', file: 'r11_w1_p1.jpg', expected: 'OK' },
  { id: 'TC-R1-2', title: 'R1 wbc=2 (เท่ากับเส้น WARN)', file: 'r11_w2_p1.jpg', expected: 'WARN' },
  { id: 'TC-R1-3', title: 'R1 wbc=3 (เท่ากับเส้น ALERT)', file: 'r11_w3_p1.jpg', expected: 'ALERT' },
  { id: 'TC-R1-4', title: 'R1 wbc=4 (สูงกว่าเส้น wbc=3)', file: 'r11_w4_p1.jpg', expected: 'ALERT' },
  // R2 · plt (rbc 11 · wbc 1)
  { id: 'TC-R2-1', title: 'R2 plt=3 (ต่ำกว่าเส้น plt=4)', file: 'r11_w1_p3.jpg', expected: 'OK' },
  { id: 'TC-R2-2', title: 'R2 plt=4 (เท่ากับเส้น)', file: 'r11_w1_p4.jpg', expected: 'WARN' },
  { id: 'TC-R2-3', title: 'R2 plt=5 (สูงกว่าเส้น)', file: 'r11_w1_p5.jpg', expected: 'WARN' },
  // R3 · rbc (wbc 1 · plt 1)
  { id: 'TC-R3-1', title: 'R3 rbc=4 (ต่ำกว่าเส้น rbc=5)', file: 'r4_w1_p1.jpg', expected: 'ALERT' },
  { id: 'TC-R3-2', title: 'R3 rbc=5 (เท่ากับเส้น rbc=5)', file: 'r5_w1_p1.jpg', expected: 'WARN' },
  { id: 'TC-R3-3', title: 'R3 rbc=6 (สูงกว่าเส้น rbc=5)', file: 'r6_w1_p1.jpg', expected: 'WARN' },
  { id: 'TC-R3-4', title: 'R3 rbc=7 (ต่ำกว่าเส้น rbc=8)', file: 'r7_w1_p1.jpg', expected: 'WARN' },
  { id: 'TC-R3-5', title: 'R3 rbc=8 (เท่ากับเส้น rbc=8)', file: 'r8_w1_p1.jpg', expected: 'OK' },
  { id: 'TC-R3-6', title: 'R3 rbc=9 (สูงกว่าเส้น rbc=8)', file: 'r9_w1_p1.jpg', expected: 'OK' },
  // R4 · T
  { id: 'TC-R4-1', title: 'R4 T=0', file: 'r0_w0_p0.jpg', expected: 'INVALID' },
  { id: 'TC-R4-2', title: 'R4 T=1 (rbc 0 → R3 ALERT)', file: 'r0_w1_p0.jpg', expected: 'ALERT' },
  { id: 'TC-R4-3', title: 'R4 T=39', file: 'r37_w1_p1.jpg', expected: 'OK' },
  { id: 'TC-R4-4', title: 'R4 T=40', file: 'r38_w1_p1.jpg', expected: 'OK' },
  { id: 'TC-R4-5', title: 'R4 T=41', file: 'r39_w1_p1.jpg', expected: 'INVALID' },
  { id: 'TC-R4-6', title: 'R4 T=2 (สูงกว่าเส้น T=1 · R3 ALERT)', file: 'r0_w1_p1.jpg', expected: 'ALERT' },
  // G7 · ลำดับสถานะ
  { id: 'TC-PRI-1', title: 'G7 r39_w3_p0 (T 42) INVALID ชนะ ALERT', file: 'r39_w3_p0.jpg', expected: 'INVALID' },
  { id: 'TC-PRI-2', title: 'G7 r6_w3_p1 ALERT (R1) ชนะ WARN (R3)', file: 'r6_w3_p1.jpg', expected: 'ALERT' },
  { id: 'TC-PRI-3', title: 'G7 r11_w3_p4 ALERT (R1) ชนะ WARN (R2)', file: 'r11_w3_p4.jpg', expected: 'ALERT' },
  { id: 'TC-PRI-4', title: 'G7 r6_w2_p4 WARN หลายกติกาได้ WARN', file: 'r6_w2_p4.jpg', expected: 'WARN' },
  // รูปแบบจำลอง
  { id: 'TC-MOCK-1', title: 'ชื่อไฟล์ไม่ตรงรูปแบบ slide.jpg ได้ค่าตั้งต้น r12_w1_p1', file: 'slide.jpg', expected: 'OK' },
  { id: 'TC-MOCK-2', title: 'ข้อความต่อท้าย r11_w2_p1_a.jpg อ่านส่วนนำหน้า', file: 'r11_w2_p1_a.jpg', expected: 'WARN' },
  { id: 'TC-MOCK-3', title: 'ไฟล์ PNG r11_w3_p1.png ใช้รูปแบบเดียวกัน', file: 'r11_w3_p1.png', expected: 'ALERT' },
];

test.describe('กติกาสถานะ R1–R4 · G7 · รูปแบบจำลอง', () => {
  test.beforeEach(async () => {
    await resetAll();
  });

  for (const c of CASES) {
    test(`${c.id} ${c.title} → ${c.expected}`, async ({ page }) => {
      await login(page, 'staff1');
      const r = await submitBatch(page, [makeFile(c.file)]);
      expectAccepted(r);
      const rows = await waitForFinal(page, [c.file], { timeoutMs: 60_000 });
      const row = one(rows, c.file);
      await expect(page.locator(`[data-testid="result-row"][data-item="${c.file}"]`)).toBeVisible();
      expect(row.status, `${c.file} → data-status`).toBe(c.expected);
      // README ไม่กำหนดค่าก่อนแก้ผล: ยอมรับค่าว่างหรือค่าเท่าผลของระบบ
      expect(['', c.expected], 'ยังไม่แก้ผล data-original-status ต้องว่างหรือเท่าผลของระบบ').toContain(row.originalStatus);
      expect(row.unit).toBe('U1');
      expect(row.urgent).toBe('false');
    });
  }
});
