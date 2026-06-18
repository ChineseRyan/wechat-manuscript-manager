"""
鲁公公众号管理工具 - 桌面应用启动器
双击此文件即可打开原生窗口（pythonw.exe 无控制台）
"""
import logging
import sys
import threading
import time
import traceback
from pathlib import Path

# ── 全局异常捕获（崩溃时写入 crash.log）─────────────────────
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
_crash_log = BASE_DIR / "crash.log"


def _crash_handler(exc_type, exc_value, exc_tb):
    with open(_crash_log, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*60}\n")
        f.write(f"CRASH at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        traceback.print_exception(exc_type, exc_value, exc_tb, file=f)


sys.excepthook = _crash_handler

# ── 日志写入文件 ────────────────────────────────────────────
_log_path = BASE_DIR / "app.log"
logging.basicConfig(
    level=logging.WARNING,
    format="[%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.FileHandler(_log_path, encoding="utf-8")],
)

sys.path.insert(0, str(BASE_DIR))

import uvicorn
import webview

webview.settings["IGNORE_SSL_ERRORS"] = True

from app import app, config, find_available_port, is_port_available


def _run_server(port: int):
    """在后台线程运行 uvicorn"""
    cfg = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(cfg)
    server.run()


def _wait_ready(port: int, timeout: int = 15) -> bool:
    """轮询等待服务器就绪"""
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
            return True
        except Exception:
            time.sleep(0.1)
    return False


# ── 主入口 ──────────────────────────────────────────────────
if __name__ == "__main__":
    port = config.get("port", 8080)
    if not is_port_available(port):
        try:
            port = find_available_port(port + 1)
        except RuntimeError:
            sys.exit(1)

    server_thread = threading.Thread(target=_run_server, args=(port,), daemon=True)
    server_thread.start()

    if not _wait_ready(port):
        logging.error("Server failed to start on port %d", port)
        sys.exit(1)

    window = webview.create_window(
        "鲁公公众号管理工具",
        url=f"http://127.0.0.1:{port}",
        width=1280,
        height=820,
        min_size=(900, 600),
        text_select=True,
    )

    webview.start()
