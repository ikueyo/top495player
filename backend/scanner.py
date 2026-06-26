"""
相機 + QR Code 掃描。

設計重點
--------
原版每次 /scan 都 `from picamera2 import Picamera2` 並重建相機物件，
缺點是慢（每次都要熱機）且容易因前一次沒關乾淨而報錯。
這裡把相機封裝成單例、惰性初始化、用完即停（但不銷毀模組），
並在非 Pi 環境（本機 Windows 開發）優雅降級。
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Optional

from . import config

log = logging.getLogger("kid_player.scanner")

# 這些套件只有 Pi 上才裝得起來；本機開發時 import 會失敗，要能容錯。
try:
    from picamera2 import Picamera2  # type: ignore
    import cv2  # type: ignore
    from pyzbar.pyzbar import decode as zbar_decode  # type: ignore
    _CAMERA_STACK_OK = True
except Exception as e:  # noqa: BLE001 - 任何 import 失敗都當作沒相機
    Picamera2 = None  # type: ignore
    cv2 = None  # type: ignore
    zbar_decode = None  # type: ignore
    _CAMERA_STACK_OK = False
    log.warning("相機相關套件無法載入（非 Pi 環境？）：%s", e)

# 自動對焦控制（Camera Module 3 有，Module 1/2 沒有；取不到就略過）。
try:
    from libcamera import controls as _libcam_controls  # type: ignore
except Exception:  # noqa: BLE001
    _libcam_controls = None


class QrScanner:
    """從相機畫面持續掃描，讀到第一個 QR Code 就回傳其內容字串。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._cam = None
        # 掃描中的即時預覽（最新一張 JPEG），給前端 /api/camera/preview.jpg 取用
        self._preview_lock = threading.Lock()
        self._latest_jpeg: Optional[bytes] = None

    @property
    def available(self) -> bool:
        return _CAMERA_STACK_OK

    def _ensure_camera(self):
        if self._cam is not None:
            return
        self._cam = Picamera2()
        cfg = self._cam.create_video_configuration(
            main={"size": config.CAMERA_SIZE, "format": "RGB888"}
        )
        self._cam.configure(cfg)

    def _enable_autofocus(self):
        """
        對 Camera Module 3 啟動連續自動對焦。
        若是沒有對焦馬達的舊鏡頭（Module 1/2），set_controls 會丟例外，直接忽略。
        """
        if _libcam_controls is None:
            return
        try:
            self._cam.set_controls({
                "AfMode": _libcam_controls.AfModeEnum.Continuous,
                "AfRange": _libcam_controls.AfRangeEnum.Macro,  # 偏好近距離，掃卡片
            })
            log.info("已啟用連續自動對焦（近距離模式）")
        except Exception as e:  # noqa: BLE001
            log.info("此鏡頭不支援自動對焦，略過：%s", e)

    def scan(self, timeout: Optional[float] = None) -> Optional[str]:
        """
        開相機掃描，最多掃 timeout 秒。
        讀到 QR 就回傳內容；逾時回傳 None。
        """
        if not self.available:
            log.error("相機不可用，無法掃描")
            return None

        timeout = timeout or config.SCAN_TIMEOUT_SEC
        with self._lock:  # 一次只允許一個掃描，避免相機被同時搶用
            try:
                self._ensure_camera()
                self._cam.start()
                self._enable_autofocus()
                self._set_preview(None)   # 清掉上一次掃描的殘影
                start = time.time()
                frames = 0
                while time.time() - start < timeout:
                    frame = self._cam.capture_array()
                    frames += 1
                    self._update_preview(frame)
                    result = self._decode(frame)
                    if result:
                        log.info("掃描到內容：%s", result)
                        return result
                log.info("掃描逾時（%.0f 秒、共處理 %d 張影格仍未讀到 QR Code）",
                         timeout, frames)
                return None
            except Exception as e:  # noqa: BLE001
                log.exception("掃描過程發生錯誤：%s", e)
                return None
            finally:
                try:
                    if self._cam:
                        self._cam.stop()
                except Exception:  # noqa: BLE001
                    pass

    # ---------- 即時預覽 ----------

    def _update_preview(self, frame):
        """把目前影格縮小、編成 JPEG 存起來，供前端掃描預覽用。失敗就略過。"""
        try:
            small = cv2.resize(frame, (480, 270))
            bgr = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)  # cv2 編碼用 BGR
            ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 70])
            if ok:
                self._set_preview(buf.tobytes())
        except Exception:  # noqa: BLE001 - 預覽不重要，壞了也不能影響掃描
            pass

    def _set_preview(self, data: Optional[bytes]):
        with self._preview_lock:
            self._latest_jpeg = data

    def latest_jpeg(self) -> Optional[bytes]:
        """回傳最近一張掃描預覽影格（JPEG bytes）；尚無則 None。"""
        with self._preview_lock:
            return self._latest_jpeg

    @staticmethod
    def _decode(frame) -> Optional[str]:
        # RGB888 轉灰階給 pyzbar，灰階對 QR 偵測最穩定也最快。
        gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        objects = zbar_decode(gray)
        if objects:
            return objects[0].data.decode("utf-8", errors="replace").strip()
        return None


# 單例
scanner = QrScanner()
