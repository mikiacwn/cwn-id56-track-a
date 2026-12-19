#!/usr/bin/env node
// ฉาก GPU 3 ไฟล์ (README กลาง ขั้นที่ 6) → hw/evidence/gif/gpu-<scene>.gif · GIF 10 fps · กว้าง 960 px · ≤ 20 วินาที · ≤ 3 MB
// รันบนเครื่องเรา (เว็บ :3430 โหมด GPU ต่อ tunnel 18080 → NGINX :8080 ที่เช่า) จากโฟลเดอร์ hw/test/e2e
//
//   node scripts/gpu-scene.mjs --scene e2e --hidden-dir ~/hidden_eval_local --nonce $HW_NONCE   (ช่วง serve)
//   node scripts/gpu-scene.mjs --scene load --seconds 20                                         (ช่วง load · c3 + web_feeder.py)
//   node scripts/gpu-scene.mjs --scene failover --start-at 2026-12-20T03:10:00Z                  (ช่วง failover · t0 เดียวกับ failover.py)
//
// - e2e: staff1 ส่ง 10 ไฟล์แรกของ ORDER ผ่านหน้า /submit → หน้า /results จนได้สถานะสุดท้ายครบ → admin1 หน้า /telemetry
//   (แล้วรัน hw/app/tools/make_e2e.py เก็บ request_id · x_upstream · สถานะ ลง results/deploy/E2E.md)
// - load: admin1 หน้า /telemetry --seconds วินาที (ต้องมี web_feeder.py ป้อนงาน ตัวนับจึงขยับ)
// - failover: admin1 หน้า /telemetry ช่วง t0+25 ถึง t0+45 วินาที (failover.py --start-at t0 จะ kill GPU1 ที่ t0+30)
// - build-stamp ถูกตรึงไว้ที่ขอบล่างของจอด้วย CSS ตอนอัดเท่านั้น (ไม่แก้เว็บ) ให้เห็นในทุกเฟรม · ตรวจว่ามี instance id
import { chromium } from '@playwright/test';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HW = path.resolve(HERE, '..', '..', '..');
const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, v, i, arr) => (v.startsWith('--') ? [...acc, [v.slice(2), arr[i + 1]?.startsWith('--') || arr[i + 1] === undefined ? '1' : arr[i + 1]]] : acc), []),
);
const SCENE = args.scene;
const BASE = args.web ?? process.env.BASE_URL ?? 'http://127.0.0.1:3430';
const PASSWORD = process.env.HW_PASSWORD ?? 'Hw-test-pass';
const OUT_DIR = args['out-dir'] ?? path.join(HW, 'evidence', 'gif');
const FFMPEG = process.env.FFMPEG ?? (fs.existsSync('/opt/homebrew/bin/ffmpeg') ? '/opt/homebrew/bin/ffmpeg' : 'ffmpeg');
const INSTANCE = args['instance-id'] ?? process.env.VAST_INSTANCE_ID ?? '';
const VIEW = { width: 1280, height: 720 };
const MAX_SEC = 20, MAX_BYTES = 3 * 1024 * 1024, WIDTH = 960, FPS = 10;
const FINAL = ['OK', 'WARN', 'ALERT', 'INVALID', 'ERROR'];

if (!['e2e', 'load', 'failover'].includes(SCENE)) {
  console.error('ใช้: --scene e2e|load|failover'); process.exit(2);
}
const log = (m) => console.log(`${new Date().toISOString()} [${SCENE}] ${m}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, Math.max(0, ms)));

const PIN_CSS = `[data-testid="build-stamp"]{position:fixed!important;left:0;right:0;bottom:0;z-index:2147483647}
body{padding-bottom:34px}`;

async function login(page, user) {
  await page.goto(`${BASE}/login`);
  await page.getByTestId('login-username').fill(user);
  await page.getByTestId('login-password').fill(PASSWORD);
  await page.getByTestId('login-submit').click();
  await page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 15000 });
}

async function stamp(page) {
  const s = page.getByTestId('build-stamp');
  await s.waitFor({ timeout: 10000 });
  const t = (await s.textContent()) ?? '';
  const mode = await s.getAttribute('data-ai-mode');
  if (mode !== 'gpu') log(`⚠ AI_MODE=${mode} (ต้องเป็น gpu ในวันเช่า)`);
  if (INSTANCE && !t.includes(INSTANCE)) log(`⚠ build-stamp ไม่มี instance ${INSTANCE}: "${t}"`);
  if (!(await s.getAttribute('data-instance'))) log('⚠ build-stamp ไม่มี instance id (ตั้ง VAST_INSTANCE_ID ใน .env แล้ว up -d web)');
  return t;
}

function orderFiles(hiddenDir, nonce, n) {
  const dir = hiddenDir.replace(/^~(?=$|\/)/, os.homedir());
  const ids = fs.readFileSync(path.join(dir, 'manifest.csv'), 'utf8').trim().split(/\r?\n/).slice(1).map((l) => l.split(',')[0].trim()).filter(Boolean);
  const key = (id) => createHash('sha256').update(`${nonce}:${id}`).digest('hex');
  ids.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
  return ids.slice(0, n).map((id) => {
    const f = fs.readdirSync(dir).find((x) => x.startsWith(`${id}.`) && /\.(jpe?g|png|bmp)$/i.test(x));
    if (!f) throw new Error(`ไม่พบภาพของ ${id} ใน ${dir}`);
    return path.join(dir, f);
  });
}

async function telemetry(page, untilMs, onShown) {
  await page.goto(`${BASE}/telemetry`);
  await stamp(page);
  onShown?.();
  const t_end = untilMs;
  while (Date.now() < t_end) {
    await sleep(1000);
    const rows = await page.getByTestId('upstream-row').allTextContents().catch(() => []);
    log(`upstream ${rows.length} แถว · ${rows.map((r) => r.replace(/\s+/g, ' ').slice(0, 60)).join(' | ')}`);
  }
}

function toGif(video, gif, skip = 0, maxDur = Infinity) {
  // skip = วินาทีแรกของวิดีโอที่ยังเป็นหน้าว่าง (ก่อนหน้าแรกโหลดเสร็จ) ตัดทิ้ง
  const full = parseFloat(execFileSync(FFMPEG.replace(/ffmpeg$/, 'ffprobe'), ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', video]).toString());
  skip = Math.max(0, Math.min(skip, full - 1));
  const dur = Math.min(full - skip, maxDur);
  const speed = dur > MAX_SEC ? `setpts=PTS*${(MAX_SEC - 0.2) / dur},` : '';
  for (const colors of [256, 128, 96, 64, 48, 32]) {
    const vf = `${speed}fps=${FPS},scale=${WIDTH}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=${colors}:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle`;
    execFileSync(FFMPEG, ['-v', 'error', '-y', '-ss', skip.toFixed(2), '-t', dur.toFixed(2), '-i', video, '-vf', vf, '-loop', '0', gif]);
    const size = fs.statSync(gif).size;
    if (size <= MAX_BYTES) return { dur, size, colors, sped: !!speed };
  }
  throw new Error(`${gif} ใหญ่เกิน 3 MB แม้ลดสีแล้ว`);
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gpu-scene-'));
const browser = await chromium.launch();
try {
  let seconds = Number(args.seconds ?? 20);
  if (SCENE === 'failover') {
    if (!args['start-at']) throw new Error('--start-at <UTC ISO> ต้องตรงกับ failover.py --start-at');
    const t0 = Date.parse(args['start-at']);
    const lead = t0 + 25000 - Date.now();
    if (lead < 3000) throw new Error(`เลยเวลา t0+25 แล้ว (${Math.round(lead / 1000)} s)`);
    log(`รอถึง t0+25 s อีก ${Math.round(lead / 1000)} s`);
  }
  // ล็อกอินก่อนใน context ที่ไม่อัด แล้วใช้ storage state ชั่วคราว (ใน tmp · ลบเมื่อจบ)
  const pre = await browser.newContext({ viewport: VIEW });
  const users = SCENE === 'e2e' ? ['staff1', 'admin1'] : ['admin1'];
  const states = {};
  for (const u of users) {
    await pre.clearCookies();
    const p = await pre.newPage();
    await login(p, u);
    states[u] = path.join(tmp, `${u}.json`);
    await pre.storageState({ path: states[u] });
    await p.close();
  }
  await pre.close();

  if (SCENE === 'failover') await sleep(Date.parse(args['start-at']) + 25000 - Date.now() - 1500);
  const ctx = await browser.newContext({ viewport: VIEW, recordVideo: { dir: tmp, size: VIEW }, storageState: states[users[0]] });
  await ctx.addInitScript((css) => {
    document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); });
  }, PIN_CSS);
  const page = await ctx.newPage();
  const t_rec = Date.now();
  let t_shown = null;
  const shown = () => { if (t_shown === null) t_shown = Date.now(); };

  if (SCENE === 'e2e') {
    if (!args['hidden-dir'] || !(args.nonce ?? process.env.HW_NONCE)) throw new Error('ต้องมี --hidden-dir และ --nonce (หรือ HW_NONCE)');
    const files = orderFiles(args['hidden-dir'], args.nonce ?? process.env.HW_NONCE, Number(args.n ?? 10));
    const names = files.map((f) => path.basename(f));
    await page.goto(`${BASE}/submit`);
    await stamp(page);
    shown();
    await page.getByTestId('submit-files').setInputFiles(files);
    await sleep(800);
    await page.getByTestId('submit-send').click();
    await page.waitForLoadState('networkidle').catch(() => undefined);
    await sleep(800);
    await page.goto(`${BASE}/results`);
    const deadline = Date.now() + Number(args.wait ?? 90) * 1000;
    for (;;) {
      const items = await page.evaluate(async () => (await (await fetch('/api/results')).json()).items);
      const latest = new Map();
      for (const it of items) if (!latest.has(it.filename)) latest.set(it.filename, it);
      const done = names.filter((n) => latest.has(n) && FINAL.includes(latest.get(n).status)).length;
      log(`สถานะสุดท้าย ${done}/${names.length}`);
      if (done === names.length) break;
      if (Date.now() > deadline) throw new Error('หมดเวลารอสถานะสุดท้าย');
      await sleep(1000);
      await page.getByTestId('results-refresh').click().catch(() => page.reload());
    }
    await page.getByTestId('results-refresh').click().catch(() => page.reload());
    await sleep(2500);
    await ctx.clearCookies();
    await ctx.addCookies(JSON.parse(fs.readFileSync(states.admin1, 'utf8')).cookies);
    await telemetry(page, Date.now() + 4000);
  } else if (SCENE === 'failover') {
    await telemetry(page, Date.parse(args['start-at']) + 45000, shown);   // หน้าเริ่มแสดง ≈ t0+25
  } else {
    await telemetry(page, Date.now() + Math.min(seconds, MAX_SEC - 1) * 1000, shown);
  }
  const video = page.video();
  await ctx.close();
  const src = await video.path();
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const gif = path.join(OUT_DIR, `gpu-${SCENE}.gif`);
  let skip = ((t_shown ?? t_rec) - t_rec) / 1000 - 0.3, maxDur = Infinity;
  if (SCENE === 'failover') {
    const t25 = Date.parse(args['start-at']) + 25000;
    skip = Math.max(skip, (t25 - t_rec) / 1000);          // GIF เริ่มที่ t0+25 พอดี (ถ้าหน้าโหลดทัน)
    maxDur = 20;
    log(`ช่วงในภาพ ≈ t0+${((t_rec + skip * 1000 - Date.parse(args['start-at'])) / 1000).toFixed(1)} s ถึง t0+${((t_rec + skip * 1000 - Date.parse(args['start-at'])) / 1000 + 20).toFixed(1)} s`);
  } else if (SCENE === 'load') maxDur = Math.min(seconds, MAX_SEC);
  const r = toGif(src, gif, skip, maxDur);
  log(`→ ${gif} · วิดีโอ ${r.dur.toFixed(1)} s${r.sped ? ' (เร่งให้ ≤ 20 s)' : ''} · ${(r.size / 1024).toFixed(0)} KB · ${r.colors} สี`);
  if (args['keep-video']) fs.copyFileSync(src, gif.replace(/\.gif$/, '.webm'));
} finally {
  await browser.close();
  fs.rmSync(tmp, { recursive: true, force: true });
}
