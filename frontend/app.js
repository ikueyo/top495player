/*
 * 兒童故事機前端邏輯（純 vanilla JS，無外部依賴 / 無 CDN）。
 *
 * 狀態機：idle ⇄ scanning → playing → (播畢自動回 idle)
 * 與後端同源，呼叫 /api/* 即可，免 CORS。
 */
(function () {
  "use strict";

  // 同源呼叫；保留可覆寫，方便在 PC 上連 Pi 測試
  var API = window.KP_API_BASE || "";

  var STATE = { IDLE: "idle", SCANNING: "scanning", PLAYING: "playing" };
  var state = STATE.IDLE;
  var statusTimer = null;

  var els = {
    scanBtn: document.getElementById("scan-btn"),
    scanning: document.getElementById("scanning-view"),
    playing: document.getElementById("playing-view"),
    title: document.getElementById("story-title"),
    toast: document.getElementById("toast"),
    audioFab: document.getElementById("audio-fab"),
    audioModal: document.getElementById("audio-modal"),
    audioClose: document.getElementById("audio-close"),
    audioList: document.getElementById("audio-list"),
    volumeValue: document.getElementById("volume-value"),
    camPreview: document.getElementById("cam-preview"),
  };

  // ---- 畫面切換 ----
  function render() {
    els.scanBtn.classList.toggle("hidden", state !== STATE.IDLE);
    els.scanning.classList.toggle("hidden", state !== STATE.SCANNING);
    els.playing.classList.toggle("hidden", state !== STATE.PLAYING);
  }

  function setState(next) {
    state = next;
    if (state === STATE.PLAYING) startStatusPolling();
    else stopStatusPolling();
    if (state === STATE.SCANNING) startPreview();
    else stopPreview();
    render();
  }

  // ---- 掃描中相機預覽（持續抓 /api/camera/preview.jpg）----
  var previewTimer = null;
  function startPreview() {
    stopPreview();
    els.camPreview.classList.remove("ready");
    // 載入成功才顯示，避免第一張影格還沒好時出現破圖
    els.camPreview.onload = function () { els.camPreview.classList.add("ready"); };
    els.camPreview.onerror = function () { /* 影格還沒好，下一輪再試 */ };
    previewTimer = setInterval(function () {
      els.camPreview.src = API + "/api/camera/preview.jpg?t=" + Date.now();
    }, 180);
  }
  function stopPreview() {
    if (previewTimer) { clearInterval(previewTimer); previewTimer = null; }
    els.camPreview.classList.remove("ready");
    els.camPreview.removeAttribute("src");
  }

  var toastTimer = null;
  function toast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      els.toast.classList.add("hidden");
    }, 2500);
  }

  // ---- API ----
  function post(path) {
    return fetch(API + path, { method: "POST" }).then(function (r) {
      return r.json();
    });
  }

  function postJson(path, body) {
    return fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (r) { return r.json(); });
  }

  // ---- 掃描 ----
  function startScan() {
    setState(STATE.SCANNING);
    post("/api/scan")
      .then(function (data) {
        if (data.status === "success") {
          els.title.textContent = data.title || "好聽的故事";
          setState(STATE.PLAYING);
        } else {
          setState(STATE.IDLE);
          toast(
            data.status === "timeout"
              ? "沒看到卡片，再試一次吧！"
              : data.message || "出了點問題，再試一次"
          );
        }
      })
      .catch(function () {
        setState(STATE.IDLE);
        toast("連不上播放器，請檢查後端");
      });
  }

  // ---- 播放控制 ----
  function control(action) {
    if (action === "stop") {
      setState(STATE.IDLE);
      els.title.textContent = "";
    }
    post("/api/control/" + action)
      .then(function (data) {
        if (action !== "stop" && data.status === "success" && data.title) {
          els.title.textContent = data.title;
        } else if (data.status === "error" && data.message) {
          toast(data.message);
        }
      })
      .catch(function () {
        toast("控制指令送不出去");
      });
  }

  // ---- 狀態輪詢：偵測「整份清單播完，後端自動回待機」 ----
  function startStatusPolling() {
    stopStatusPolling();
    statusTimer = setInterval(function () {
      fetch(API + "/api/status")
        .then(function (r) { return r.json(); })
        .then(function (s) {
          if (state !== STATE.PLAYING) return;
          if (s.idle) {
            setState(STATE.IDLE);
            els.title.textContent = "";
          } else if (s.title) {
            els.title.textContent = s.title; // 同步多首切換時的標題
          }
        })
        .catch(function () { /* 暫時連不上，下次再試 */ });
    }, 2000);
  }

  function stopStatusPolling() {
    if (statusTimer) {
      clearInterval(statusTimer);
      statusTimer = null;
    }
  }

  // ---- 音響設定面板 ----
  function openAudioModal() {
    els.audioModal.classList.remove("hidden");
    refreshDevices();
    refreshVolume();
  }
  function closeAudioModal() {
    els.audioModal.classList.add("hidden");
  }

  function refreshVolume() {
    fetch(API + "/api/status")
      .then(function (r) { return r.json(); })
      .then(function (s) {
        if (typeof s.volume === "number") {
          els.volumeValue.textContent = s.volume + "%";
        }
      })
      .catch(function () {});
  }

  function changeVolume(delta) {
    postJson("/api/volume", { delta: delta })
      .then(function (data) {
        if (data.status === "success") {
          els.volumeValue.textContent = data.volume + "%";
        }
      })
      .catch(function () { toast("音量調整失敗"); });
  }

  function refreshDevices() {
    els.audioList.innerHTML = '<div class="device-empty">載入中…</div>';
    fetch(API + "/api/audio/devices")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.available || !data.devices || data.devices.length === 0) {
          els.audioList.innerHTML =
            '<div class="device-empty">找不到喇叭。請確認 HomePod 已開啟且在同一網路。</div>';
          return;
        }
        els.audioList.innerHTML = "";
        data.devices.forEach(function (d) {
          var row = document.createElement("div");
          row.className = "device-row" + (d.is_default ? " active" : "");
          var dot = document.createElement("span");
          dot.className = "dot";
          var label = document.createElement("span");
          label.textContent = d.description;
          row.appendChild(dot);
          row.appendChild(label);
          if (d.airplay) {
            var tag = document.createElement("span");
            tag.className = "tag";
            tag.textContent = "AirPlay";
            row.appendChild(tag);
          }
          row.addEventListener("click", function () { selectDevice(d); });
          els.audioList.appendChild(row);
        });
      })
      .catch(function () {
        els.audioList.innerHTML =
          '<div class="device-empty">讀取喇叭清單失敗</div>';
      });
  }

  function selectDevice(d) {
    postJson("/api/audio/device", { name: d.name })
      .then(function (data) {
        if (data.status === "success") {
          toast("已連接 " + d.description);
          refreshDevices();
        } else {
          toast("切換失敗");
        }
      })
      .catch(function () { toast("切換失敗"); });
  }

  // ---- 事件綁定 ----
  els.scanBtn.addEventListener("click", startScan);
  els.audioFab.addEventListener("click", openAudioModal);
  els.audioClose.addEventListener("click", closeAudioModal);
  els.audioModal.addEventListener("click", function (e) {
    if (e.target === els.audioModal) closeAudioModal(); // 點背景關閉
  });
  Array.prototype.forEach.call(
    document.querySelectorAll(".vol-btn"),
    function (btn) {
      btn.addEventListener("click", function () {
        changeVolume(parseInt(btn.getAttribute("data-vol"), 10));
      });
    }
  );
  Array.prototype.forEach.call(
    document.querySelectorAll(".control-btn"),
    function (btn) {
      btn.addEventListener("click", function () {
        control(btn.getAttribute("data-action"));
      });
    }
  );

  render();
})();
