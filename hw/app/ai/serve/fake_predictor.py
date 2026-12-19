"""ตัวทำนายปลอมสำหรับ "ซ้อม" ระบบเสิร์ฟบนเครื่องเรา (CPU · ไม่มี ultralytics/torch) · ห้ามใช้บนเครื่องที่เช่า

เปิดด้วย HW_FAKE_MODEL=1 เท่านั้น · /health และทุกคำตอบมี "fake": true และ eval_hidden.py ปฏิเสธ upstream ที่ fake
(กันลืมตั้งค่าแล้วได้ผลปลอมในการวัดจริง)

FAKE_BASE_MS (ค่าเริ่ม 8) + FAKE_PER_IMG_MS (ค่าเริ่ม 2) × จำนวนภาพในชุด = เวลาที่ "GPU" ใช้ต่อ 1 batch
"""
from __future__ import annotations

import hashlib
import os
import random
import time
from typing import Any

import numpy as np


class FakePredictor:
    def __init__(self, settings):
        self.s = settings
        self.model = "fake"
        self.base = float(os.environ.get("FAKE_BASE_MS", "8")) / 1000.0
        self.per = float(os.environ.get("FAKE_PER_IMG_MS", "2")) / 1000.0

    def load(self) -> None:
        pass

    def warmup(self) -> None:
        self.predict([np.zeros((480, 640, 3), dtype=np.uint8)])

    def predict(self, images: list[np.ndarray]) -> list[list[dict[str, Any]]]:
        time.sleep(self.base + self.per * len(images))
        out = []
        for img in images:
            rnd = random.Random(hashlib.sha256(img.tobytes()[:65536]).hexdigest())
            h, w = img.shape[:2]
            boxes = []
            for cls, n in (("RBC", rnd.randint(4, 16)), ("WBC", rnd.randint(0, 2)), ("Platelets", rnd.randint(0, 3))):
                for _ in range(n):
                    x, y = rnd.randint(0, max(1, w - 40)), rnd.randint(0, max(1, h - 40))
                    c = round(rnd.uniform(self.s.raw_conf, 0.99), 4)
                    boxes.append({"cls": cls, "conf": c, "xyxy": [x, y, x + 40, y + 40]})
            boxes.sort(key=lambda b: -b["conf"])
            out.append(boxes)
        return out
