# RUNBOOK · วันเช่า GPU ของแทร็ก A (ข้อ 9 BloodCount · ผู้สอบ 56)

ป้ายเครื่อง `hw-56a-3725t0` · SEED `1201939752` · เช่า 2× RTX 3090 ครั้งเดียวต่อเนื่อง · ส่งภายใน **อาทิตย์ 20 ธ.ค. 2026 18:00 น. (เวลากรุงเทพ)**

ใช้คู่กับ README กลาง "ระบบหลักฐาน" ขั้นที่ 1–7 · ทุกคำสั่งซ้อมกับ mock และ container Linux มาแล้ว (ดูท้ายไฟล์)
`[เรา]` = เครื่องเรา (macOS · repo นี้) · `[เช่า]` = เครื่องที่เช่า (root) · ค่าในวงเล็บมุม `<...>` แทนด้วยค่าจริง

**ห้าม**: ใส่ key/token/storage state/.env ลง git · แก้ `recorder.py` · push `evidence-live` จากเครื่องเราระหว่างเช่า · แก้ไฟล์ใน `results/` หลังลบเครื่อง

## 0. ก่อนเช่า `[เรา]`

```bash
cd ~/Documents/CWN-muti/Home-workMiki/cwn-id56-track-a
# 0.1 ของที่ต้องมี (นอก repo · input ของชุดวัดผลลับห้าม commit)
export T0KIT=~/hw56a_t0                                  # โฟลเดอร์ที่เก็บของจาก t0_kit
mkdir -p $T0KIT && cd $T0KIT && unzip -o <path>/hidden_eval_p09_bloodcount.zip && cd -   # → $T0KIT/hidden_eval/
cp <path>/recorder.py $T0KIT/ && shasum -a 256 $T0KIT/recorder.py   # ต้องตรง recorder.py.sha256 ที่ผู้สอนประกาศ
diff <(cut -d, -f1 $T0KIT/hidden_eval/manifest.csv) <(cut -d, -f1 hw/results/quality/manifest.csv) && echo "manifest ตรง"
export HW_NONCE=<nonce 12 ตัวจาก Google Sheet>        # ไม่เขียนลงไฟล์ใน repo
python3 -c "import sys;sys.path.insert(0,'hw/app/ai/loadgen');import loadgen as l;print(l.check_nonce('$HW_NONCE'))"
# 0.2 branch evidence-live มีแล้ว (remotes/origin/evidence-live) · token fine-grained hw-evidence-56a (Contents RW เฉพาะ repo นี้ · 7 วัน)
# 0.3 Playwright ของเครื่องเรา + storage state ของ Vast.ai (นอก repo)
python3 -m pip install playwright && python3 -m playwright install chromium
python3 hw/app/dashboard/capture.py --login             # → ~/.config/hw56a/vast_state.json (chmod 600)
# 0.4 key ของ NGINX (ใช้ทั้ง 2 เครื่อง · เก็บใน password manager · ห้าม commit)
openssl rand -hex 24
# 0.5 ซ้อมรอบสุดท้ายบนเครื่องเรา (ไม่ต้องเช่า)
python3 hw/app/ai/eval/eval_hidden.py --dry-run
python3 hw/app/ai/loadgen/failover.py --self-test
python3 hw/app/tools/check_results.py --self-test
python3 hw/app/tools/vast_json.py --self-test
```

เตรียมโฟลเดอร์นอก repo สำหรับของที่ไม่ commit: `mkdir -p ~/hw56a_out` (สำเนา results · vast_*.json · mp4)

## 1. ช่วง `setup` (เป้าหมาย ≤ 15 นาที)

**1.1 `[เรา]` เช่าเครื่อง** ด้วยสกิล `vastai` · image `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime` (ตระกูล `pytorch/pytorch:*cuda12*` · ห้าม `vastai/pytorch`) · 2× RTX 3090 · disk ≥ 40 GB · **label = `hw-56a-3725t0`**

```bash
vastai show instance <id> --raw | python3 hw/app/tools/vast_json.py strip - > ~/hw56a_out/vast_instance_start.json
export INST=<id> RHOST=<ssh host> RPORT=<ssh port>
```

**1.2 `[เรา]` ส่งโค้ด + recorder + ชุดวัดผลลับขึ้นเครื่อง** (โค้ดไปที่ `~/repo` นอก `~/hw/results`)

```bash
rsync -az -e "ssh -p $RPORT" --exclude web --exclude node_modules --exclude logs --exclude '__pycache__' \
  --exclude dashboard/frames --exclude dashboard/static --exclude dashboard/out --exclude .env \
  hw/app/ root@$RHOST:~/repo/hw/app/
scp -P $RPORT $T0KIT/recorder.py root@$RHOST:~/recorder.py
scp -P $RPORT -r $T0KIT/hidden_eval root@$RHOST:~/hidden_eval
scp -P $RPORT ~/hw56a_out/vast_instance_start.json root@$RHOST:~/
ssh -p $RPORT root@$RHOST
```

**1.3 `[เช่า]` recorder เป็นงานแรก**

```bash
export GH_EVIDENCE_TOKEN=github_pat_...      # พิมพ์ใน shell เท่านั้น
export HW_NONCE=<nonce>  NONCE=$HW_NONCE
git clone --branch evidence-live --single-branch \
  https://x-access-token:${GH_EVIDENCE_TOKEN}@github.com/mikiacwn/cwn-id56-track-a.git ~/evidence
mkdir -p ~/hw/results ~/hw/logs && echo setup > ~/hw/PHASE
nohup python3 ~/recorder.py --nonce "$HW_NONCE" --examinee 56a --instance-id <id> \
  --repo ~/evidence --watch ~/hw/results --phase-file ~/hw/PHASE > ~/recorder.log 2>&1 &
echo $! > ~/recorder.pid
mv ~/vast_instance_start.json ~/evidence/evidence/live/
tail -3 ~/recorder.log
```

**1.4 `[เช่า]` ติดตั้ง + ข้อมูล** (ทุกคำสั่งหลังจากนี้ใช้ env ชุดนี้ · ใส่ใน `~/hw.env` แล้ว `source` ทุก shell ใหม่ · ไฟล์นี้ไม่อยู่ใน repo)

```bash
cat > ~/hw.env <<'EOF'
export RESULTS_DIR=/root/hw/results HW_RESULTS=/root/hw/results HIDDEN_DIR=/root/hidden_eval
export BCCD_ROOT=/root/repo/hw/app/data/bccd STUDENT_TAG=hw-56a-3725t0 HALF=1
export PATH=$PATH:/root/repo/hw/app/ai/serve
cd /root/repo/hw/app
EOF
read -rs AI_API_KEY && echo "export AI_API_KEY=$AI_API_KEY" >> ~/hw.env && chmod 600 ~/hw.env   # วาง key ของข้อ 0.4
source ~/hw.env
apt-get update -qq && apt-get install -y -qq libgl1 libglib2.0-0 nginx ffmpeg curl rsync git >/dev/null
pip install -q ultralytics fastapi uvicorn python-multipart pyyaml
python3 -c "import torch;print(torch.cuda.is_available(), torch.cuda.device_count())"      # ต้อง True 2
python3 -c "from ultralytics import YOLO;YOLO('yolo11s.pt');YOLO('yolo11n.pt')
from ultralytics.utils.checks import check_font;check_font('Arial.ttf')"                   # โหลดก่อนช่วง train
ROBOFLOW_API_KEY=<key ของ Roboflow · พิมพ์ใน shell> python3 ai/train/prepare_data.py      # → train/split.json · 255/73
python3 ai/train/train.py --dry-run
```

## 2. ช่วง `train` (≤ 60 นาที · ตั้งงบ 45 นาที)

**2.1 `[เช่า]` dashboard agent** (ก่อนเปลี่ยน phase)

```bash
source ~/hw.env
nohup python3 dashboard/remote_agent.py > ~/dash_agent.log 2>&1 &
```

**2.2 `[เรา]` tunnel + dashboard + timelapse** (3 หน้าต่าง)

```bash
ssh -N -L 18080:127.0.0.1:8080 -L 8090:127.0.0.1:8090 -p $RPORT root@$RHOST     # หน้าต่าง 1 (ใช้ถึงช่วง failover)
python3 hw/app/dashboard/server.py                                                # หน้าต่าง 2 · http://127.0.0.1:8095/
python3 hw/app/dashboard/capture.py --ssh root@$RHOST --ssh-port $RPORT          # หน้าต่าง 3 · ทุก 20 s · scp ทันที
```

**2.3 `[เช่า]` เทรน** (ค่าเริ่ม: 300 epoch เป็นเพดาน · batch 32 · cache RAM · ลด epoch เองให้จบใน 45 นาที · baseline.pt = จบ epoch 3)

```bash
echo train > ~/hw/PHASE
source ~/hw.env && python3 ai/train/train.py 2>&1 | tee ~/train.log
```

ระหว่างเทรนดู `nvidia-smi` ใน dashboard: util GPU0 ควร ≥ 30% (K4) · ถ้าต่ำมากให้หยุดแล้วเพิ่ม `--batch 48` (ยังอยู่ในช่วง train ได้ถ้าเวลาพอ)

## 3. ช่วง `eval` (≤ 60 นาที)

```bash
echo eval > ~/hw/PHASE
source ~/hw.env
python3 ai/train/select_checkpoint.py           # เลือก best/last + conf_threshold จาก val (HALF=1) → train-config.json · model-card.json
cat $RESULTS_DIR/train/train-config.json | grep -E '"conf_threshold"|"selected_from"'
# Baseline ผ่าน NGINX (c3 · 8 upstream)
MODEL_PATH=$RESULTS_DIR/train/weights/baseline.pt start_c3.sh
python3 ai/eval/eval_val.py --models baseline
python3 ai/eval/eval_hidden.py --model baseline
# โมเดลที่เทรน (threshold และ imgsz เดียวกัน · อ่านจาก train-config.json)
MODEL_PATH=$RESULTS_DIR/train/weights/best.pt start_c3.sh
python3 ai/eval/eval_val.py --models trained
python3 ai/eval/eval_hidden.py --model trained
python3 ai/eval/eval_hidden.py --check-only     # 36 บรรทัด/ไฟล์ · schema · answer=raw · K7 กับ nginx_access.log
```

`eval_hidden.py` ไม่ส่งซ้ำ: error ถูกบันทึกเป็น `answer=null` · ถ้า preflight ล้ม (model/conf/imgsz ไม่ตรง หรือเห็นกลุ่ม GPU เดียว) จะไม่ส่งภาพลับเลย → แก้แล้วรันใหม่ได้
**`[เรา]`** หยุด `capture.py` (Ctrl-C) หลังจบช่วงนี้ · timelapse ช่วง eval ใช้ prefix `eval_`

## 4. ช่วง `serve` (ขั้น C1 · E2E)

**4.1 `[เรา]` เว็บโหมด GPU** · แก้ `hw/app/.env` (ไฟล์ไม่ถูก commit) เปิด 5 บรรทัด:

```
AI_MODE=gpu
AI_BASE_URL=http://host.docker.internal:18080
AI_API_KEY=<key เดียวกับ NGINX>
VAST_INSTANCE_ID=<id>
DISPATCHER_WORKERS=16
```

```bash
# [เช่า] echo serve > ~/hw/PHASE   (NGINX + c3 ของ best.pt ยังเปิดอยู่จากช่วง eval)
cd hw/app && docker compose -p hw56a up -d web && cd ../..
curl -s -X POST -H 'X-Test-Key: hw-test-key' http://127.0.0.1:3430/api/test/reset; echo   # ล้างงานเก่า
cd hw/test/e2e && node scripts/gpu-scene.mjs --scene e2e --hidden-dir $T0KIT/hidden_eval --nonce $HW_NONCE --instance-id $INST && cd ../../..
scp -P $RPORT root@$RHOST:~/hw/results/serving/nginx_access.log /tmp/nginx_access.log
python3 hw/app/tools/make_e2e.py --hidden-dir $T0KIT/hidden_eval --instance-id $INST \
  --access-log /tmp/nginx_access.log --out ~/hw56a_out/E2E.md --scp root@$RHOST --ssh-port $RPORT
```

`make_e2e.py` ส่ง E2E.md ขึ้น `~/hw/results/deploy/E2E.md` ระหว่างช่วง `serve` เพื่อให้ sha256 อยู่ใน heartbeat (ห้ามสร้างทีหลัง) · ต้องขึ้น "ผ่านทุกบรรทัด" และมีทั้ง GPU0/GPU1

## 5. ช่วง `load` (ความจุ 3 แบบ · ~30–40 นาที)

```bash
echo load > ~/hw/PHASE
source ~/hw.env && export MODEL_PATH=$RESULTS_DIR/train/weights/best.pt
start_c1.sh && python3 ai/loadgen/loadgen.py --config c1
start_c2.sh && python3 ai/loadgen/loadgen.py --config c2
start_c3.sh && python3 ai/loadgen/loadgen.py --config c3
```

ระหว่าง c3 **`[เรา]`** อัด gpu-load.gif (ฉาก 20 วินาที · ต้องมีงานผ่านเว็บ):

```bash
python3 hw/app/tools/web_feeder.py --duration 60 &
cd hw/test/e2e && node scripts/gpu-scene.mjs --scene load --seconds 20 --instance-id $INST && cd ../../..
```

## 6. ช่วง `failover` (90 วินาที · หยุด GPU1 ที่วินาที 30)

ตั้งเวลา t0 ร่วมกัน ~2 นาทีข้างหน้า (UTC) แล้วเริ่ม 3 อย่างพร้อมกัน:

```bash
T0=$(python3 -c "import datetime as d;print((d.datetime.now(d.timezone.utc)+d.timedelta(seconds=120)).strftime('%Y-%m-%dT%H:%M:%SZ'))"); echo $T0
# [เช่า]
echo failover > ~/hw/PHASE
source ~/hw.env && MODEL_PATH=$RESULTS_DIR/train/weights/best.pt python3 ai/loadgen/failover.py --start-at <T0>
# [เรา] หน้าต่าง A: งานผ่านเว็บค้างบน GPU1 ตอน kill → telemetry เปลี่ยนเป็น down
python3 hw/app/tools/web_feeder.py --duration 150 --target 64 &
# [เรา] หน้าต่าง B: อัด /telemetry วินาทีที่ 25–45
cd hw/test/e2e && node scripts/gpu-scene.mjs --scene failover --start-at <T0> --instance-id $INST && cd ../../..
```

`failover.py` คำนวณ N_f = max(1, ⌊ความจุ c3 × 0.5⌋) จาก summary.json · `kill -9` ทุก pid ของ 8201–8204 พร้อมกันที่วินาที 30 · เปิดกลับหลังวินาที 90 · เขียน `failover_timeline.json` + `summary.failover`
จบแล้ว **`[เช่า]`** ตรวจทั้งหมด:

```bash
python3 tools/check_results.py --results $RESULTS_DIR --rejected-log /root/hw/logs/nginx_rejected.log
```

## 7. ก่อน `teardown` `[เช่า]`

```bash
stop.sh                                         # หยุด upstream + NGINX (ล็อกไม่ถูกหมุน)
cd ~/evidence/evidence/live/timelapse
ffmpeg -framerate 1 -i frames/train_%04d.jpg -vf scale=1280:-2 -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p train.mp4
ffmpeg -framerate 1 -i frames/eval_%04d.jpg  -vf scale=1280:-2 -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p eval.mp4
ls -la *.mp4                                    # ≤ 10 MB ต่อไฟล์ (เกิน → -crf 32)
ls -la ~/hw/results/train/weights/              # best.pt + baseline.pt ต้องอยู่ก่อน teardown (K5)
```

## 8. ช่วง `teardown`

```bash
# [เช่า]
echo teardown > ~/hw/PHASE
# [เรา]
vastai show instance $INST --raw | python3 hw/app/tools/vast_json.py strip - > ~/hw56a_out/vast_instance_end.json
scp -P $RPORT ~/hw56a_out/vast_instance_end.json root@$RHOST:~/evidence/evidence/live/
rsync -az -e "ssh -p $RPORT" root@$RHOST:~/hw/results/ ~/hw56a_out/results/     # สำเนาเดียวที่ห้ามแก้
# [เช่า] รอ recorder push รอบที่มี heartbeat ช่วง teardown แล้วปิดแบบ SIGTERM
sleep 70; kill $(cat ~/recorder.pid); tail -f ~/recorder.log    # รอ "exit on signal ... final_push=ok"
```

ตรวจบน GitHub ว่า commit ล่าสุดของ `evidence-live` มี heartbeat `teardown` แล้วค่อยลบเครื่อง:

```bash
# [เรา]
vastai destroy instance $INST
vastai show instances | python3 hw/app/tools/vast_json.py empty - > ~/hw56a_out/instances_empty.txt
# ภายใน 60 นาทีหลังลบ
python3 hw/app/dashboard/vast_backcheck.py --nonce $HW_NONCE --out ~/hw56a_out/vast_backcheck.mp4
```

## 9. หลังลบเครื่อง `[เรา]`

```bash
# 9.1 คัดลอกผลเข้า repo (ไม่แก้ไฟล์ · weights ไม่ commit)
rsync -a --exclude weights ~/hw56a_out/results/ hw/results/
python3 hw/app/tools/check_results.py --results hw/results
# 9.2 รายงานจากแม่แบบ (hw/templates · ไม่อยู่ใน results/) แล้วเขียนส่วน <!-- เขียนเอง --> เอง
python3 hw/app/tools/fill_reports.py compare     # → hw/results/train/COMPARE.md (เปิดภาพผู้สมัคร M4b ดูเองก่อน)
python3 hw/app/tools/fill_reports.py serving     # → hw/results/serving/SERVING.md
# 9.3 1–24 ชั่วโมงหลังลบ: export Billing CSV → ~/hw56a_out/vast_billing.csv
python3 hw/app/tools/fill_reports.py cost --billing ~/hw56a_out/vast_billing.csv --instance-id $INST
python3 hw/app/tools/fill_reports.py delivery    # → hw/DELIVERY.md
# 9.4 commit ปิดงานของ evidence-live (ไฟล์ของขั้นที่ 7 ลำดับ 3–5 เท่านั้น)
git fetch origin evidence-live && git worktree add ~/hw56a_evidence origin/evidence-live -b evidence-close
cp ~/hw56a_out/{instances_empty.txt,vast_backcheck.mp4,vast_billing.csv} ~/hw56a_evidence/evidence/live/
git -C ~/hw56a_evidence add evidence/live && git -C ~/hw56a_evidence commit -m "evidence-live: ปิดงาน"
git -C ~/hw56a_evidence push origin evidence-close:evidence-live      # fast-forward เท่านั้น ห้าม force
# 9.5 ลบ token hw-evidence-56a บน GitHub · ส่ง GIF 3 ไฟล์ (hw/evidence/gif/) · tag + Release
git tag hw-final && git push origin main hw-final
gh release create hw-final ~/hw56a_out/results/train/weights/best.pt ~/hw56a_out/results/train/weights/baseline.pt --title hw-final --notes "weights"
```

ไฟล์ล็อกดิบใน `results/serving/` ที่เกิน 50 MB ให้ `gzip -k` ก่อน commit (sha256 ใน heartbeat เป็นของไฟล์ก่อนบีบอัด)

## สิ่งที่ซ้อมแล้ว (19 ธ.ค. 2026)

| ส่วน | ซ้อมอย่างไร |
|---|---|
| train.py · select_checkpoint.py · server.py (โมเดลจริง) | CPU · ข้อมูลสังเคราะห์ 8/6 ภาพ · ทดสอบการลด epoch ตามงบเวลา (40 → 19) และ baseline epoch 3 |
| start_c1/2/3.sh · NGINX conf จริง · eval_hidden · eval_val · loadgen · failover (kill -9 จริง) · check_results | container `python:3.12-slim` + nginx 1.26 · `HW_FAKE_MODEL=1` · nonce ทดสอบ |
| make_e2e · web_feeder · gpu-scene (3 ฉาก) | stack mock `hw56a` (:3430 · :8080) |
| dashboard · capture · vast_backcheck | `--demo` · `--once --no-upload --no-vast` · `--self-test` |
| ยังไม่ได้ซ้อม | GPU จริง (HALF · util) · Roboflow download · recorder.py ทั้งวงจร · หน้า Vast.ai จริง |

## สิ่งที่ต่างจากแผนในวันจริง (20 ธ.ค. 2026 · instance 66892951)

| เรื่อง | ที่เกิด | แก้/ทำอย่างไร |
|---|---|---|
| token `hw-evidence-56a` | push แรกของ recorder ได้ 403 (Contents เป็น read-only) | แก้สิทธิ์ token เป็น Read and write บน GitHub · push แรกสำเร็จ 04:54:43 UTC (5 นาทีหลัง heartbeat แรก) |
| NGINX 1.18 ของ Ubuntu 22.04 | `nginx -t` ล้ม: `could not build map_hash` (key 48 ตัว + "Bearer ") | เพิ่ม `map_hash_bucket_size 128;` ใน `nginx/gpu/*.conf` ทั้ง 3 ไฟล์ (ซ้อมด้วย nginx 1.26 จึงไม่เจอ) |
| `curves.png` | Ultralytics 8.4 ไม่พา matplotlib มาด้วย → `plot_curves()` ข้าม | สร้างใหม่หลังลบเครื่องที่ `hw/evidence/train/curves.png` · ครั้งหน้าเพิ่ม `matplotlib` ใน `pip install` ข้อ 1.4 |
| `vastai` CLI | ไม่มีบนเครื่องเรา | ใช้ REST API: `GET/DELETE https://console.vast.ai/api/v0/instances/<id>/` · รายการเครื่อง `GET /api/v1/instances/` (instances_empty.txt สร้างเป็นตารางย่อ ไม่มีค่าลับ) |
| พอร์ตบนเครื่องเรา (รัน 2 แทร็กพร้อมกัน) | — | tunnel 18080 → 8080 · 18090 → 8090 · dashboard `server.py --port 8096` + `REMOTE_STATE_URL=http://127.0.0.1:18090/state` · เว็บเปิดทีละแทร็กด้วยล็อก `_private/web.lock` · `docker compose up -d --no-deps web` (ไม่เปิด nginx จำลองที่ชน 8080) |
| storage state ของ Vast.ai มาหลังเริ่มเทรน | — | `capture.py --wait-vast` (เพิ่มใหม่) เริ่มจับภาพก่อนแล้วต่อหน้า Vast.ai เองเมื่อไฟล์มา · ภาพ train_0022 → 0023 ห่าง 29 วินาทีตอนต่อ |
| K4 ช่วง `load` | c1/c2 ใช้ GPU0 ใบเดียว · GPU1 ว่าง (1 MiB) 05:06:39–05:15:19 | เปิด replica สำรองนอก NGINX (:8199 GPU0 · :8298 · :8299 GPU1) 05:15:19–05:29:37 · ครั้งหน้าเปิดก่อน `echo load` |
| make_e2e.py `--scp` | ไม่มีตัวเลือก key ssh | scp E2E.md ขึ้นเองด้วย `-i` ระหว่างช่วง `serve` (sha256 ตรงกับไฟล์ใน heartbeat) |
| ล็อกดิบ > 50 MB | `loadgen_raw.jsonl` 244 MB · `nginx_access.log` 73 MB | commit เฉพาะ `.gz` (`gzip -9 -k -n`) · ไฟล์ต้นฉบับอยู่ใน `~/hw56a_out/results/` และอยู่ใน `.gitignore` |
| `vast_backcheck.py` | หน้า Billing ของบัญชีจริงมีแถว Invoices ที่แสดงเลขท้ายบัตร (`MASTERCARD ...1234`) ซึ่งกติกาเบลอเดิมไม่ครอบ | เพิ่มกติกาเบลอเลขท้ายบัตร · หน้า Billing ไม่แสดงป้ายเครื่อง จึงใช้ `--find 66892951` (instance id) · อัด 06:14:48–06:15:40 UTC (23 นาทีหลังลบเครื่อง) หลังเครื่องของแทร็ก B ถูกลบแล้ว หน้า Instances จึงว่าง |
