#!/usr/bin/env bash
# หยุด upstream ทั้ง 8 พอร์ต · ใส่ --nginx เพื่อหยุด NGINX ด้วย (ปกติปล่อยไว้ให้ log ต่อเนื่องไฟล์เดียว)
# หยุดเฉพาะพอร์ต (ทดสอบ Failover): ai/serve/stop.sh 8201 8202 8203 8204
source "$(dirname "$0")/common.sh"
mkdir -p "$SERVE_RUN_DIR"
ports=(); with_nginx=0
for a in "$@"; do
  case "$a" in --nginx) with_nginx=1 ;; *) ports+=("$a") ;; esac
done
if (( ${#ports[@]} )); then for p in "${ports[@]}"; do stop_port "$p"; done; else stop_all_upstreams; fi
(( with_nginx )) && nginx_stop
log "หยุดแล้ว"
