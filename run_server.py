#!./venv/Scripts/python
"""生产环境服务器启动入口 — 其他电脑通过 http://本机IP:8000 访问"""
import sys
import io
import socket
import logging
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ── 获取本机局域网 IP ──────────────────────────────────
def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    import uvicorn
    from app.config import PORT, HOST

    lan_ip = _get_lan_ip()

    print("=" * 56)
    print("  小红书授权分析系统 — 生产服务器")
    print("=" * 56)
    print(f"  本机访问:    http://localhost:{PORT}")
    if lan_ip != "127.0.0.1":
        print(f"  局域网访问:  http://{lan_ip}:{PORT}")
        print(f"  其他电脑浏览器打开上面地址即可使用")
    print(f"  停止服务:    Ctrl + C")
    print("=" * 56)
    print()

    # 配置 uvicorn 日志
    log_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": "%(asctime)s [%(name)s] %(levelname)s: %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
            "access": {
                "format": "%(asctime)s %(client_addr)s - \"%(request_line)s\" %(status_code)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "stream": "ext://sys.stdout",
            },
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "formatter": "default",
                "filename": "server.log",
                "maxBytes": 10 * 1024 * 1024,  # 10 MB
                "backupCount": 3,
                "encoding": "utf-8",
            },
        },
        "loggers": {
            "uvicorn": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
            "uvicorn.access": {"handlers": ["file"], "level": "INFO", "propagate": False},
            "collector": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
            "collector_utils": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
        },
        "root": {"handlers": ["console", "file"], "level": "INFO"},
    }

    uvicorn.run(
        "app.main:app",
        host=HOST,       # 0.0.0.0 — 监听所有网络接口
        port=PORT,       # 8000
        workers=1,       # Playwright 需要单进程
        log_config=log_config,
        reload=False,    # 生产环境关闭热重载
    )
