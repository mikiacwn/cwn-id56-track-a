#!/usr/bin/env bash
# แบบที่ 1 (c1) · 1 process บน GPU 0 พอร์ต 8101 · MAX_BATCH=1 (ทีละรูป) · NGINX nginx_c1.conf
# ใช้: AI_API_KEY=... MODEL_PATH=/root/hw/runs/best.pt ai/serve/start_c1.sh
source "$(dirname "$0")/common.sh"
require_env
stop_all_upstreams
start_upstream 8101 1 0
wait_healthy 8101
nginx_apply nginx_c1.conf
log "c1 พร้อม · http://127.0.0.1:8080/v1/count → 127.0.0.1:8101 (MAX_BATCH=1)"
