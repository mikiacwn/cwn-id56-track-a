# DATA-CARD · hw-56a-3725t0

- Dataset: `roboflow-100/bccd-ouzjz` รุ่น 2 (Roboflow Universe · CC BY 4.0) · export `yolov8`
- ใช้ Training Set 255 ภาพ และ Validation Set 73 ภาพ ทั้งหมด · **ไม่ใช้ Test Set (36 ภาพ)** และไม่ได้แตกไฟล์ test ลงดิสก์
- seed 1201939752 (ไม่มีการสุ่มแบ่ง ใช้ split ตามต้นฉบับ)
- ชื่อคลาสใน data.yaml: 0 = `Platelets` · 1 = `RBC` · 2 = `WBC`

| split | ภาพ | ภาพไม่มีกรอบ | RBC กรอบ (เฉลี่ย/มากสุด) | WBC กรอบ (เฉลี่ย/มากสุด) | Platelets กรอบ (เฉลี่ย/มากสุด) |
|---|---:|---:|---:|---:|---:|
| train | 255 | 0 | 2938 (11.52/27) | 263 (1.03/2) | 249 (0.98/6) |
| val | 73 | 0 | 819 (11.22/19) | 72 (0.99/2) | 76 (1.04/4) |

รวม 328 ภาพ (train 255 + val 73)
