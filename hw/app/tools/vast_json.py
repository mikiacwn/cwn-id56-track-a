#!/usr/bin/env python3
"""BloodCount · ไฟล์หลักฐานของ Vast.ai (stdlib · ไม่เรียก API เอง)

  # เก็บผลของ `vastai show instance <id> --raw` แบบลบค่าลับ (extra_env · jupyter_token · onstart · ssh_key)
  vastai show instance <id> --raw | python3 hw/app/tools/vast_json.py strip - > vast_instance_start.json
  # หลังลบเครื่อง: บรรทัดแรกเป็นเวลา UTC แล้วตามด้วยผลของ `vastai show instances` · ตรวจว่าไม่มีป้าย hw-56a-3725t0
  vastai show instances | python3 hw/app/tools/vast_json.py empty - > instances_empty.txt
  python3 hw/app/tools/vast_json.py --self-test
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys

SECRET_KEYS = ("extra_env", "jupyter_token", "onstart", "ssh_key")
LABEL = "hw-56a-3725t0"
REMOVED = "<removed>"
# ค่าที่ดูเหมือนความลับแม้อยู่ใน key อื่น (token ยาว · private key)
SECRET_VALUE = re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|\b[A-Fa-f0-9]{48,}\b)")


def strip(obj):
    if isinstance(obj, dict):
        return {k: (REMOVED if k in SECRET_KEYS or k.startswith(SECRET_KEYS) else strip(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [strip(v) for v in obj]
    if isinstance(obj, str) and SECRET_VALUE.search(obj):
        return REMOVED
    return obj


def cmd_strip(text: str) -> str:
    data = json.loads(text)
    out = strip(data)
    left = [k for k in SECRET_KEYS if re.search(rf'"{k}"\s*:\s*"(?!{REMOVED})', json.dumps(out))]
    if left:
        raise SystemExit(f"ยังมีค่าลับ: {left}")
    if isinstance(out, dict) and out.get("label") not in (None, LABEL):
        print(f"⚠ label = {out.get('label')!r} (ต้องเป็น {LABEL})", file=sys.stderr)
    return json.dumps(out, ensure_ascii=False, indent=2) + "\n"


def cmd_empty(text: str) -> str:
    if LABEL in text:
        raise SystemExit(f"ยังมีเครื่องป้าย {LABEL} อยู่ · ลบให้เสร็จก่อน")
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"{now}\n{text if text.endswith(chr(10)) or not text else text + chr(10)}"


def self_test() -> int:
    raw = {"id": 1, "label": LABEL, "extra_env": [["AI_API_KEY", "x"]], "jupyter_token": "abc", "onstart": "echo",
           "ssh_key": "ssh-ed25519 AAA", "nested": {"ssh_key_extra": "y", "ok": 1},
           "note": "-----BEGIN OPENSSH " + "PRIVATE KEY----- xx", "dph_total": 0.39}
    s = json.loads(cmd_strip(json.dumps(raw)))
    assert all(s[k] == REMOVED for k in SECRET_KEYS), s
    assert s["nested"]["ssh_key_extra"] == REMOVED and s["nested"]["ok"] == 1
    assert s["note"] == REMOVED and s["dph_total"] == 0.39 and s["label"] == LABEL
    e = cmd_empty("ID  Machine  Status\n")
    assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\nID", e), e
    try:
        cmd_empty(f"123 {LABEL} running\n")
        raise AssertionError("ต้องปฏิเสธ")
    except SystemExit:
        pass
    print("[self-test] vast_json ผ่าน")
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--self-test"]:
        return self_test()
    if len(argv) != 2 or argv[0] not in ("strip", "empty"):
        print(__doc__)
        return 2
    text = sys.stdin.read() if argv[1] == "-" else open(argv[1], encoding="utf-8").read()
    sys.stdout.write(cmd_strip(text) if argv[0] == "strip" else cmd_empty(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
