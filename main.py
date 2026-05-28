#! /usr/bin/env python
# -*- coding: utf-8 -*-
"""
小红书达人数据采集工具

============================================
  首次使用
============================================
  1. 双击 setup.bat     — 自动安装依赖和浏览器
  2. 运行: run login     — 打开浏览器，用小红书 App 扫码登录
  3. 运行: run profile <小红书号>  — 采集单个用户数据

============================================
  命令说明
============================================
  login                         扫码登录（首次或登录过期时使用）
  profile <小红书号>             采集单个达人的资料 + 笔记列表
  batch <文件名.txt>             批量采集（文件每行一个小红书号）
  batch <号1> <号2> ...          批量采集（直接传多个号）

  选项:
    --headless  无头模式，不显示浏览器窗口

============================================
  示例
============================================
  run login
  run profile 3856837639
  run profile 3856837639 --headless
  run batch users.txt
  run batch 3856837639 563172016

============================================
  输出
============================================
  数据保存在 output/ 目录下:
    profile_时间.json     — 单用户完整数据
    profiles_时间.csv     — 批量用户汇总表
    notes_时间.csv        — 批量笔记汇总表
"""
import sys
import io
import os

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def _check_deps():
    """检查依赖是否安装，未安装时给出友好提示"""
    if not os.path.exists("venv"):
        print("=" * 50)
        print("  请先运行 setup.bat 安装依赖")
        print("=" * 50)
        sys.exit(1)


def _get_modules():
    """延迟导入模块，未安装时给出友好提示"""
    try:
        import config
        from xhs_client import XiaoHongShuClient
        from xhs_profile import ProfileExtractor
        from xhs_export import print_report, export_json
        from batch_runner import BatchRunner
        return config, XiaoHongShuClient, ProfileExtractor, print_report, export_json, BatchRunner
    except ModuleNotFoundError as e:
        print(f"[错误] 缺少依赖: {e.name}")
        print("请运行 setup.bat 安装依赖")
        sys.exit(1)


def cmd_login():
    _check_deps()
    config, XiaoHongShuClient, *_ = _get_modules()
    print("=" * 50)
    print("  打开浏览器后，用小红书 App 扫描二维码登录")
    print("=" * 50)
    client = XiaoHongShuClient(headless=False).start()
    client.ensure_login()
    client.save_state()
    client.close()
    print("登录完成，现在可以使用 profile / batch 命令了")


def cmd_profile(user_id: str, headless=True):
    _check_deps()
    config, XiaoHongShuClient, ProfileExtractor, print_report, export_json, _ = _get_modules()
    client = XiaoHongShuClient(headless=headless).start()
    if not client.ensure_login():
        client.close()
        return
    extractor = ProfileExtractor()
    extractor.set_page(client.page)
    try:
        data = extractor.extract_all(user_id)
        print_report(data)
        export_json(data)
    except Exception as e:
        print(f"[ERROR] {e}")
    client.close()


def cmd_batch(items: list[str], headless=True):
    _check_deps()
    *_, BatchRunner = _get_modules()
    if len(items) == 1 and items[0].endswith(".txt"):
        BatchRunner(headless=headless).run_from_file(items[0])
    else:
        BatchRunner(headless=headless).run(items)


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return

    headless = "--headless" in args
    args = [a for a in args if not a.startswith("--")]

    cmd = args[0] if args else ""

    if cmd == "login":
        cmd_login()
    elif cmd == "profile" and len(args) >= 2:
        cmd_profile(args[1], headless=headless)
    elif cmd == "batch" and len(args) >= 2:
        cmd_batch(args[1:], headless=headless)
    else:
        print(f"未知命令: {cmd}")
        print(__doc__)


if __name__ == "__main__":
    main()
