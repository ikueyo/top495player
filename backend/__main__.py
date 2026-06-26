"""讓 `python3 -m backend` 直接啟動後端。"""
from .app import app, config, log, scanner

if __name__ == "__main__":
    log.info("KidPlayer 後端啟動於 %s:%s（相機=%s）",
             config.HOST, config.PORT, scanner.available)
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, threaded=True)
