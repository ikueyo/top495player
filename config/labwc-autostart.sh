#!/bin/sh
# === KidPlayer 開機自動 kiosk（labwc / Wayland，Debian 13 trixie）===
#
# 這台 Pi 重灌成 trixie 後桌面是 Wayland（labwc），不是舊版的 X11/LXDE，
# 所以 kiosk 用「labwc autostart」啟動，不能用 xset/unclutter（那是 X11 工具）。
#
# 安裝方式（install.sh 會自動做，或手動）：
#   cp config/labwc-autostart.sh ~/.config/labwc/autostart
#   chmod +x ~/.config/labwc/autostart
# 注意：~/.config/labwc/autostart 會「取代」系統預設 /etc/xdg/labwc/autostart，
#       所以這裡刻意不起 wf-panel / pcmanfm（kiosk 要乾淨全螢幕，無工具列）。
#
# 後端由 systemd --user 服務 kid-player.service 管理，這裡只負責開瀏覽器。
#
# 重要 flag 說明：
#   --ozone-platform=wayland  在這台 trixie/labwc 上必須明確指定（--ozone-platform-hint=auto
#                             會錯選 X11 然後失敗 "Missing X server"）。
#   --password-store=basic    不用 gnome-keyring，避免開機跳出「choose password for new
#                             keyring」對話框蓋住 kiosk（自動登入沒有鑰匙圈密碼）。

# 3.5" SPI 螢幕：piscreen,drm 原生就是 480x320 橫式，**不需要任何旋轉**。
# 不要在這裡用 wlr-randr 轉，也別在 overlay 加 rotate（會把橫式轉成直式）。
# 方向若顛倒/直立，改 ~/.config/kanshi/config 的 SPI-1 transform（normal/90/180/270）。

# 等後端開始服務（最多 30 秒），健康後再開瀏覽器；瀏覽器若退出則自動重開。
(
  while true; do
    i=0
    while [ "$i" -lt 30 ]; do
      if curl -sf http://localhost:5000/api/health >/dev/null 2>&1; then
        break
      fi
      i=$((i + 1))
      sleep 1
    done

    chromium \
      --kiosk \
      --ozone-platform=wayland \
      --password-store=basic \
      --noerrdialogs \
      --disable-infobars \
      --no-first-run \
      --disable-translate \
      --disable-session-crashed-bubble \
      --disable-features=Translate \
      --check-for-update-interval=31536000 \
      --start-fullscreen \
      http://localhost:5000

    # 瀏覽器若被關閉/崩潰，稍候重開（維持 kiosk 不落回桌面）
    sleep 2
  done
) &
