# 🧸 KidPlayer — Raspberry Pi 5 兒童專屬互動故事機

3.5 吋觸控螢幕上的「大按鈕」介面，讓孩子自己掃描實體卡片上的 QR Code，
系統解析網頁、抽出音檔，透過 **OwnTone（AirPlay 2）** 串到 **HomePod mini** 播放，
螢幕同步顯示故事標題並提供 上一個 / 換卡片 / 下一個 控制。

> 本版為 handover.md 的**專家重構版**，架構與原版不同（見〈與原版的差異〉）。

---

## 📌 目前狀態（最後更新：2026-06-26）

系統為 **Debian 13 (trixie)**，桌面是 **Wayland（labwc）**，不是舊版 X11/LXDE。
以下全部已實機 + 冷開機驗證通過：

| 子系統 | 狀態 | 重點 |
|--------|------|------|
| 後端三層架構 | ✅ | 掃描 → 解析 → 播放；`python3 -m backend`，systemd `--user` 自動重啟 |
| 相機 + QR 掃描 | ✅ | imx708，連續自動對焦（Macro）；掃描畫面有**即時相機預覽** |
| 康軒卡片解析 | ✅ | qr.knsh → top945 → GetUrl → 11 首 mp3（見〈康軒卡片解析機制〉） |
| **播放 → HomePod** | ✅ | 改用 **OwnTone（AirPlay 2）**；舊的 mpv→PipeWire→RAOP 會讓 HomePod 休眠淡出（見〈音訊〉） |
| 3.5" SPI 螢幕 | ✅ | Lafvin ILI9486，`piscreen,drm`（DRM/KMS），原生 480×320 橫式（見〈顯示〉） |
| 觸控校正 | ✅ | libinput 校正矩陣（udev），**沒換驅動**（見〈觸控〉） |
| 電源鍵 | ✅ | 板上電源鍵短按 = 乾淨關機（見〈電源鍵〉） |
| Wi-Fi 省電 | ✅ | 已關閉（曾害 AirPlay 早期斷音） |
| 開機自動 kiosk | ✅ | labwc autostart → chromium 全螢幕，崩潰自動重開 |

帳號 / 主機 / IP：使用者 `ikueyo`、主機名 `ikusrpb5`、IP `10.133.1.53`。

---

## 🤝 從另一台電腦協作（無縫接軌要建立什麼）

目前程式碼放在 Windows 本機資料夾，**還不是 git 倉庫**。要讓任何電腦都能接手，建立以下三件事：

### 1. Git 倉庫 + 遠端（最關鍵）
讓程式碼有單一真實來源，任何電腦 `git clone` 就有完整專案。
```bash
cd KidPlayer
git init
git add -A
git commit -m "KidPlayer baseline"
# 在 GitHub/GitLab 開一個私有 repo，然後：
git remote add origin <你的-repo-url>
git push -u origin main
```
`.gitignore` 已建好（排除 __pycache__、logs、SSH 金鑰等）。
之後在新電腦：`git clone <repo-url>` 即可。

### 2. 新電腦的必備工具
| 工具 | 用途 | Windows | Mac/Linux |
|------|------|---------|-----------|
| Git | 取得/同步程式碼 | 內建或裝 Git for Windows | 內建 |
| OpenSSH (`ssh`/`scp`) | 部署到 Pi | Win10+ 內建 | 內建 |
| PowerShell | 跑 `deploy.ps1` | 內建 | 用 `deploy.sh` 或手動 scp |
| Python 3 | 本機乾跑後端（選用） | python.org | 內建 |

### 3. SSH 連到 Pi
每台協作電腦各自產生金鑰並把**公鑰**加到 Pi：
```bash
ssh-keygen -t ed25519                       # 新電腦上產生（若還沒有）
ssh-copy-id ikueyo@10.133.1.53              # 或手動把 .pub 貼到 Pi ~/.ssh/authorized_keys
ssh ikueyo@10.133.1.53 'echo ok'            # 測試
```
> 金鑰**不要**進 git（`.gitignore` 已排除）。每台電腦用自己的金鑰。

### 接手流程（新電腦三步驟）
```powershell
git clone <repo-url>; cd KidPlayer          # 1. 取得程式
.\scripts\deploy.ps1 -PiHost 10.133.1.53    # 2. 部署到 Pi（PowerShell）
# 3. 改完程式 → 再跑 deploy.ps1 → 在 Pi 上 systemctl --user restart kid-player.service
```
**整台 Pi 的環境**（OwnTone、螢幕/觸控/電源/Wi-Fi 設定、服務、kiosk）都能用
`bash scripts/install.sh` 一鍵重現——換新 SD 卡或新 Pi 也照這個跑（見〈從零重建〉）。

---

## 架構

```
KidPlayer/
├── backend/                 # Flask 後端（python3 -m backend 啟動）
│   ├── app.py               #   路由 + 服務前端：/api/scan /control /status /volume /audio/* /camera/preview.jpg
│   ├── config.py            #   集中設定（環境變數可覆寫）；含 OWNTONE_URL
│   ├── scanner.py           #   相機 + QR（picamera2 + pyzbar），單例、連續自動對焦、**掃描即時預覽 JPEG**
│   ├── extractor.py         #   網頁解析：JS 跳轉跟隨 + 康軒 top945 專屬 + 通用 audio 抓取
│   ├── player.py            #   **OwnTone HTTP API 控制器**：載入清單/上下首/暫停/音量/播畢偵測
│   ├── audio.py             #   音訊輸出（OwnTone outputs API）：列出/切換喇叭（HomePod=AirPlay 2）
│   └── requirements.txt
├── frontend/                # 純 vanilla JS（無 CDN、可離線），後端同源服務
│   ├── index.html           #   三狀態 UI（待機/掃描預覽/播放）+ 頂部音響面板
│   ├── style.css
│   └── app.js
├── scripts/
│   ├── deploy.ps1           # 【Windows 用這個】PowerShell + 內建 ssh/scp 部署
│   ├── install.sh           # 【Pi 上一鍵安裝】系統套件 + OwnTone + 所有設定 + 服務 + kiosk
│   ├── install-owntone.sh   # 從原始碼編譯安裝 OwnTone（AirPlay 2）
│   └── run-dev.sh           # 本機乾跑後端
├── systemd/kid-player.service
├── config/                  # 會被 install.sh 佈到系統/使用者位置
│   ├── labwc-autostart.sh           # 開機 kiosk（→ ~/.config/labwc/autostart）
│   ├── kanshi-config                # 螢幕橫式鎖定（→ ~/.config/kanshi/config）
│   ├── 99-kidplayer-touch.rules     # 觸控校正矩陣（→ /etc/udev/rules.d/）
│   ├── 10-kidplayer-powerkey.conf   # 電源鍵乾淨關機（→ /etc/systemd/logind.conf.d/）
│   ├── 10-wifi-powersave-off.conf   # 關 Wi-Fi 省電（→ /etc/NetworkManager/conf.d/）
│   └── (lxde-autostart.txt / wayfire-autostart.ini —— 舊 X11/Wayfire，已不用，僅留參考)
└── README.md
```

### 資料流

```
觸控「掃描」 → /api/scan
  → scanner 開相機掃 QR（連續自動對焦；同時把影格存成 JPEG 給前端預覽）
  → extractor 解析（JS 跳轉 / 康軒 GetUrl / 通用）→ [Track ...] 播放清單
  → player 把音檔網址加進 OwnTone 佇列並開播 → OwnTone AirPlay 2 → HomePod mini
前端掃描中每 ~0.18s 抓 /api/camera/preview.jpg 顯示相機畫面；
播放中每 2s 輪詢 /api/status：多首切換同步標題；整份播畢後端回待機，前端跟著回大按鈕。
頂部 🔊 音響 → /api/volume 調音量、/api/audio/* 列出與切換喇叭（OwnTone outputs）。
```

---

## 🔊 音訊 —— 為什麼用 OwnTone（重要技術成果）

**症狀**：用 mpv 播放時，HomePod 播約 10–20 秒就「淡出」沒聲音。

**完整診斷結論**（逐一排除）：
- mpv 一直有在送（播放位置持續前進、整首已快取、無 underrun）→ **不是 Pi/mpv/網路**。
- 直接送原始 PCM 測試音可連續 40 秒不斷 → **RAOP 管線本身能撐**。
- 真因：mpv 走 PipeWire 的 **AirPlay 1（RAOP）**，而 **HomePod mini 期待 AirPlay 2 的 keepalive/timing**；
  音樂有強弱起伏時 HomePod 收不到它要的同步 → **自己休眠停播（淡出）**。這是 PipeWire↔HomePod 的已知相容性限制。

**解法**：改用 **OwnTone**（原生 AirPlay 2，對 HomePod 有正確 keepalive）。實測連續播放不斷。
- OwnTone 是常駐服務（`owntone.service`，API 在 `:3689`），自原始碼編譯（trixie 沒套件）：`scripts/install-owntone.sh`。
- `player.py` 用 OwnTone HTTP API：`POST /api/queue/items/add?uris=...&clear=true&playback=start`、
  `PUT /api/player/{next,previous,toggle,stop,volume}`、`GET /api/player`、`GET/PUT /api/outputs`。
- `audio.py` 用 `/api/outputs`（HomePod 會顯示為 `AirPlay 2`、`requires_auth:false` 免配對）。
- 標題：OwnTone 佇列只認網址，所以後端自己保留漂亮標題清單，用佇列項目 id 對回索引顯示。

> ⚠️ HomePod mini 頂部是觸控面板，**誤觸會暫停**（也是一種「淡出」）。放在孩子搆不到的地方。
> 若連線變舊沒聲音：`sudo systemctl restart pipewire wireplumber` 或重啟 owntone 可重建。

---

## 🖼 顯示 —— 3.5" SPI 螢幕（已解決）

**螢幕**：Lafvin 3.5" 480×320 SPI TFT｜驅動 IC **ILI9486**｜觸控 **XPT2046**（系統認作 `ADS7846 Touchscreen`）。

**白屏原因**：乾淨的 trixie `config.txt` 沒有這片螢幕的 overlay、SPI 也沒開 → 背光亮但面板沒驅動。

**關鍵觀念**：trixie 是 **Wayland（labwc/wlroots）**，只認 **DRM/KMS**；舊 `tft35a` 是 **fbtft**（只做 `/dev/fb0`，Wayland 不用），而且 trixie 已移除該 overlay → 必須用 **DRM 版**驅動。

**正解** —— `/boot/firmware/config.txt` 末尾（install.sh 會自動寫）：
```ini
dtparam=spi=on
dtoverlay=piscreen,drm,speed=16000000
```
- `piscreen` 就是 ILI9486 螢幕；加 **`drm`** 綁 `drm/tiny/ili9486.ko`（非 fbtft），同時帶起 XPT2046 觸控。
- 結果：`card1`→`ili9486`、`card1-SPI-1` connected；labwc 因 HDMI 未接會**自動選 SPI-1**。

**橫式方向（踩過雷）**：`piscreen,drm` **原生就是 480×320 橫式，不要做任何旋轉**。
- ❌ overlay 別加 `rotate=`、❌ 別用 wlr-randr/kanshi 套 `transform 90`（都會把橫式轉成直式）。
- ✅ kanshi（`~/.config/kanshi/config`）顯式鎖 `transform normal` 當保險。要轉才改它（normal/90/180/270）。
- 驗證：`grim -o SPI-1 /tmp/x.png`，**480×320=橫式正確**、320×480=被轉成直式了。
- 別再試 `tft35a`/`fbtft`/`waveshare35a`（trixie 沒有或會洗版且 Wayland 用不到）。

---

## 🖐 觸控校正（已解決，維持 libinput）

**裝置**：XPT2046/ADS7846 電阻式。Wayland 下用 **libinput 校正矩陣**，**絕不換輸入驅動**。

> 🧨 **歷史大雷（絕對避免）**：曾為了 `xinput_calibrator` 把觸控強制切到 `evdev` 驅動，
> 結果 X 起不來、卡文字主控台、韌體洗版。**不要為了校正而換驅動。**

**做法**（已完成）：
1. 用 `evtest /dev/input/event5` 點四角量 raw `ABS_X/ABS_Y` 範圍。
2. 算出 libinput 校正矩陣（normalized 座標的 2x3 affine：`a b c d e f`）。
   本面板量到：軸交換 + Y 反轉，實際 raw 約 x:435..3715、y:404..3833。得到：
   ```
   LIBINPUT_CALIBRATION_MATRIX = 0 1.1943 -0.1179 -1.2484 0 1.1326
   ```
3. 持久化：`/etc/udev/rules.d/99-kidplayer-touch.rules`（repo 內 `config/99-kidplayer-touch.rules`），reboot 生效。
   驗證：`sudo libinput list-devices` 的 ADS7846 應顯示該 Calibration。
> 換不同面板要重量四角、重算矩陣（值是面板特定的）。labwc `rc.xml` 已把觸控 `mapToOutput="SPI-1"`。

---

## 🔌 電源鍵（板上實體鍵 = 乾淨關機）

Pi 5 板上（USB-C 旁）有電源鍵。kiosk 下桌面的 `rpi-gui-nop` 會 block 電源鍵 → 短按沒反應。
解法：`/etc/systemd/logind.conf.d/10-kidplayer-powerkey.conf` 設 `PowerKeyIgnoreInhibited=yes`
（repo `config/10-kidplayer-powerkey.conf`）→ **短按電源鍵直接乾淨關機；關機後再按一下開機**。

---

## 🛜 Wi-Fi 省電（已關閉）

NetworkManager 預設對 Wi-Fi 開省電，會害 AirPlay 早期斷音。已關閉並持久化：
`/etc/NetworkManager/conf.d/10-wifi-powersave-off.conf`（`wifi.powersave=2`）+ 即時 `iw dev wlan0 set power_save off`。
驗證：`iw dev wlan0 get power_save` 應為 `off`。

---

## 🎴 康軒卡片解析機制（技術筆記）

康軒卡片的 QR 不直接給音檔，而是多層、靠 JS/AJAX 的鏈（原版 `requests+bs4` 抓不到）：
```
1) QR：           https://qr.knsh.com.tw/XXXXX
2) JS 跳轉頁：    location.href = "https://www.top945.com.tw/service/mp3C/index?TheGUID=<GUID>"
3) top945 頁含：  GUID_Mp3、ID_Mp3、jPlayerPlaylist[ {title, mp3: mp3Play + "/01_開始嘍！.mp3"}, ... ] ← 11 首
                  但 mp3Play 基底是空的，要再打 AJAX：
4) POST https://www.top945.com.tw/service/mp3C/GetUrl  (GUID_Mp3=<GUID>&ID_Mp3=<ID>)
     → 回基底，如 /Upload/ReadMp3/<ID>/mp3-<GUID>
5) 完整音檔 = urljoin(頁面, 基底 + "/01_開始嘍！.mp3")  → audio/mpeg ✅
   檔名含中文，已 percent-encode（見 extractor.encode_url）。
```
`extractor.py` 依序試：① 康軒 top945 專屬 → ② 通用 `<audio>`/mp3 → ③ 跟隨 JS/meta 跳轉。

---

## 開發 → 部署流程

### 1. 本機乾跑（Windows，沒有相機/OwnTone 也能測前端與 API）
```powershell
# ⚠️ Windows 上用 python（不是 python3，python3 常指到沒裝套件的商店版）
python -m pip install flask requests beautifulsoup4 opencv-python-headless pyzbar
python -m backend          # 在 KidPlayer 目錄下
# 瀏覽器開 http://localhost:5000；連不到 OwnTone 會自動進「乾跑模式」（API/UI 可測、不發聲）
```

### 2. 送到 Pi（Windows PowerShell，用內建 ssh/scp，免 WSL）
```powershell
.\scripts\deploy.ps1 -PiHost 10.133.1.53
# 預設帳號 ikueyo；可加 -PiUser 覆寫
```
> 不要用 `bash scripts/deploy.sh` —— PowerShell 的 `bash` 會跑到沒安裝發行版的 WSL。

### 3. 改完程式後在 Pi 上重啟後端
```bash
ssh ikueyo@10.133.1.53 'systemctl --user restart kid-player.service'
```

---

## 從零重建（換 SD 卡 / 新 Pi）

1. **燒錄 Raspberry Pi OS (64-bit, trixie 或更新)**，Imager 先設好帳號 `ikueyo`、Wi-Fi、**開啟 SSH**。
2. 從協作電腦把公鑰加到 Pi（見〈協作〉），`deploy.ps1 -PiHost <IP>` 部署程式。
3. 在 Pi 上一鍵安裝：
   ```bash
   cd ~/kid_player && bash scripts/install.sh    # 含 OwnTone 編譯，約 20-30 分鐘
   sudo reboot                                    # 讓 config.txt / udev / logind 生效
   ```
4. 驗證：`curl http://localhost:5000/api/health`（camera:true, player_dry_run:false）、
   `curl http://localhost:3689/api/outputs`（HomePod 是 AirPlay 2）、掃卡片實測播放與控制。

---

## 與原版（handover.md）的差異

| 主題 | 原版 | 本版 |
|------|------|------|
| 上一個/下一個 | 只回假字串 | **真的可切**：解析整頁成清單，OwnTone 佇列上/下一首 |
| 播放引擎 | 每次 `Popen('mpv', url)` | **OwnTone（AirPlay 2）**，HomePod 不再休眠淡出 |
| 網頁解析 | base URL 寫死、只抓一個 audio | JS 跳轉跟隨 + 康軒 GetUrl + `urljoin` |
| 相機 | 每次重建、色序錯、無對焦 | 單例、連續自動對焦、**掃描即時預覽** |
| 前端 | Vue 走 CDN、`file://` + CORS | 純 JS、後端同源、離線可用 |
| 音響/音量 | 無 | UI 可選喇叭（AirPlay 2）+ 音量 |
| 啟動/維運 | `python3 app.py` | `python3 -m backend` + systemd 自動重啟 + 集中設定 |

---

## 常用指令（在 Pi 上）

```bash
systemctl --user status kid-player.service        # 後端狀態
journalctl --user -u kid-player.service -f         # 後端日誌
systemctl --user restart kid-player.service        # 改完重新部署後重啟
curl http://localhost:5000/api/health              # 健康檢查
systemctl status owntone.service                   # OwnTone 狀態
curl http://localhost:3689/api/outputs             # 看 AirPlay 2 / 喇叭
grim -o SPI-1 /tmp/x.png                           # 抓螢幕實際畫面（驗證橫式）
```

## 可調設定（環境變數，或寫進 systemd 服務的 Environment=）

| 變數 | 預設 | 說明 |
|------|------|------|
| `KP_VOLUME` | 70 | 開機音量 0–100 |
| `KP_SCAN_TIMEOUT` | 10 | 掃描逾時秒數 |
| `KP_CAM_WIDTH` / `KP_CAM_HEIGHT` | 1280 / 720 | 相機解析度（越大越能讀小 QR，但越慢） |
| `KP_PORT` | 5000 | 後端埠 |
| `KP_OWNTONE_URL` | http://localhost:3689 | OwnTone API 位址 |
