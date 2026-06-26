#!/usr/bin/env bash
#
# 從原始碼編譯並安裝 OwnTone（AirPlay 2 播放引擎）到 Raspberry Pi。
# 為什麼要它：mpv 走 PipeWire 的 AirPlay 1(RAOP)，HomePod 會在播放中休眠/淡出；
#            OwnTone 原生支援 AirPlay 2，對 HomePod 有正確 keepalive，可連續播放不斷。
#
# Debian/trixie 沒有 owntone 套件，只能自編。本腳本在 Pi 上執行：
#   bash scripts/install-owntone.sh
# 約 15-25 分鐘（含相依與編譯）。已安裝過會跳過編譯。
#
set -euo pipefail

OWNTONE_USER="${OWNTONE_USER:-$USER}"
SRC_DIR="$HOME/owntone-server"
LIB_DIR="$HOME/owntone-library"

if command -v owntone >/dev/null 2>&1 || [ -x /usr/local/sbin/owntone ]; then
  echo "==> OwnTone 已安裝（$(owntone --version 2>/dev/null || /usr/local/sbin/owntone --version)）；跳過編譯。"
else
  echo "==> 1/4 安裝編譯相依"
  sudo apt-get update
  sudo apt-get install -y \
    build-essential git autoconf automake libtool gettext gawk gperf bison flex \
    pkg-config libconfuse-dev libunistring-dev libsqlite3-dev \
    libavcodec-dev libavformat-dev libavfilter-dev libswscale-dev libavutil-dev \
    libasound2-dev libgcrypt20-dev libavahi-client-dev zlib1g-dev libevent-dev \
    libplist-dev libsodium-dev libjson-c-dev libwebsockets-dev \
    libcurl4-openssl-dev libprotobuf-c-dev libxml2-dev libgnutls28-dev \
    libantlr3c-dev antlr3

  echo "==> 2/4 取得原始碼並 configure（AirPlay 2 需 libplist/libsodium/libgcrypt，已含）"
  rm -rf "$SRC_DIR"
  git clone --depth 1 https://github.com/owntone/owntone-server.git "$SRC_DIR"
  cd "$SRC_DIR"
  autoreconf -fi
  ./configure --prefix=/usr/local --sysconfdir=/etc --localstatedir=/var

  echo "==> 3/4 編譯與安裝（make -j$(nproc)）"
  make -j"$(nproc)"
  sudo make install
fi

echo "==> 4/4 設定 OwnTone"
# library 目錄（只播 HTTP 串流也需要一個有效目錄；用空目錄即可）
mkdir -p "$LIB_DIR"
sudo mkdir -p /var/cache/owntone /var/log/owntone
sudo chown -R "$OWNTONE_USER:$OWNTONE_USER" /var/cache/owntone /var/log/owntone "$LIB_DIR"
# 用本機帳號跑（預設 owntone 使用者不存在）、library 指向空目錄
sudo sed -i "s|uid = \"owntone\"|uid = \"$OWNTONE_USER\"|" /etc/owntone.conf
sudo sed -i "s|directories = { \"/srv/music\" }|directories = { \"$LIB_DIR\" }|" /etc/owntone.conf

sudo systemctl daemon-reload
sudo systemctl enable --now owntone.service
sleep 4

echo
echo "✅ OwnTone 安裝完成。API：http://localhost:3689"
echo "   探索到的輸出（應看到 HomePod 是 AirPlay 2）："
curl -s --max-time 5 http://localhost:3689/api/outputs || true
echo
echo "   若 HomePod 沒出現：確認 avahi-daemon 在跑、HomePod 與 Pi 同網段。"
