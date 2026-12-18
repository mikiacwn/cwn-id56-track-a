import * as fs from 'fs';
import * as path from 'path';

/**
 * สร้างไฟล์อัปโหลดในหน่วยความจำ ชื่อไฟล์เข้ารหัสผลของ mock ตาม "รูปแบบจำลอง" ของโจทย์ 9:
 *   r<rbc>_w<wbc>_p<plt>[ _<ข้อความต่อท้าย> ].jpg   ชื่อแบบอื่น = r12_w1_p1
 * และคำพิเศษของ README: `poison` (500 ทุกครั้ง) · `fail2` (500 สองครั้งแรก)
 * เนื้อภาพไม่มีผลในโหมดจำลอง แต่เป็น JPG / PNG จริง (magic bytes ถูก) ขนาด 640 × 480
 */
export type UploadFile = { name: string; mimeType: string; buffer: Buffer };
export type ImgType = 'jpg' | 'png' | 'gif';

const FIX = path.join(__dirname, '..', 'fixtures');
const BASE: Record<ImgType, Buffer> = {
  jpg: fs.readFileSync(path.join(FIX, 'base.jpg')),
  png: fs.readFileSync(path.join(FIX, 'base.png')),
  gif: fs.readFileSync(path.join(FIX, 'base.gif')),
};
const MIME: Record<ImgType, string> = { jpg: 'image/jpeg', png: 'image/png', gif: 'image/gif' };

/** 5 MB ตาม G2 = 5 × 1024 × 1024 ไบต์ */
export const MAX_BYTES = 5 * 1024 * 1024;

/** ชื่อไฟล์รูปแบบจำลอง เช่น mockName(11,1,2,'a') → r11_w1_p2_a.jpg */
export function mockName(rbc: number, wbc: number, plt: number, suffix?: string, ext: ImgType = 'jpg'): string {
  return `r${rbc}_w${wbc}_p${plt}${suffix ? `_${suffix}` : ''}.${ext}`;
}

/** สร้างไฟล์ 1 ไฟล์ · sizeBytes = ขนาดพอดี (เติม 0x00 หลัง marker จบภาพ) */
export function makeFile(name: string, opts: { type?: ImgType; sizeBytes?: number } = {}): UploadFile {
  const type = opts.type ?? (path.extname(name).slice(1).toLowerCase().replace('jpeg', 'jpg') as ImgType);
  const base = BASE[type] ?? BASE.jpg;
  let buffer = base;
  if (opts.sizeBytes !== undefined) {
    if (opts.sizeBytes < base.length) throw new Error(`sizeBytes ${opts.sizeBytes} < ขนาดภาพฐาน ${base.length}`);
    buffer = Buffer.concat([base, Buffer.alloc(opts.sizeBytes - base.length, 0)]);
  }
  return { name, mimeType: MIME[type] ?? 'application/octet-stream', buffer };
}

/** ไฟล์รูปแบบจำลองจากค่า rbc/wbc/plt */
export function mockFile(rbc: number, wbc: number, plt: number, suffix?: string, ext: ImgType = 'jpg'): UploadFile {
  return makeFile(mockName(rbc, wbc, plt, suffix, ext));
}

/** n ไฟล์ชื่อไม่ซ้ำ เช่น many(30, 'n', 11,1,1) → r11_w1_p1_n01.jpg … r11_w1_p1_n30.jpg */
export function many(n: number, prefix: string, rbc = 11, wbc = 1, plt = 1, startAt = 1): UploadFile[] {
  return Array.from({ length: n }, (_, i) =>
    mockFile(rbc, wbc, plt, `${prefix}${String(i + startAt).padStart(2, '0')}`),
  );
}

/** ไฟล์ OK / WARN / INVALID / ERROR สำหรับสร้างตัวเลขรายงาน (TEST-DATA ข้อ 3) */
export const fileOf = {
  OK: (tag: string) => mockFile(11, 1, 1, tag),
  WARN: (tag: string) => mockFile(11, 2, 1, tag),
  ALERT: (tag: string) => mockFile(11, 3, 1, tag),
  INVALID: (tag: string) => mockFile(0, 0, 0, tag),
  ERROR: (tag: string) => mockFile(11, 1, 1, `poison_${tag}`),
};

/** แบ่งรายการเป็นชุดละไม่เกิน size (G1: ≤ 30) */
export function chunk<T>(arr: T[], size = 30): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < arr.length; i += size) out.push(arr.slice(i, i + size));
  return out;
}
