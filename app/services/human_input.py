"""真人操作模拟 — 键盘 + 鼠标"""
import random
import time
import logging
import pyautogui

logger = logging.getLogger("human_input")
pyautogui.FAILSAFE = False


def _jitter(base: float, pct: float = 0.3) -> float:
    """在 base 上下 pct 范围内随机抖动"""
    return base * (1 + random.uniform(-pct, pct))


def random_delay(base: float = 2.0, jitter_pct: float = 0.4) -> None:
    """随机延迟（模拟思考/阅读），基准 × 抖动"""
    time.sleep(max(0.3, _jitter(base, jitter_pct)))


def move_mouse() -> None:
    """将鼠标随机移到页面内某处（模拟真人浏览视线）"""
    try:
        w, h = pyautogui.size()
        pyautogui.moveTo(
            random.randint(w // 4, w * 3 // 4),
            random.randint(h // 4, h * 3 // 4),
            duration=random.uniform(0.2, 0.8),
        )
    except Exception:
        pass


# ── 导航 ────────────────────────────────────────


def _focus_address_bar() -> None:
    """切换到地址栏（随机用鼠标点击或键盘快捷键）"""
    if random.random() < 0.7:
        # 70% 用键盘 Ctrl+L
        pyautogui.hotkey("ctrl", "l")
    else:
        # 30% 用鼠标点（更随机的位置）
        pyautogui.click(x=random.randint(300, 800), y=random.randint(20, 60))
    random_delay(0.6, 0.5)  # 等焦点切换 + 确认地址栏已选中


def _type_url(url: str) -> None:
    """模拟真人打字：分段停顿 + 偶尔打错字"""
    segments = url.replace("https://", "").split("/")
    all_chars = list(url)

    i = 0
    while i < len(all_chars):
        # 确定当前打字速度（字符间隔）
        # 开头快，中间慢，结尾快
        progress = i / len(all_chars)
        if progress < 0.2 or progress > 0.8:
            char_delay = random.uniform(0.04, 0.10)  # 快
        else:
            char_delay = random.uniform(0.08, 0.18)  # 慢

        # 5-10% 概率打错字然后退格重打
        if random.random() < 0.07:
            wrong_char = random.choice("qwertyuiopasdfghjklzxcvbnm1234567890-._")
            pyautogui.write(wrong_char, interval=0.03)
            time.sleep(random.uniform(0.1, 0.3))
            pyautogui.press("backspace")
            time.sleep(random.uniform(0.05, 0.15))

        pyautogui.write(all_chars[i], interval=char_delay)

        # 在路径分隔符后短暂停顿（模拟看 URL 结构）
        if all_chars[i] == "/" and i > 10 and i < len(all_chars) - 1:
            time.sleep(random.uniform(0.2, 0.5))

        i += 1


def _confirm_navigation() -> None:
    """确认导航前停顿 + 回车"""
    # 打完字后看一眼再回车
    random_delay(0.7, 0.5)
    pyautogui.press("enter")


def navigate(url: str) -> None:
    """完整导航流程：思考 → 聚焦地址栏 → 打字 → 确认 → 回车"""
    # 1. 思考停顿（3-8 秒）
    random_delay(5.0, 0.5)
    move_mouse()

    # 2. 聚焦地址栏
    _focus_address_bar()

    # 3. 打字
    _type_url(url)

    # 4. 确认并回车
    _confirm_navigation()


# ── 滚动 ────────────────────────────────────────


def scroll() -> int:
    """随机滚动（滚轮或 PageDown，偶尔回滚）"""
    move_mouse()
    px = random.randint(300, 800)
    if random.random() < 0.2:  # 20% 概率回滚
        px = -random.randint(100, 250)
    if random.random() < 0.7:
        pyautogui.scroll(-abs(px))
    else:
        pyautogui.press("pagedown")
    return abs(px)


def wait_loaded() -> None:
    """等待页面加载 + 模拟阅读停顿"""
    random_delay(4.0, 0.4)
    move_mouse()
    random_delay(2.0, 0.5)


# ── 剪贴板读取（绕过 CDP） ─────────────────────

import pyperclip


def read_page_text() -> str:
    """通过 Ctrl+A → Ctrl+C 读取页面全文"""
    pyautogui.click(x=500, y=300)
    time.sleep(0.2)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.3)
    pyautogui.hotkey("ctrl", "c")
    time.sleep(0.5)
    try:
        return pyperclip.paste() or ""
    except Exception:
        return ""


def page_blocked(text: str) -> bool:
    blocked = ("未连接到服务器", "检查中", "Verify")
    return any(k in text for k in blocked)
