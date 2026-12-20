# cost · ค่าเช่า GPU (hw-56a-3725t0)

> TODO: เมื่อ export Billing CSV แล้ว (1–24 ชั่วโมงหลังลบเครื่อง · ลบเครื่อง 2026-12-20T05:51:46Z) ให้สร้างไฟล์นี้ใหม่ด้วย
> `python3 hw/app/tools/fill_reports.py cost --billing ~/hw56a_out/vast_billing.csv --instance-id 66892951 --force`
> ช่องที่มาจาก `vast_billing.csv` ยังเป็น TODO · ช่องอื่นมาจาก `vast_instance_start.json` / `vast_instance_end.json` (branch `evidence-live`)

| instance id | ป้ายเครื่อง | รุ่น GPU | ราคาต่อชั่วโมง (USD) | เริ่ม (UTC) | จบ (UTC) | ค่า GPU | ค่า disk | ค่ารับส่งข้อมูล | **ยอดรวม (USD)** |
|---|---|---|---|---|---|---|---|---|---|
| 66892951 | hw-56a-3725t0 | 2× RTX 3090 | 0.3941 (ตาม `dph_total` ของ instance) | 2026-12-20T04:34:11Z | 2026-12-20T05:51:46Z (ลบเครื่อง) | TODO | TODO | TODO | **TODO** |

ยอดรวมทั้งหมด: **TODO USD** · export บิลเมื่อ TODO (1–24 ชั่วโมงหลังลบเครื่อง)

เครื่องที่เปิดไม่ขึ้นหรือลบทิ้งระหว่างทาง: ไม่มี (เช่าเครื่องเดียวต่อเนื่องตั้งแต่ setup จนถึง teardown)
