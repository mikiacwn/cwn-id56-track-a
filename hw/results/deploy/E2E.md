# E2E · เว็บโหมด GPU → NGINX → ระบบแบบที่ 3 (hw-56a-3725t0)

- เวลาเก็บผล (UTC): 2026-12-20T05:06:03Z · ส่งผ่านหน้า /submit ในฉาก `evidence/gif/gpu-e2e.gif`
- instance id ของ Vast.ai: 66892951
- เส้นทาง: เว็บ :3430 (AI_MODE=gpu) → SSH tunnel 127.0.0.1:18080 → NGINX :8080 → upstream 8101–8104 / 8201–8204
- รายการ: 10 รายการแรกของ ORDER = sort(id, key=sha256(f"{NONCE}:{id}")) · ผู้ส่ง staff1
- `request_id` = header X-Request-Id ที่ NGINX ใส่ (= ช่องแรกของ nginx_access.log) · `x_upstream` = upstream ที่ตอบ

| # | id | ไฟล์ | สถานะ | request_id | x_upstream | กลุ่ม | rbc / wbc / plt |
|---|---|---|---|---|---|---|---|
| 1 | `8d2f71ee` | 8d2f71ee.jpg | OK | `a0af20fd796942128d4cc3641565fb55` ✓ | `127.0.0.1:8101` | GPU0 | 15 / 1 / 1 |
| 2 | `3dc36fb8` | 3dc36fb8.jpg | OK | `6215d08aaf8466e69c87ee061d09866d` ✓ | `127.0.0.1:8103` | GPU0 | 14 / 1 / 2 |
| 3 | `1f1301ee` | 1f1301ee.jpg | OK | `16f70d00733caac6ff2890a3d564f438` ✓ | `127.0.0.1:8104` | GPU0 | 27 / 1 / 0 |
| 4 | `147cf2f3` | 147cf2f3.jpg | OK | `87ee6e6fa435ff0ef834cc50ddc68176` ✓ | `127.0.0.1:8202` | GPU1 | 16 / 1 / 0 |
| 5 | `c0769d1b` | c0769d1b.jpg | OK | `e959dd5bf07ec7b82acbb0e0b0d2acdb` ✓ | `127.0.0.1:8203` | GPU1 | 12 / 1 / 1 |
| 6 | `17f1aa80` | 17f1aa80.jpg | OK | `54fd5fb7a831da8a866c9455020b6392` ✓ | `127.0.0.1:8102` | GPU0 | 16 / 1 / 2 |
| 7 | `7a910a26` | 7a910a26.jpg | OK | `ef24acbf20a088549977e39535ac1730` ✓ | `127.0.0.1:8201` | GPU1 | 12 / 1 / 1 |
| 8 | `3f8f62d8` | 3f8f62d8.jpg | OK | `8da34eacc3eef53a2e84918a6c7e4dee` ✓ | `127.0.0.1:8204` | GPU1 | 14 / 1 / 3 |
| 9 | `6f22b179` | 6f22b179.jpg | WARN | `67f0e966207de19aa5ba4e22db40f624` ✓ | `127.0.0.1:8101` | GPU0 | 17 / 2 / 2 |
| 10 | `eabc3c99` | eabc3c99.jpg | OK | `b5b783ebb81a5aff961bdca3743e0813` ✓ | `127.0.0.1:8103` | GPU0 | 22 / 1 / 1 |

กลุ่ม GPU ที่ตอบ: GPU0, GPU1 · ตรวจกับ nginx_access.log: ผ่านทุกบรรทัด
