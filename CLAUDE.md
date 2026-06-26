# KidPlayer — Claude Code 操作備忘

Raspberry Pi 5 兒童故事機：3.5" 觸控掃 QR → 解析網頁抽音檔 → **OwnTone(AirPlay 2)** 串到 HomePod mini。
完整設計與技術筆記見 `README.md`；本檔是給 Claude 的**精簡操作指南 + 禁忌清單**（每次 session 載入，故求短而準）。

## 連線 / 部署 / 重啟
- Pi：使用者 `ikueyo`、IP `10.133.1.53`、主機 `ikusrpb5`，SSH 金鑰登入。程式在 Pi 上路徑 `~/kid_player`。
- 部署（Windows PowerShell）：`.\scripts\deploy.ps1 -PiHost 10.133.1.53`（內建 ssh/scp，免 WSL）。
- 改完後端要重啟：`ssh ikueyo@10.133.1.53 'systemctl --user restart kid-player.service'`
- 後端：`python3 -m backend`，systemd `--user` 服務（`kid-player.service`）。

## 環境事實
- Pi：Debian 13 **trixie**、桌面 **Wayland(labwc)**（不是 X11）、Python 3.13、kernel 6.18。
- 螢幕：Lafvin 3.5" **ILI9486** SPI，原生 **480×320 橫式**。觸控 XPT2046（認作 `ADS7846 Touchscreen`）。
- 播放引擎：**OwnTone**（`owntone.service`，API `:3689`），AirPlay 2 → HomePod。
- Windows 本機開發：用 `python`（不是 `python3`）；連不到 OwnTone 會自動進乾跑模式（不發聲）。

## ⛔ 禁忌（踩過雷，務必避免）
- **音訊**：用 OwnTone（AirPlay 2）。**不要回去用 mpv / PipeWire RAOP**——HomePod 會在播放中休眠淡出。
- **觸控**：用 libinput 校正矩陣（`/etc/udev/rules.d/99-kidplayer-touch.rules`）。**絕不**把輸入驅動換成 evdev（會弄壞開機、韌體日誌洗版）。
- **螢幕方向**：`piscreen,drm` 原生就是橫式。**不要**加 overlay `rotate=`、**不要**用 wlr-randr/kanshi 套 `transform 90`（都會把橫式轉成直式）。kanshi 鎖 `transform normal`。
- **部署**：Windows 上用 `deploy.ps1`，**不要** `bash deploy.sh`（會跑到沒安裝的 WSL）。
- chromium：必要 flag `--ozone-platform=wayland`、`--password-store=basic`；執行檔名是 `chromium`（不是 `chromium-browser`）。

## 快速驗證
- 後端：`curl http://localhost:5000/api/health` → `camera:true, player_dry_run:false`
- 播放：`curl http://localhost:3689/api/outputs` → HomePod 應為 `AirPlay 2`
- 螢幕：`grim -o SPI-1 /tmp/x.png` → 480×320=橫式正確、320×480=被轉成直式了

## 注意
- HomePod 別放孩子搆得到處（誤觸頂部會暫停＝淡出）。
- 換螢幕面板要重量觸控四角、重算校正矩陣（值是面板特定，見 README〈觸控〉）。
- 重大踩雷與正解都在 README，動相關子系統前先讀對應章節。
