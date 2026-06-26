"""
音訊輸出裝置管理 —— 透過 OwnTone 的 outputs API。

用途：讓使用者在 UI 上選要把聲音送到哪個喇叭，特別是 AirPlay 2 的 HomePod。
OwnTone 會自動以 mDNS 探索 AirPlay 2 / Chromecast / 本機 ALSA 等輸出。

對應前端：list_sinks() 回 [{name, description, is_default, airplay}]，
  - name        = OwnTone output id（前端選取後會原樣送回 set_sink）
  - description = 友善名稱（如「客廳」）
  - is_default  = 是否已選取（OwnTone 可同時選多個，這裡視為「使用中」）
  - airplay     = 是否為 AirPlay 裝置（前端標 AirPlay 標籤）

連不到 OwnTone（非 Pi / 服務沒開）時優雅降級（回空清單）。
"""
from __future__ import annotations

import logging

import requests

from . import config

log = logging.getLogger("kid_player.audio")

_BASE = config.OWNTONE_URL.rstrip("/")
_TIMEOUT = config.OWNTONE_TIMEOUT_SEC


def available() -> bool:
    try:
        return requests.get(f"{_BASE}/api/config", timeout=3).ok
    except requests.RequestException:
        return False


def list_sinks() -> list[dict]:
    """回傳 [{name, description, is_default, airplay}]，AirPlay 裝置排前面。"""
    try:
        data = requests.get(f"{_BASE}/api/outputs", timeout=_TIMEOUT).json()
    except (requests.RequestException, ValueError) as e:
        log.error("列出 OwnTone 輸出失敗：%s", e)
        return []

    sinks = []
    for o in data.get("outputs", []):
        is_airplay = str(o.get("type", "")).startswith("AirPlay")
        sinks.append({
            "name": str(o.get("id")),
            "description": o.get("name") or str(o.get("id")),
            "is_default": bool(o.get("selected")),
            "airplay": is_airplay,
        })
    sinks.sort(key=lambda d: (not d["airplay"], d["description"].lower()))
    return sinks


def set_sink(name: str) -> bool:
    """把指定 output 設為唯一使用中的喇叭（name 是 OwnTone output id）。"""
    try:
        r = requests.put(f"{_BASE}/api/outputs/set",
                         json={"outputs": [str(name)]}, timeout=_TIMEOUT)
        if r.ok:
            log.info("已切換輸出喇叭為 output id：%s", name)
            return True
        log.error("切換輸出失敗：HTTP %s", r.status_code)
        return False
    except requests.RequestException as e:
        log.error("切換輸出失敗：%s", e)
        return False
