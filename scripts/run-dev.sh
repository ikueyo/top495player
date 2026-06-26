#!/usr/bin/env bash
#
# 本機開發乾跑：在沒有相機 / 沒有 mpv 的電腦上啟動後端，
# 用來測前端 UI 與 API 流程（不會真的發聲，掃描會回 timeout）。
#
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

export KP_DEBUG=1
python -m backend
