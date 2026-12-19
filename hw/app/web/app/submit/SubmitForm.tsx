'use client';
import { useRef, useState } from 'react';
export default function SubmitForm() {
  const [err, setErr] = useState('');
  const [ok, setOk] = useState('');
  const [busy, setBusy] = useState(false);
  const sending = useRef(false); // กันกดส่งซ้ำ: ref เปลี่ยนทันที ต่างจาก state ที่รอ render ใหม่
  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setErr(''); setOk(''); setBusy(true);
    try {
      const res = await fetch('/api/submit', { method: 'POST', body: new FormData(e.currentTarget) });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) setErr(j.error || `ส่งไม่สำเร็จ (HTTP ${res.status})`);
      else setOk(`รับแล้ว ${j.size} ภาพ · ดูผลที่หน้า ผล`);
    } catch { setErr('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'); }
    sending.current = false;
    setBusy(false);
  }
  return (
    <form onSubmit={onSubmit} style={{ display: 'grid', gap: 10, maxWidth: 420 }}>
      <input data-testid="submit-files" name="files" type="file" multiple accept="image/jpeg,image/png" />
      <label><input data-testid="submit-urgent" name="urgent" type="checkbox" value="true" /> ชุดด่วน</label>
      <button data-testid="submit-send" type="submit" disabled={busy}>ส่ง</button>
      {err && <p data-testid="submit-error" role="alert" style={{ color: '#a3161a' }}>{err}</p>}
      {ok && <p style={{ color: '#1d6b35' }}>{ok}</p>}
    </form>
  );
}
