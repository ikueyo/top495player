#!/usr/bin/env bash
#
# 從本機（Windows Git Bash / macOS / Linux）把專案送到 Raspberry Pi。
#
# 用法：
#   PI_HOST=pi5.local PI_USER=joe bash scripts/deploy.sh
#   （或先 export 這兩個變數）
#
# 預設用 rsync（快、只傳差異）；若本機沒有 rsync 則退回 scp。
#
set -euo pipefail

PI_USER="${PI_USER:-ikueyo}"
PI_HOST="${PI_HOST:-10.133.1.53}"
PI_DIR="${PI_DIR:-/home/${PI_USER}/kid_player}"

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${PI_USER}@${PI_HOST}:${PI_DIR}"

echo "==> 來源：$PROJECT_DIR"
echo "==> 目標：$TARGET"

# 不傳這些：本機快取、日誌、虛擬環境、git
EXCLUDES=(
  "--exclude=__pycache__"
  "--exclude=*.pyc"
  "--exclude=logs"
  "--exclude=.venv"
  "--exclude=.git"
)

if command -v rsync >/dev/null 2>&1; then
  echo "==> 使用 rsync 傳輸"
  ssh "${PI_USER}@${PI_HOST}" "mkdir -p '${PI_DIR}'"
  rsync -avz --delete "${EXCLUDES[@]}" "$PROJECT_DIR/" "$TARGET/"
else
  echo "==> 找不到 rsync，改用 scp（整包覆蓋）"
  ssh "${PI_USER}@${PI_HOST}" "mkdir -p '${PI_DIR}'"
  scp -r "$PROJECT_DIR/backend" "$PROJECT_DIR/frontend" \
        "$PROJECT_DIR/scripts" "$PROJECT_DIR/systemd" \
        "$PROJECT_DIR/config" "$PROJECT_DIR/README.md" "$TARGET/"
fi

echo
echo "✅ 傳輸完成。接著到 Pi 上："
echo "   ssh ${PI_USER}@${PI_HOST}"
echo "   cd ${PI_DIR} && bash scripts/install.sh   # 首次安裝"
echo "   # 之後只要改程式，重新 deploy 後重啟服務即可："
echo "   systemctl --user restart kid-player.service"
