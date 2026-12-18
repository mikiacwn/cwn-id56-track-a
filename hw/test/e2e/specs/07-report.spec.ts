import { test, expect, Page } from '@playwright/test';
import {
  login, switchUser, resetAll, setDispatcherPaused, submitBatch, expectAccepted, waitForFinal, chunk, fileOf, many,
  readReport, unitRow, todayBangkok, expectedOkRate, downloadCsv, overrideItem, CSV_HEADER, UploadFile, UserName,
} from '../helpers';

/**
 * G9 อัตราปกติรายวัน · G10 สีแดง (< 70.0) · G11 CSV · หน้า /report
 * ตัวเลขทุกชุดสร้างจากไฟล์รูปแบบจำลองของวันนี้ (Asia/Bangkok)
 */
type Counts = Partial<Record<'OK' | 'WARN' | 'ALERT' | 'INVALID' | 'ERROR', number>>;

function filesFor(c: Counts, tag: string): UploadFile[] {
  const out: UploadFile[] = [];
  for (const [status, n] of Object.entries(c) as [keyof typeof fileOf, number][]) {
    for (let i = 1; i <= n; i++) out.push(fileOf[status](`${tag}${status.toLowerCase()}${String(i).padStart(3, '0')}`));
  }
  return out;
}

/** ผู้ส่งงานส่งรายการตามจำนวนสถานะที่ต้องการ แล้วรอสถานะสุดท้ายครบ */
async function seed(page: Page, user: UserName, c: Counts, tag: string): Promise<UploadFile[]> {
  await switchUser(page, user);
  const files = filesFor(c, tag);
  for (const b of chunk(files, 30)) expectAccepted(await submitBatch(page, b));
  await waitForFinal(page, files.map((f) => f.name), { timeoutMs: 120_000 });
  return files;
}

async function u1(page: Page) {
  await switchUser(page, 'reviewer1');
  return unitRow(await readReport(page), 'U1');
}

test.describe('G9 อัตราปกติรายวัน', () => {
  test.beforeEach(async () => resetAll());

  test('TC-G9-1 ตัวหารเป็น 0 (มีแต่ INVALID และ ERROR) → data-ok-rate=NA · total นับ INVALID และ ERROR', async ({ page }) => {
    await seed(page, 'staff1', { INVALID: 1, ERROR: 1 }, 'g91');
    const r = await u1(page);
    expect(r.okRate).toBe('NA');
    expect(r.total).toBe('2');
    expect(r.nInvalid).toBe('1');
    expect(r.nError).toBe('1');
  });

  test('TC-G9-2 OK 7 · WARN 3 · INVALID 2 · ERROR 1 → 70.0 (ไม่นับ INVALID/ERROR) total 13', async ({ page }) => {
    await seed(page, 'staff1', { OK: 7, WARN: 3, INVALID: 2, ERROR: 1 }, 'g92');
    const r = await u1(page);
    expect(expectedOkRate(7, 3, 0)).toBe('70.0');
    expect(r.okRate).toBe('70.0');
    expect([r.total, r.nOk, r.nWarn, r.nAlert, r.nInvalid, r.nError]).toEqual(['13', '7', '3', '0', '2', '1']);
  });

  test('TC-G9-3 ใช้สถานะหลังแก้ผล: แก้ OK 1 รายการเป็น WARN → 60.0 และขึ้นแดง', async ({ page }) => {
    const files = await seed(page, 'staff1', { OK: 7, WARN: 3 }, 'g93');
    expect((await u1(page)).okRate).toBe('70.0');
    const target = files.find((f) => f.name.includes('ok'))!;
    const o = await overrideItem(page, target.name, 'WARN', 'แก้ผลเพื่อทดสอบรายงาน');
    expect(o.errorText).toBeNull();
    const r = unitRow(await readReport(page), 'U1');
    expect(r.okRate).toBe('60.0');
    expect(r.nOk).toBe('6');
    expect(r.nWarn).toBe('4');
    expect(r.alert).toBe('red');
  });

  test('TC-G9-4 ปัดครึ่งขึ้น: OK 1 · WARN 15 (6.25) → 6.3', async ({ page }) => {
    await seed(page, 'staff1', { OK: 1, WARN: 15 }, 'g94');
    expect(expectedOkRate(1, 15, 0)).toBe('6.3');
    const r = await u1(page);
    expect(r.okRate).toBe('6.3');
    expect(r.alert).toBe('red');
  });
});

test.describe('G10 สีแดงที่ค่าขอบ 70.0', () => {
  test.beforeEach(async () => resetAll());

  test('TC-G10-1 OK 51 · WARN 22 (69.86 → 69.9) ต่ำกว่าเกณฑ์ 0.1 → red', async ({ page }) => {
    await seed(page, 'staff1', { OK: 51, WARN: 22 }, 'g101');
    expect(expectedOkRate(51, 22, 0)).toBe('69.9');
    const r = await u1(page);
    expect(r.okRate).toBe('69.9');
    expect(r.alert).toBe('red');
  });

  test('TC-G10-2 OK 7 · ALERT 3 (70.0) เท่ากับเกณฑ์ → none (ALERT อยู่ในตัวหาร)', async ({ page }) => {
    await seed(page, 'staff1', { OK: 7, ALERT: 3 }, 'g102');
    const r = await u1(page);
    expect(r.okRate).toBe('70.0');
    expect(r.alert).toBe('none');
  });

  test('TC-G10-3 OK 47 · WARN 20 (70.15 → 70.1) สูงกว่าเกณฑ์ 0.1 → none', async ({ page }) => {
    await seed(page, 'staff1', { OK: 47, WARN: 20 }, 'g103');
    expect(expectedOkRate(47, 20, 0)).toBe('70.1');
    const r = await u1(page);
    expect(r.okRate).toBe('70.1');
    expect(r.alert).toBe('none');
  });
});

test.describe('G11 CSV และหน้า /report', () => {
  test.beforeEach(async () => resetAll());
  test.afterEach(async () => setDispatcherPaused(false).catch(() => undefined));

  test('TC-G11-1 CSV คอลัมน์ตามลำดับ และตัวเลขตรงกับ report-row ทุกหน่วยงาน', async ({ page }) => {
    await seed(page, 'staff1', { OK: 7, WARN: 3, INVALID: 2, ERROR: 1 }, 'g111');
    await seed(page, 'staff2', { OK: 1, ALERT: 1 }, 'g112');
    await switchUser(page, 'reviewer1');
    const rows = await readReport(page);
    const date = await page.getByTestId('report-date').inputValue();
    const csv = await downloadCsv(page);
    expect(csv.header).toBe(CSV_HEADER);
    for (const unit of ['U1', 'U2']) {
      const r = unitRow(rows, unit);
      const c = csv.rows.filter((x) => x.unit === unit);
      expect(c, `CSV ต้องมีแถว ${unit} 1 แถว`).toHaveLength(1);
      expect(c[0].date).toBe(date);
      expect([c[0].total, c[0].ok, c[0].warn, c[0].alert, c[0].invalid, c[0].error, c[0].ok_rate]).toEqual([
        r.total, r.nOk, r.nWarn, r.nAlert, r.nInvalid, r.nError, r.okRate,
      ]);
    }
    expect(unitRow(rows, 'U2').okRate).toBe('50.0');
  });

  test('TC-RPT-1 /report เปิดมาเป็นวันนี้ (Asia/Bangkok) · 1 แถวต่อหน่วยงาน · total นับเฉพาะสถานะสุดท้าย', async ({ page }) => {
    await seed(page, 'staff1', { OK: 2 }, 'r1');
    await seed(page, 'staff2', { WARN: 1 }, 'r2');
    // รายการที่ยังไม่ได้สถานะสุดท้ายต้องไม่ถูกนับใน total
    await setDispatcherPaused(true);
    await switchUser(page, 'staff1');
    expectAccepted(await submitBatch(page, many(2, 'pend')));
    await switchUser(page, 'reviewer1');
    const rows = await readReport(page);
    expect(await page.getByTestId('report-date').inputValue()).toBe(todayBangkok());
    const units = rows.map((r) => r.unit);
    expect(new Set(units).size, 'data-unit ต้องไม่ซ้ำ').toBe(units.length);
    expect(unitRow(rows, 'U1').total).toBe('2');
    expect(unitRow(rows, 'U2').total).toBe('1');
    expect(unitRow(rows, 'U2').nWarn).toBe('1');
  });
});
