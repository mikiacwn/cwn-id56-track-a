#!/usr/bin/env bash
# แบบที่ 3 (c3) · ระบบจริง/Failover · 4 process ต่อ GPU
#   GPU 0: 8101 8102 8103 8104 (CUDA_VISIBLE_DEVICES=0) · GPU 1: 8201 8202 8203 8204 (CUDA_VISIBLE_DEVICES=1)
#   MAX_BATCH=32 รอ 5 ms · NGINX nginx.conf (least_conn · max_fails=1 fail_timeout=10s)
# ใช้: AI_API_KEY=... MODEL_PATH=... [C3_MAX_BATCH=32] [BATCH_WAIT_MS=5] ai/serve/start_c3.sh
source "$(dirname "$0")/common.sh"
require_env
stop_all_upstreams
PORTS=(8101 8102 8103 8104 8201 8202 8203 8204)
for p in "${PORTS[@]}"; do
  start_upstream "$p" "${C3_MAX_BATCH:-32}" "${BATCH_WAIT_MS:-5}"
done
wait_healthy "${PORTS[@]}"
nginx_apply nginx.conf
log "c3 พร้อม · http://127.0.0.1:8080/v1/count → 8 upstream (GPU0 8101-8104 · GPU1 8201-8204)"
