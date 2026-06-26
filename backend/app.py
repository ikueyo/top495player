"""
Flask 入口：把相機掃描、網頁解析、mpv 播放三者串起來，並提供前端。

與原版差異
----------
  - 前端改由 Flask「同源」服務（GET /），不再用 file:// 開啟 → 免 CORS、可離線
  - /scan 解析整頁音檔組成播放清單，交給常駐 mpv
  - /control/<action> 真的會動：next / prev / pause / stop
  - 新增 /api/status 供前端輪詢目前播放狀態（含「播畢自動回待機」）
"""
from __future__ import annotations

import logging

from flask import Flask, Response, jsonify, request, send_from_directory

from . import audio, config
from .extractor import extract_tracks
from .player import player
from .scanner import scanner

logging.basicConfig(
    level=logging.DEBUG if config.DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("kid_player.app")

app = Flask(__name__, static_folder=None)


# ---------- 前端 ----------

@app.route("/")
def index():
    return send_from_directory(config.FRONTEND_DIR, "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(config.FRONTEND_DIR, filename)


# ---------- API ----------

@app.route("/api/scan", methods=["POST"])
def scan():
    """掃描 QR → 解析網頁 → 載入播放清單 → 開始播。"""
    content = scanner.scan()
    if not content:
        return jsonify({"status": "timeout"}), 200

    # QR 內容若不是網址，可能是直接的音檔連結，也試著播
    if content.startswith("http://") or content.startswith("https://"):
        tracks = extract_tracks(content)
        # 解析不到音檔，但 QR 本身就是音檔網址 → 直接播它
        if not tracks and _looks_playable(content):
            from .player import Track
            tracks = [Track(url=content, title=config.FALLBACK_TITLE)]
        if not tracks:
            return jsonify({"status": "error", "message": "網頁裡找不到可播放的音檔"}), 200
        first = player.load(tracks)
        return jsonify({
            "status": "success",
            "title": first.title,
            "total": len(tracks),
        })

    return jsonify({"status": "error", "message": "掃到的不是網址"}), 200


@app.route("/api/control/<action>", methods=["POST"])
def control(action: str):
    """播放控制：next / prev / stop / pause。"""
    if action == "stop":
        player.stop()
        return jsonify({"status": "success"})
    if action == "pause":
        paused = player.toggle_pause()
        return jsonify({"status": "success", "paused": paused})
    if action in ("next", "prev"):
        track = player.next() if action == "next" else player.prev()
        if not track:
            return jsonify({"status": "error", "message": "沒有可切換的曲目"}), 200
        return jsonify({"status": "success", "title": track.title})
    return jsonify({"status": "error", "message": f"未知指令：{action}"}), 400


@app.route("/api/camera/preview.jpg", methods=["GET"])
def camera_preview():
    """掃描中相機即時預覽（最新一張影格）。尚無影格時回 204。"""
    jpeg = scanner.latest_jpeg()
    if not jpeg:
        return ("", 204)
    resp = Response(jpeg, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/status", methods=["GET"])
def status():
    """前端輪詢：回傳目前狀態（標題、是否待機、進度）。"""
    return jsonify(player.status())


@app.route("/api/volume", methods=["POST"])
def set_volume():
    """調整音量。JSON 可帶 {delta: ±N} 相對調整，或 {value: N} 直接設定。"""
    data = request.get_json(silent=True) or {}
    if "delta" in data:
        vol = player.change_volume(int(data["delta"]))
    elif "value" in data:
        vol = player.set_volume(int(data["value"]))
    else:
        return jsonify({"status": "error", "message": "需要 delta 或 value"}), 400
    return jsonify({"status": "success", "volume": vol})


@app.route("/api/audio/devices", methods=["GET"])
def audio_devices():
    """列出可用的喇叭（含 AirPlay 的 HomePod）。"""
    return jsonify({"available": audio.available(), "devices": audio.list_sinks()})


@app.route("/api/audio/device", methods=["POST"])
def audio_set_device():
    """切換輸出喇叭。前端以 JSON {name: ...} 送來。"""
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    if not name:
        return jsonify({"status": "error", "message": "缺少裝置名稱"}), 400
    ok = audio.set_sink(name)
    return jsonify({"status": "success" if ok else "error"})


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "ok": True,
        "camera": scanner.available,
        "player_dry_run": player.status()["dry_run"],
    })


def _looks_playable(url: str) -> bool:
    return url.lower().split("?")[0].endswith(config.AUDIO_EXTENSIONS)


if __name__ == "__main__":
    log.info("KidPlayer 後端啟動於 %s:%s（相機=%s）",
             config.HOST, config.PORT, scanner.available)
    # 正式裝置單機使用，Flask 內建伺服器足夠；threaded 讓掃描與輪詢不互卡
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, threaded=True)
