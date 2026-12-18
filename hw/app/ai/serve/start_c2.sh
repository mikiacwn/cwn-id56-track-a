#!/usr/bin/env bash
# แบบที่ 2 (c2) · 1 process บน GPU 0 พอร์ต 8101 · Micro-batching MAX_BATCH=32 รอ 5 ms · NGINX nginx_c2.conf
# ใช้: AI_API_KEY=... MODEL_PATH=... [C2_MAX_BATCH=32] [BATCH_WAIT_MS=5] ai/serve/start_c2.sh
source "$(dirname "$0")/common.sh"
require_env
stop_all_upstreams
start_upstream 8101 "${C2_MAX_BATCH:-32}" "${BATCH_WAIT_MS:-5}"
wait_healthy 8101
nginx_apply nginx_c2.conf
log "c2 พร้อม · http://127.0.0.1:8080/v1/count → 127.0.0.1:8101 (MAX_BATCH=${C2_MAX_BATCH:-32} · ${BATCH_WAIT_MS:-5} ms)"
