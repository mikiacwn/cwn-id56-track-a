#!/usr/bin/env bash
# BloodCount · ฟังก์ชันร่วมของ start_c1.sh / start_c2.sh / start_c3.sh / stop.sh (DESIGN.md §5.4–5.5)
# ใช้ด้วย: source "$(dirname "$0")/common.sh"
#
# ตัวแปรที่ต้องมี:  AI_API_KEY  MODEL_PATH (baseline.pt หรือ best.pt ที่เทรน)
# ตัวแปรเลือกได้:  PYTHON (python3) · CONF_THRESHOLD · IMGSZ · BATCH_WAIT_MS (5) · HALF
#                  HW_RESULTS (/root/hw/results) · SERVE_RUN_DIR (/root/hw/run/serve)
#                  NGINX_BIN (nginx) · NGINX_ETC (/etc/nginx) · HEALTH_TIMEOUT (240 วินาที)
set -euo pipefail

SERVE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "$SERVE_DIR/../.." && pwd)"
NGINX_GPU_DIR="$APP_DIR/nginx/gpu"
PYTHON="${PYTHON:-python3}"
HW_RESULTS="${HW_RESULTS:-/root/hw/results}"
SERVE_RUN_DIR="${SERVE_RUN_DIR:-/root/hw/run/serve}"
NGINX_BIN="${NGINX_BIN:-nginx}"
NGINX_ETC="${NGINX_ETC:-/etc/nginx}"
NGINX_PID="/run/nginx-hw.pid"          # ตรงกับ pid ใน nginx/gpu/*.conf
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-240}"
ALL_PORTS=(8101 8102 8103 8104 8201 8202 8203 8204)

log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

require_env() {
  [[ -n "${AI_API_KEY:-}" ]] || die "ต้องตั้ง AI_API_KEY"
  [[ -n "${MODEL_PATH:-}" ]] || die "ต้องตั้ง MODEL_PATH (ไฟล์ .pt)"
  [[ -f "$MODEL_PATH" ]] || die "ไม่พบ MODEL_PATH=$MODEL_PATH"
  MODEL_PATH="$(cd "$(dirname "$MODEL_PATH")" && pwd)/$(basename "$MODEL_PATH")"
  export AI_API_KEY MODEL_PATH
  mkdir -p "$SERVE_RUN_DIR" "$HW_RESULTS/serving"
}

# พอร์ต 81xx → GPU 0 · 82xx → GPU 1
gpu_of_port() { if (( $1 >= 8200 )); then echo 1; else echo 0; fi; }

port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

stop_port() {
  local port="$1" pidf="$SERVE_RUN_DIR/$1.pid" pid
  if [[ -f "$pidf" ]]; then
    pid="$(cat "$pidf")"
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 1 50); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
      kill -9 "$pid" 2>/dev/null || true
      log "หยุด upstream :$port (pid $pid)"
    fi
    rm -f "$pidf"
  fi
}

stop_all_upstreams() { local p; for p in "${ALL_PORTS[@]}"; do stop_port "$p"; done; }

# start_upstream <port> <max_batch> [wait_ms]
start_upstream() {
  local port="$1" max_batch="$2" wait_ms="${3:-${BATCH_WAIT_MS:-5}}" gpu
  gpu="$(gpu_of_port "$port")"
  stop_port "$port"
  port_busy "$port" && die "พอร์ต $port ถูกใช้อยู่โดย process อื่น"
  CUDA_VISIBLE_DEVICES="$gpu" GPU_INDEX="$gpu" PORT="$port" HOST=127.0.0.1 \
  MAX_BATCH="$max_batch" BATCH_WAIT_MS="$wait_ms" \
    nohup "$PYTHON" "$SERVE_DIR/server.py" --host 127.0.0.1 --port "$port" \
    >>"$SERVE_RUN_DIR/$port.log" 2>&1 &
  echo $! >"$SERVE_RUN_DIR/$port.pid"
  log "เปิด upstream :$port · CUDA_VISIBLE_DEVICES=$gpu · MAX_BATCH=$max_batch · BATCH_WAIT_MS=$wait_ms · pid $! · log $SERVE_RUN_DIR/$port.log"
}

# wait_healthy <port>... · รอจน GET /health = 200 (โหลดโมเดลและ warm-up เสร็จ)
wait_healthy() {
  local port deadline=$(( $(date +%s) + HEALTH_TIMEOUT ))
  for port in "$@"; do
    until curl -fsS -m 3 -H "Authorization: Bearer $AI_API_KEY" "http://127.0.0.1:$port/health" >/dev/null 2>&1; do
      local pid; pid="$(cat "$SERVE_RUN_DIR/$port.pid" 2>/dev/null || true)"
      if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then
        tail -n 30 "$SERVE_RUN_DIR/$port.log" >&2 || true
        die "upstream :$port ตายระหว่างเปิด"
      fi
      (( $(date +%s) < deadline )) || die "upstream :$port ไม่พร้อมภายใน ${HEALTH_TIMEOUT}s"
      sleep 1
    done
    log "upstream :$port พร้อม"
  done
}

# nginx_apply <nginx_c1.conf|nginx_c2.conf|nginx.conf>
# เขียน api_key.map จาก AI_API_KEY (ไม่ commit) · symlink hw-active.conf · reload (ไม่ตัดไฟล์ log เดิม)
nginx_apply() {
  local conf="$NGINX_GPU_DIR/$1" active="$NGINX_ETC/hw-active.conf"
  [[ -f "$conf" ]] || die "ไม่พบ $conf"
  command -v "$NGINX_BIN" >/dev/null || die "ไม่พบคำสั่ง nginx"
  mkdir -p "$NGINX_ETC" "$HW_RESULTS/serving"
  ( umask 077; printf '"Bearer %s" 1;\n' "$AI_API_KEY" >"$NGINX_ETC/api_key.map" )
  ln -sfn "$conf" "$active"
  "$NGINX_BIN" -t -q -c "$active" || die "nginx -t ไม่ผ่านสำหรับ $1"
  if [[ -f "$NGINX_PID" ]] && kill -0 "$(cat "$NGINX_PID")" 2>/dev/null; then
    "$NGINX_BIN" -c "$active" -s reload
    log "nginx reload → $1"
  else
    "$NGINX_BIN" -c "$active"
    log "nginx start → $1"
  fi
  for _ in $(seq 1 20); do
    curl -fsS -m 2 http://127.0.0.1:8080/lb/health >/dev/null 2>&1 && { log "NGINX :8080 พร้อม ($1)"; return 0; }
    sleep 0.5
  done
  die "NGINX :8080 ไม่ตอบ /lb/health"
}

nginx_stop() {
  if [[ -f "$NGINX_PID" ]] && kill -0 "$(cat "$NGINX_PID")" 2>/dev/null; then
    "$NGINX_BIN" -c "$NGINX_ETC/hw-active.conf" -s quit && log "nginx quit"
  fi
}
