#!/usr/bin/env bash
#
# 在 Raspberry Pi 5（Debian 13 trixie / Wayland labwc）上一鍵安裝 KidPlayer：
# 系統套件、Python 依賴、OwnTone 播放引擎、所有系統/使用者設定、後端服務、開機 kiosk。
#
# 在 Pi 上、於專案根目錄執行：  bash scripts/install.sh
# 裝完請 reboot 一次讓 config.txt / udev / logind 生效。
#
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="$PROJECT_DIR/config"
echo "==> 專案目錄：$PROJECT_DIR"

echo "==> 1/8 安裝系統套件 (apt)"
sudo apt update
sudo apt install -y \
  avahi-daemon \
  libzbar0 \
  python3-pip \
  python3-picamera2 \
  rpicam-apps \
  kanshi \
  iw
# 註：libzbar0 在 64 位元 trixie 會自動換成 libzbar0t64，屬正常。
# 註：picamera2 用 apt（系統內建），不要用 pip。
# 註：不再需要 mpv / pulseaudio-utils —— 播放改用 OwnTone（見下），audio.py 改用 OwnTone API。

echo "==> 2/8 安裝 Python 套件 (pip)"
pip install --break-system-packages -r "$PROJECT_DIR/backend/requirements.txt"

echo "==> 3/8 安裝 OwnTone（AirPlay 2 播放引擎，HomePod 用）"
bash "$PROJECT_DIR/scripts/install-owntone.sh"

echo "==> 4/8 3.5\" ILI9486 SPI 螢幕 overlay（config.txt，冪等）"
BOOTCFG=/boot/firmware/config.txt
if ! grep -q "KidPlayer 3.5" "$BOOTCFG"; then
  sudo cp -n "$BOOTCFG" "$BOOTCFG.bak-kidplayer-$(date +%Y%m%d)" || true
  sudo tee -a "$BOOTCFG" >/dev/null <<'EOF'

# --- KidPlayer 3.5" ILI9486 SPI LCD (DRM/KMS, Wayland-compatible) ---
dtparam=spi=on
dtoverlay=piscreen,drm,speed=16000000
EOF
  echo "    已寫入 SPI LCD overlay（reboot 後生效）"
else
  echo "    SPI LCD overlay 已存在，略過"
fi

echo "==> 5/8 系統設定檔（觸控校正 / 電源鍵 / Wi-Fi 省電）"
sudo cp "$CONFIG_DIR/99-kidplayer-touch.rules" /etc/udev/rules.d/99-kidplayer-touch.rules
sudo udevadm control --reload-rules || true
sudo mkdir -p /etc/systemd/logind.conf.d
sudo cp "$CONFIG_DIR/10-kidplayer-powerkey.conf" /etc/systemd/logind.conf.d/10-kidplayer-powerkey.conf
sudo cp "$CONFIG_DIR/10-wifi-powersave-off.conf" /etc/NetworkManager/conf.d/10-wifi-powersave-off.conf
sudo systemctl reload NetworkManager || true
sudo /usr/sbin/iw dev wlan0 set power_save off || true
# 註：99-...touch.rules 內的校正矩陣是「這片 Lafvin 面板」量出來的；換面板要重量（見 README）。

echo "==> 6/8 使用者設定（kanshi 橫式鎖定 + labwc 開機 kiosk）"
mkdir -p "$HOME/.config/kanshi" "$HOME/.config/labwc"
cp "$CONFIG_DIR/kanshi-config" "$HOME/.config/kanshi/config"
cp "$CONFIG_DIR/labwc-autostart.sh" "$HOME/.config/labwc/autostart"
chmod +x "$HOME/.config/labwc/autostart"

echo "==> 7/8 systemd --user 後端服務（開機自動啟動、崩潰自動重啟）"
mkdir -p "$HOME/.config/systemd/user"
sed "s|__PROJECT_DIR__|$PROJECT_DIR|g" \
  "$PROJECT_DIR/systemd/kid-player.service" \
  > "$HOME/.config/systemd/user/kid-player.service"
systemctl --user daemon-reload
systemctl --user enable kid-player.service
systemctl --user restart kid-player.service

echo "==> 8/8 完成"
echo
echo "✅ 安裝完成。請 reboot 一次讓 config.txt / udev / logind 生效。"
echo "   後端狀態： systemctl --user status kid-player.service"
echo "   健康檢查： curl http://localhost:5000/api/health"
echo "   OwnTone ： curl http://localhost:3689/api/outputs   （應看到 HomePod 是 AirPlay 2）"
