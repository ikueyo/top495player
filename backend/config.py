"""
集中設定檔。
所有可調整的參數都放這裡，避免散落在程式各處。
可用環境變數覆寫（部署到 Pi 時方便），找不到才用預設值。
"""
import os
from pathlib import Path

# --- 路徑 ---
BASE_DIR = Path(__file__).resolve().parent.parent          # 專案根目錄
FRONTEND_DIR = BASE_DIR / "frontend"                       # 前端靜態檔
LOG_DIR = Path(os.environ.get("KP_LOG_DIR", BASE_DIR / "logs"))


def _env(name: str, default):
    """讀環境變數，型別跟著 default 走。"""
    raw = os.environ.get(name)
    if raw is None:
        return default
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        try:
            return int(raw)
        except ValueError:
            return default
    return raw


# --- Flask 伺服器 ---
HOST = _env("KP_HOST", "0.0.0.0")
PORT = _env("KP_PORT", 5000)
DEBUG = _env("KP_DEBUG", False)

# --- 相機 / 掃描 ---
SCAN_TIMEOUT_SEC = _env("KP_SCAN_TIMEOUT", 10)             # 掃描逾時秒數
CAMERA_SIZE = (
    _env("KP_CAM_WIDTH", 1280),
    _env("KP_CAM_HEIGHT", 720),
)
# 解析度越高越能讀到小張 QR Code，但越慢。1280x720 是堪用且穩定的折衷。

# --- OwnTone 播放引擎（AirPlay 2 → HomePod）---
# 改用 OwnTone 取代 mpv：mpv 走 PipeWire 的 AirPlay 1(RAOP)，HomePod 會在播放中休眠/淡出；
# OwnTone 原生支援 AirPlay 2，對 HomePod 有正確的 keepalive，可連續播放不斷。
OWNTONE_URL = _env("KP_OWNTONE_URL", "http://localhost:3689")
OWNTONE_TIMEOUT_SEC = _env("KP_OWNTONE_TIMEOUT", 8)
# 開機音量（0~100），避免半夜嚇到小孩
DEFAULT_VOLUME = _env("KP_VOLUME", 70)

# --- 網頁解析 ---
HTTP_USER_AGENT = _env(
    "KP_USER_AGENT",
    "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 KidPlayer/1.0",
)
HTTP_TIMEOUT_SEC = _env("KP_HTTP_TIMEOUT", 12)

# 副檔名判斷：用來從一般連結中辨識「這是音檔」
AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac")

# --- 預設文字 ---
FALLBACK_TITLE = "好聽的故事"
