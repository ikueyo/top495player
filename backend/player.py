"""
播放器控制器 —— 透過 OwnTone 的 HTTP API（AirPlay 2 → HomePod）。

為什麼用 OwnTone 而不是 mpv
---------------------------
mpv 把聲音送進 PipeWire，PipeWire 對 HomePod 走的是 **AirPlay 1（RAOP）**。
實測 HomePod mini 會在播放途中「休眠/丟棄串流」→ 約 20 秒就淡出沒聲音
（PipeWire RAOP 沒有 HomePod 期待的 AirPlay 2 keepalive/timing）。

OwnTone 原生支援 **AirPlay 2**，對 HomePod 有正確的連線維持，實測可連續播放不斷。
OwnTone 是常駐服務（systemd `owntone.service`，API 在 :3689），這個類別只負責用
HTTP API 控制它：載入清單(把音檔網址加進佇列)、上/下一首、停止、暫停、音量、查狀態。

跨平台
------
Windows 本機開發時連不到 OwnTone（:3689），會進入「乾跑模式」(dry-run)：
只記錄狀態、不真的發聲，方便測前端與 API。
"""
from __future__ import annotations

import logging
import threading
from typing import Optional

import requests

from . import config

log = logging.getLogger("kid_player.player")


class Track:
    """播放清單中的一首：音檔網址 + 顯示標題。"""

    __slots__ = ("url", "title")

    def __init__(self, url: str, title: str):
        self.url = url
        self.title = title

    def to_dict(self) -> dict:
        return {"url": self.url, "title": self.title}


class OwnTonePlayer:
    """
    用 OwnTone HTTP API 當播放引擎。執行緒安全（外部呼叫都加鎖）。

    標題對應：OwnTone 佇列只認音檔網址（標題會是醜醜的檔名），所以我們自己保留
    extractor 給的漂亮標題清單 self._tracks，並把 OwnTone 目前播放的佇列項目 id
    對回我們的索引來顯示標題。
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._base = config.OWNTONE_URL.rstrip("/")
        self._timeout = config.OWNTONE_TIMEOUT_SEC

        self._tracks: list[Track] = []      # 目前播放清單（含漂亮標題）
        self._item_ids: list[int] = []      # 對應 OwnTone 佇列項目 id（依順序）
        self._idle = True
        self._volume = config.DEFAULT_VOLUME

        self._dry_run = not self._owntone_reachable()
        if self._dry_run:
            log.warning("連不到 OwnTone（%s），播放器進入乾跑模式（不會發聲）", self._base)

    # ---------- 對外 API ----------

    def load(self, tracks: list[Track]) -> Optional[Track]:
        """載入新清單並從第一首開始播。回傳第一首。"""
        with self._lock:
            self._tracks = list(tracks)
            if not self._tracks:
                return None
            # 冷開機時 OwnTone 可能比後端晚起來；若先前判定為乾跑，這裡再探一次。
            if self._dry_run and self._owntone_reachable():
                self._dry_run = False
                log.info("OwnTone 已就緒，離開乾跑模式")
            self._idle = False
            if not self._dry_run:
                self._ensure_output_selected()
                self._set_owntone_volume(self._volume)
                uris = ",".join(t.url for t in self._tracks)
                # clear=true 清空舊佇列、playback=start 立刻開播
                self._api("POST", "/api/queue/items/add",
                          params={"uris": uris, "clear": "true", "playback": "start"})
                self._refresh_item_ids()
            log.info("載入播放清單共 %d 首，首播：%s",
                     len(self._tracks), self._tracks[0].title)
            return self._tracks[0]

    def next(self) -> Optional[Track]:
        return self._step("next", +1)

    def prev(self) -> Optional[Track]:
        return self._step("previous", -1)

    def stop(self):
        """停止播放、清空佇列、回到待機。"""
        with self._lock:
            self._idle = True
            self._tracks = []
            self._item_ids = []
            if not self._dry_run:
                self._api("PUT", "/api/player/stop")
                self._api("PUT", "/api/queue/clear")
            log.info("已停止播放，回到待機")

    def toggle_pause(self) -> bool:
        """切換暫停/續播，回傳是否處於暫停。"""
        with self._lock:
            if self._dry_run or self._idle:
                return False
            self._api("PUT", "/api/player/toggle")
            return self._player_state().get("state") == "pause"

    def set_volume(self, value: int) -> int:
        """設定音量 0~100，回傳實際設定值。"""
        value = max(0, min(100, int(value)))
        with self._lock:
            self._volume = value
            if not self._dry_run:
                self._set_owntone_volume(value)
            log.info("音量設為 %d", value)
            return value

    def change_volume(self, delta: int) -> int:
        """相對調整音量，回傳調整後的值。"""
        return self.set_volume(self._current_volume() + delta)

    def status(self) -> dict:
        """前端輪詢用狀態。"""
        with self._lock:
            if self._dry_run:
                idx = 0 if self._tracks and not self._idle else -1
                title = self._tracks[idx].title if (0 <= idx < len(self._tracks)) else ""
                return {
                    "idle": self._idle, "title": title, "index": max(idx, 0),
                    "total": len(self._tracks), "volume": self._volume,
                    "dry_run": True,
                }

            st = self._player_state()
            state = st.get("state", "stop")
            # OwnTone 整份佇列播完 → state 變 "stop" → 我們也回待機
            if state == "stop" and not self._idle:
                log.info("播放清單已全部播畢，自動回待機")
                self._idle = True
                self._tracks = []
                self._item_ids = []

            idx = self._index_of(st.get("item_id"))
            title = self._tracks[idx].title if (0 <= idx < len(self._tracks)) else ""
            vol = st.get("volume")
            return {
                "idle": self._idle,
                "title": title,
                "index": max(idx, 0),
                "total": len(self._tracks),
                "volume": int(vol) if isinstance(vol, (int, float)) else self._volume,
                "dry_run": False,
            }

    def shutdown(self):
        # OwnTone 是獨立常駐服務，這裡不需要關它；只停掉目前播放即可。
        with self._lock:
            if not self._dry_run:
                self._api("PUT", "/api/player/stop")

    # ---------- 內部：清單導覽 ----------

    def _step(self, owntone_cmd: str, delta: int) -> Optional[Track]:
        with self._lock:
            if not self._tracks:
                return None
            cur = self._index_of(self._player_state().get("item_id")) if not self._dry_run else 0
            cur = cur if cur >= 0 else 0
            new = max(0, min(len(self._tracks) - 1, cur + delta))
            if new == cur and delta != 0 and not self._dry_run:
                # 已在頭/尾：原地不動（OwnTone previous 會重播本首，這裡直接回現曲）
                return self._tracks[cur]
            if not self._dry_run:
                self._api("PUT", f"/api/player/{owntone_cmd}")
            log.info("切換到第 %d 首：%s", new, self._tracks[new].title)
            return self._tracks[new]

    def _index_of(self, item_id) -> int:
        if item_id in self._item_ids:
            return self._item_ids.index(item_id)
        return -1

    def _current_volume(self) -> int:
        if self._dry_run:
            return self._volume
        vol = self._player_state().get("volume")
        return int(vol) if isinstance(vol, (int, float)) else self._volume

    # ---------- 內部：OwnTone HTTP ----------

    @staticmethod
    def _owntone_reachable() -> bool:
        try:
            r = requests.get(f"{config.OWNTONE_URL.rstrip('/')}/api/config",
                             timeout=3)
            return r.ok
        except requests.RequestException:
            return False

    def _api(self, method: str, path: str, **kwargs) -> Optional[dict]:
        """送一個 OwnTone API 請求；失敗只記 log、不讓整台機器卡住。"""
        try:
            r = requests.request(method, f"{self._base}{path}",
                                 timeout=self._timeout, **kwargs)
            if not r.ok:
                log.error("OwnTone %s %s → HTTP %s", method, path, r.status_code)
                return None
            if r.content and "application/json" in r.headers.get("Content-Type", ""):
                return r.json()
            return {}
        except requests.RequestException as e:
            log.error("OwnTone 請求失敗 %s %s：%s", method, path, e)
            return None

    def _player_state(self) -> dict:
        return self._api("GET", "/api/player") or {}

    def _set_owntone_volume(self, value: int):
        self._api("PUT", "/api/player/volume", params={"volume": int(value)})

    def _refresh_item_ids(self):
        q = self._api("GET", "/api/queue") or {}
        items = q.get("items", [])
        items.sort(key=lambda it: it.get("position", 0))
        self._item_ids = [it.get("id") for it in items]

    def _ensure_output_selected(self):
        """
        確保有選到輸出喇叭；若一個都沒選，自動選第一個 AirPlay 2 輸出（HomePod）。
        若使用者已從音響面板選過喇叭，就尊重其選擇、不覆蓋。
        """
        data = self._api("GET", "/api/outputs") or {}
        outputs = data.get("outputs", [])
        if any(o.get("selected") for o in outputs):
            return
        airplay = next((o for o in outputs
                        if str(o.get("type", "")).startswith("AirPlay")), None)
        target = airplay or (outputs[0] if outputs else None)
        if target:
            self._api("PUT", f"/api/outputs/{target['id']}",
                      json={"selected": True})
            log.info("自動選取輸出喇叭：%s（%s）",
                     target.get("name"), target.get("type"))


# 單例：整個 app 共用一個播放器
player = OwnTonePlayer()
