#!./venv/Scripts/python
"""安全诊断工具 — AI 诊断时用这个，别直接开 Playwright 访问小红书

用法：
  python safe_diag.py check-qr          # 检查最近的 QR 截图状态
  python safe_diag.py check-sessions    # 查看最近的授权 session
  python safe_diag.py check-logs        # 查看最近的服务端日志
  python safe_diag.py check-all         # 以上全部
"""
import os, sys, struct
from pathlib import Path

STATES_DIR = Path("states")
LOG_FILE = "server.log"


def check_qr():
    """检查最近的 QR 截图，文件大小 = 渲染质量的代理指标"""
    qr_files = sorted(STATES_DIR.glob("*_qr.png"), key=os.path.getmtime, reverse=True)
    if not qr_files:
        print("❌ 没有找到 QR 截图文件")
        return

    print(f"最近的 QR 截图（取最近 5 个）:")
    print(f"{'文件名':<42} {'大小':>8} {'渲染判断':>10}")
    print("-" * 62)
    for f in qr_files[:5]:
        size = os.path.getsize(f)
        if size > 100_000:
            verdict = "✅ 正常"
        elif size > 30_000:
            verdict = "⚠️ 异常(小)"
        else:
            verdict = "❌ 黑屏"
        name = f.name[:40]
        print(f"{name:<42} {size:>8,} {verdict:>10}")


def check_sessions():
    """检查最近的 AuthSession 状态"""
    from app.database import SessionLocal
    from app.models import AuthSession

    db = SessionLocal()
    try:
        sessions = (
            db.query(AuthSession)
            .order_by(AuthSession.id.desc())
            .limit(5)
            .all()
        )
        if not sessions:
            print("❌ 数据库中没有 AuthSession")
            return

        print(f"最近的授权 session:")
        print(f"{'ID':<5} {'状态':<14} {'账号':<6} {'创建时间':<20}")
        print("-" * 50)
        for s in sessions:
            created = s.created_at.strftime("%m-%d %H:%M") if s.created_at else "-"
            acct = str(s.account_id or "-")
            status = s.status or "?"
            print(f"{s.id:<5} {status:<14} {acct:<6} {created:<20}")
    finally:
        db.close()


def check_logs():
    """查看 server.log 中最近的关键事件"""
    if not os.path.exists(LOG_FILE):
        print(f"❌ 日志文件不存在: {LOG_FILE}")
        return

    import subprocess
    result = subprocess.run(
        ["powershell", "-Command",
         "Select-String -Path server.log -Pattern 'auth_service|error|fail|timeout|300012' | Select-Object -Last 20"],
        capture_output=True, text=True, timeout=15
    )
    if result.stdout.strip():
        print("最近的 auth_service / error 日志:")
        print(result.stdout[-2000:])
    if result.stderr.strip():
        print(f"警告: {result.stderr.strip()}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check-all"

    if cmd == "check-qr":
        check_qr()
    elif cmd == "check-sessions":
        check_sessions()
    elif cmd == "check-logs":
        check_logs()
    elif cmd == "check-all":
        print("=" * 50)
        print("  QR 截图状态")
        print("=" * 50)
        check_qr()
        print()
        print("=" * 50)
        print("  授权 Session")
        print("=" * 50)
        check_sessions()
        print()
        print("=" * 50)
        print("  最近日志")
        print("=" * 50)
        check_logs()
    else:
        print(f"未知命令: {cmd}")
        print("可用命令: check-qr, check-sessions, check-logs, check-all")
        sys.exit(1)
