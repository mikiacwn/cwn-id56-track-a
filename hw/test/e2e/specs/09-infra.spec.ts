import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import {
  login, switchUser, resetAll, submitBatch, expectAccepted, waitForFinal, many, readTelemetry, readNginxLog, NGINX_LOG, compose,
  ALLOW_DOCKER, getHealth,
} from '../helpers';

/** V15 กระจายโหลด 2 upstream · V16 Failover เมื่อหยุด mock-ai-1 (README ส่วนที่ 1 · 4 · 5) */
test.describe('Load balance และ Failover (โหมดจำลอง)', () => {
  test.beforeEach(async () => resetAll());

  test('TC-LB-1 ส่ง 30 รายการ → upstream-row 2 แถว data-count > 0 ทั้งคู่ และ nginx_access.log มี upstream 2 ที่อยู่', async ({ page }) => {
    await login(page, 'staff1');
    const files = many(30, 'lb');
    expectAccepted(await submitBatch(page, files));
    const rows = await waitForFinal(page, files.map((f) => f.name), { timeoutMs: 60_000 });
    expect(rows.every((r) => r.status === 'OK')).toBe(true);
    const usedUpstreams = new Set(rows.map((r) => r.upstream));
    expect(usedUpstreams.size, 'data-upstream ของ 30 แถวต้องมี 2 ค่า').toBeGreaterThanOrEqual(2);

    await switchUser(page, 'admin1');
    const t = await readTelemetry(page);
    expect(t.upstreams, 'upstream-row 2 แถว').toHaveLength(2);
    for (const u of t.upstreams) {
      expect(u.count, `${u.upstream} data-count > 0`).toBeGreaterThan(0);
      expect(u.state, `${u.upstream} data-state`).toBe('up');
    }
    expect(t.upstreams.reduce((s, u) => s + u.count, 0), 'ผลรวม data-count = จำนวนคำตอบหลัง reset').toBeGreaterThanOrEqual(30);
    // data-upstream ของ upstream-row ใช้ค่าเดียวกับ X-Upstream ที่บันทึกในแถวผล
    for (const u of usedUpstreams) expect(t.upstreams.map((x) => x.upstream)).toContain(u);

    // ล็อก NGINX (mount ที่ hw/app/logs/nginx_access.log)
    expect(fs.existsSync(NGINX_LOG), `ต้องมี ${NGINX_LOG}`).toBe(true);
    const log = readNginxLog();
    expect(log.upstreams.size, 'nginx_access.log ต้องมี upstream ≥ 2 ที่อยู่').toBeGreaterThanOrEqual(2);
    const ids = rows.map((r) => r.requestId).filter((x) => x);
    expect(ids.length).toBe(30);
    const found = ids.filter((id) => log.byRequestId.has(id));
    expect(found.length, 'data-request-id ทุกแถวต้องพบในล็อก NGINX').toBe(30);
  });

  test('TC-FO-1 docker compose stop mock-ai-1 → รอ 10 วินาที → ส่ง 20 รายการ → ได้สถานะสุดท้ายไม่ใช่ ERROR ครบ 20', async ({ page }) => {
    test.skip(!ALLOW_DOCKER, 'ต้องตั้ง ALLOW_DOCKER=1 จึงหยุด/เปิด container ได้');
    test.setTimeout(300_000);
    await login(page, 'staff1');
    try {
      compose('stop', 'mock-ai-1');
      await page.waitForTimeout(10_000);
      const files = many(20, 'fo');
      expectAccepted(await submitBatch(page, files));
      const rows = await waitForFinal(page, files.map((f) => f.name), { timeoutMs: 120_000 });
      expect(rows).toHaveLength(20);
      const errs = rows.filter((r) => r.status === 'ERROR');
      expect(errs.map((r) => r.item), 'ต้องไม่มี ERROR').toEqual([]);
      expect(rows.every((r) => r.status === 'OK')).toBe(true);

      // data-state: upstream ที่ถูกหยุดต้องเป็น down (ไม่มีคำตอบใน 30 วินาทีล่าสุดขณะที่อีกตัวมี) อีกตัว up
      await switchUser(page, 'admin1');
      await expect
        .poll(async () => (await readTelemetry(page)).upstreams.map((u) => u.state).sort(), {
          message: 'upstream-row ต้องเป็น down 1 แถว และ up 1 แถว',
          timeout: 20_000,
          intervals: [2_000],
        })
        .toEqual(['down', 'up']);
    } finally {
      compose('start', 'mock-ai-1');
      // รอให้ระบบพร้อมก่อน test ถัดไป
      for (let i = 0; i < 30; i++) {
        if ((await getHealth().catch(() => ({ status: 0 }))).status === 200) break;
        await new Promise((r) => setTimeout(r, 1_000));
      }
      await new Promise((r) => setTimeout(r, 5_000));
    }
  });
});
