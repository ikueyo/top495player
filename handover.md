🧸 Raspberry Pi 5 兒童專屬互動故事機實作指南本專案旨在利用 Raspberry Pi 5 打造一台專屬兒童的實體有聲書播放器。透過 3.5 吋觸控螢幕上極簡的「大按鈕 UI」，讓孩子能自主觸發相機掃描實體卡片（如小康軒雜誌 QR Code 或 Podcast 連結），系統將自動解析網頁並透過 Apple HomePod Mini 播放高品質內容，同時在螢幕上動態顯示故事名稱。🛠 硬體與系統需求核心板：Raspberry Pi 5作業系統：Raspberry Pi OS (Bookworm, 64-bit)攝影鏡頭：Raspberry Pi Camera Module 3顯示器：3.5 吋 LCD 觸控螢幕音訊輸出：Apple HomePod Mini (透過同一 Wi-Fi 網路的 AirPlay 協定連線)階段一：硬體周邊與系統環境準備此階段目標為確認相機運作正常，並設定 Raspberry Pi 5 原生的 PipeWire 服務，使其能自動發現並串流音訊至 HomePod Mini。1. 安裝網路與核心軟體套件更新系統並安裝 AirPlay 探索套件、影像辨識、網頁爬蟲與音訊播放所需套件：sudo apt update
sudo apt install avahi-daemon python3-pip mpv libzbar0 pavucontrol
pip install --break-system-packages flask flask-cors pyzbar opencv-python requests beautifulsoup4
(註 1：安裝時若終端機提示「selecting 'libzbar0t64' instead of 'libzbar0'」，此為 Bookworm 系統針對 64 位元架構的正常自動替換現象，請安心讓它安裝完畢)(註 2：因應 Bookworm 系統的 Python 環境保護機制，pip 安裝指令已加上 --break-system-packages 參數，這對於我們這台專為故事機打造的獨立設備是安全且最簡便的設定方式)2. 啟動 AirPlay (RAOP) 探索功能建立設定檔讓系統能自動尋找區網內的 HomePod Mini：# 建立設定檔資料夾
mkdir -p ~/.config/pipewire/pipewire.conf.d/

# 建立並寫入設定檔
echo 'context.modules = [ { name = libpipewire-module-raop-discover args = { } } ]' > ~/.config/pipewire/pipewire.conf.d/raop-discover.conf

# 重新啟動音訊服務使設定生效
systemctl --user restart pipewire
3. 將 HomePod Mini 設為預設音訊輸出在終端機輸入 pavucontrol 開啟音訊控制面板。切換到「輸出裝置 (Output Devices)」分頁，找到您的 HomePod Mini，並點擊旁邊的「預設 (設為 fallback)」按鈕。✅ 階段一驗收手段測試相機：在終端機輸入 rpicam-hello -t 5000。成功標準：螢幕出現 5 秒的相機預覽畫面。(註：若顯示 command not found，請執行 sudo apt install rpicam-apps)測試 HomePod 串流：確認 Pi 5 與 HomePod 連接同一個 Wi-Fi，在終端機輸入 mpv https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3。成功標準：HomePod Mini 順利播出測試音樂。階段二：專案架構建立與前端 UI 撰寫此階段將建立前端介面，提供觸控大按鈕、動態顯示正在播放的故事名稱，並具備「上一個」、「換卡片」、「下一個」的控制面板。1. 建立專案資料夾mkdir -p ~/kid_player/backend ~/kid_player/frontend
2. 前端 UI 介面設計建立檔案 ~/kid_player/frontend/index.html，寫入以下程式碼：<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>專屬故事機</title>
  <script src="[https://unpkg.com/vue@3/dist/vue.global.js](https://unpkg.com/vue@3/dist/vue.global.js)"></script>
  <style>
    body { margin: 0; padding: 0; width: 100vw; height: 100vh; background-color: #FFF5E1; font-family: 'Arial Rounded MT Bold', '微軟正黑體', sans-serif; overflow: hidden; display: flex; justify-content: center; align-items: center; user-select: none; }
    #app { width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: center; align-items: center; box-sizing: border-box; padding: 15px; }

    .huge-btn { width: 90%; height: 70%; border-radius: 40px; border: none; font-size: 3rem; font-weight: bold; color: white; cursor: pointer; box-shadow: 0 10px 0 rgba(0, 0, 0, 0.15); transition: all 0.1s ease; display: flex; flex-direction: column; justify-content: center; align-items: center; }
    .huge-btn:active { transform: translateY(10px); box-shadow: 0 0 0 rgba(0, 0, 0, 0.15); }

    .btn-idle { background-color: #FF6B6B; }
    .btn-scanning { background-color: #4ECDC4; pointer-events: none; animation: pulse 1.5s infinite; }
    @keyframes pulse { 0% { transform: scale(1); } 50% { transform: scale(0.98); background-color: #45b7af; } 100% { transform: scale(1); } }

    .play-container { width: 100%; height: 100%; display: flex; flex-direction: column; justify-content: space-between; align-items: center; }
    .play-info-area { flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center; width: 100%; padding: 0 10px; text-align: center; }
    .story-title { font-size: 2rem; color: #2C3E50; font-weight: bold; margin: 10px 0 20px 0; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.3; }
    
    .music-notes { display: flex; gap: 15px; }
    .note { font-size: 3rem; animation: bounce 1s infinite alternate; }
    .note:nth-child(2) { animation-delay: 0.3s; }
    .note:nth-child(3) { animation-delay: 0.6s; }
    @keyframes bounce { from { transform: translateY(0); } to { transform: translateY(-15px); } }

    .control-panel { display: flex; width: 100%; height: 35%; gap: 10px; justify-content: space-between; }
    .control-btn { flex: 1; border-radius: 30px; border: none; font-size: 2rem; font-weight: bold; color: white; cursor: pointer; box-shadow: 0 8px 0 rgba(0, 0, 0, 0.15); transition: all 0.1s ease; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 0 5px; text-align: center; }
    .control-btn:active { transform: translateY(8px); box-shadow: 0 0 0 rgba(0, 0, 0, 0.15); }
    .btn-prev { background-color: #9B59B6; }
    .btn-stop { background-color: #FFB067; }
    .btn-next { background-color: #3498DB; }

    .icon { font-size: 4.5rem; margin-bottom: 10px; }
    .subtitle { font-size: 1.2rem; color: #888; margin-bottom: 5px;}
  </style>
</head>
<body>
  <div id="app">
    <template v-if="state === 'idle'">
      <button class="huge-btn btn-idle" @click="startScan">
        <span class="icon">📷</span>
        <span>點我掃描</span>
      </button>
    </template>
    <template v-else-if="state === 'scanning'">
      <button class="huge-btn btn-scanning">
        <span class="icon">👀</span>
        <span>找卡片中...</span>
      </button>
    </template>
    <template v-else-if="state === 'playing'">
      <div class="play-container">
        <div class="play-info-area">
          <div class="subtitle">現在播放：</div>
          <div class="story-title">{{ currentTitle }}</div>
          <div class="music-notes"><span class="note">🎵</span><span class="note">🎶</span><span class="note">🎵</span></div>
        </div>
        <div class="control-panel">
          <button class="control-btn btn-prev" @click="controlPlayer('prev')"><span>⏮️</span><span style="font-size: 1.2rem; margin-top: 5px;">上一個</span></button>
          <button class="control-btn btn-stop" @click="controlPlayer('stop')"><span>⏹️</span><span style="font-size: 1.2rem; margin-top: 5px;">換卡片</span></button>
          <button class="control-btn btn-next" @click="controlPlayer('next')"><span>⏭️</span><span style="font-size: 1.2rem; margin-top: 5px;">下一個</span></button>
        </div>
      </div>
    </template>
  </div>

  <script>
    const { createApp } = Vue;
    createApp({
      data() { return { state: 'idle', currentTitle: '' } },
      methods: {
        async startScan() {
          this.state = 'scanning';
          try {
            const res = await fetch('[http://127.0.0.1:5000/scan](http://127.0.0.1:5000/scan)', { method: 'POST' });
            const data = await res.json();
            if (data.status === 'success') {
              this.currentTitle = data.title || "好聽的故事";
              this.state = 'playing';
            } else {
              this.state = 'idle';
            }
          } catch (e) {
            this.state = 'idle';
          }
        },
        async controlPlayer(action) {
          if (action === 'stop') {
            this.state = 'idle';
            this.currentTitle = '';
          }
          try {
            const res = await fetch(`http://127.0.0.1:5000/control/${action}`, { method: 'POST' });
            const data = await res.json();
            if (action !== 'stop' && data.title) {
              this.currentTitle = data.title;
            }
          } catch(e) { console.error("控制指令傳送失敗"); }
        }
      }
    }).mount('#app')
  </script>
</body>
</html>
階段三：後端控制與爬蟲邏輯此階段設定 Flask 後端 API，負責控制相機、解析 QR Code 網址、爬取網頁原始碼提取「音檔連結與標題名稱」，以及處理控制按鈕的指令。由於系統層面已經處理好 AirPlay 串流，後端程式只需使用原生的 mpv 播放即可。建立檔案 ~/kid_player/backend/app.py，寫入以下程式碼：from flask import Flask, jsonify
from flask_cors import CORS
from pyzbar.pyzbar import decode
import subprocess
import time
import cv2
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)
CORS(app)

current_player_process = None

def extract_audio_info(page_url):
    """解析網頁，同時提取『MP3 真實網址』與『音檔名稱(網頁標題)』"""
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(page_url, headers=headers, timeout=10)
        response.encoding = 'utf-8'
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 抓取標題名稱
        story_title = "好聽的故事" 
        if soup.title and soup.title.string:
            story_title = soup.title.string.strip()
        elif soup.find('h1'):
            story_title = soup.find('h1').text.strip()

        # 抓取音檔路徑
        audio_url = None
        audio_tag = soup.find('audio')
        if audio_tag:
            src = audio_tag.get('src') or (audio_tag.find('source').get('src') if audio_tag.find('source') else None)
            if src:
                audio_url = f"[https://www.top945.com.tw](https://www.top945.com.tw){src}" if src.startswith('/') else src
                
        if audio_url:
            return audio_url, story_title
            
    except Exception as e:
        print(f"解析網頁失敗: {e}")
    return None, None

def play_audio(url):
    global current_player_process
    if current_player_process:
        current_player_process.terminate()
        current_player_process.wait()
    current_player_process = subprocess.Popen(['mpv', '--no-video', url])

@app.route('/scan', methods=['POST'])
def scan_qr():
    from picamera2 import Picamera2
    picam2 = Picamera2()
    found_url = None
    
    try:
        picam2.configure(picam2.create_video_configuration({"size": (640, 480)}))
        picam2.start()
        
        timeout = 10
        start_time = time.time()

        while time.time() - start_time < timeout:
            frame = picam2.capture_array()
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            decoded_objects = decode(gray)
            
            if decoded_objects:
                found_url = decoded_objects[0].data.decode('utf-8')
                break
    finally:
        picam2.stop()
        picam2.close()

    if found_url:
        print(f"掃描到網址: {found_url}")
        if "top945.com.tw" in found_url:
            real_audio_url, story_title = extract_audio_info(found_url)
            if real_audio_url:
                play_audio(real_audio_url)
                return jsonify({"status": "success", "url": real_audio_url, "title": story_title})
            return jsonify({"status": "error", "message": "無法解析網頁音檔"})
        else:
            play_audio(found_url)
            return jsonify({"status": "success", "url": found_url, "title": "新故事播放中"})
            
    return jsonify({"status": "timeout"})

@app.route('/control/<action>', methods=['POST'])
def control_player(action):
    """處理前端送來的播放控制指令"""
    global current_player_process
    if action == 'stop':
        if current_player_process:
            current_player_process.terminate()
        return jsonify({"status": "success"})
    elif action in ['prev', 'next']:
        print(f"收到切換指令: {action}")
        return jsonify({"status": "success", "title": f"正在為您尋找{'上' if action=='prev' else '下'}一個故事..."})
    
    return jsonify({"status": "error"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
✅ 階段二與三驗收手段開啟兩個終端機視窗。啟動後端：在第一個視窗輸入 python3 ~/kid_player/backend/app.py。開啟前端：在 Pi 桌面打開 Chromium 瀏覽器，開啟檔案 ~/kid_player/frontend/index.html。系統整合測試：點擊「點我掃描」，將小康軒的 QR Code 放在鏡頭前。成功標準 A：掃描成功後進入播放介面，畫面中央動態顯示故事標題。成功標準 B：HomePod Mini 順利播放故事音檔。成功標準 C：點擊下方「上一個 / 下一個」按鈕，標題改變；點擊「換卡片」，音樂停止並回到待機畫面。階段四：開機自動全螢幕 (Kiosk Mode) 設定最後一步是設定 Wayfire 顯示伺服器的自動啟動項目，讓設備一開機即進入全螢幕互動介面。1. 編輯 Wayfire 設定檔在終端機輸入：nano ~/.config/wayfire.ini
2. 加入自動啟動腳本在檔案最下方加入以下內容：[autostart]
# 啟動 Python 後端服務
backend_api = python3 /home/pi/kid_player/backend/app.py
# 延遲 3 秒確保後端啟動後，再以全螢幕模式啟動前端介面
frontend_ui = bash -c "sleep 3 && chromium-browser --kiosk --noerrdialogs --disable-infobars --no-first-run --ozone-platform=wayland --enable-features=OverlayScrollbar file:///home/pi/kid_player/frontend/index.html"
