#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大肥鱼钱包 —— WorkBuddy 积分桌面挂件

形象素材：assets/ 下的鲸鱼娘整图（DSniang02.png）、头像（DSniang1.png）与音效（Ya1/Ya2.mp3）。
功能：
  · 60 秒自动刷新，点一下大肥鱼手动刷新，余额变化时数字滚动
  · 按下 Q 弹挤压、松开回弹
  · 点击泡泡按洗牌袋随机不重复；空闲一会儿会自己说话
  · 余额上涨（充值）会单独冒泡提示，不会冲掉今日已用
  · 双击收起 / 展开文字泡（收起为小头像）
  · 透明像素点击穿透；停靠在 WorkBuddy 窗口右下角（输入框上方、滚动条左侧），不挡发送/停止等按钮
  · 跟随 WorkBuddy 移动、最小化时隐藏、窗口关闭后自行退出；由 watchdog.py 随 WorkBuddy 启停
  · 右键菜单：刷新 / 明细 / 音效 / 空闲说话 / 随 WorkBuddy 自动启停 / 退出
部署：用任意 Python 运行 scripts/deploy.py 即可一键部署（详见 SKILL.md）。
数据来源：credit-usage-query 技能（WorkBuddy 本地 WBIPC 通道，只读）。
"""
import os
import sys
import json
import time
import random
import base64
import socket
import queue
import ctypes
import datetime
from ctypes import wintypes as wt
import threading
import subprocess
import importlib.util
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk, ImageChops
    import tkinter as tk
except Exception as _imp_err:  # 例如 WorkBuddy 自带 Python 缺 tkinter
    sys.stderr.write("[wallet] 当前 Python 缺少 tkinter/PIL：%s\n" % _imp_err)
    raise SystemExit(2)

BASE = Path(__file__).resolve().parent.parent          # 技能根目录
ASSETS = BASE / "assets"
_ASSET_NAMES = ("DSniang02.png", "DSniang1.png", "Ya1.mp3", "Ya2.mp3")


def _runtime_assets():
    """技能包里的素材以 base64 文本（*.b64）存放（市场上传禁止二进制文件）。
    运行时还原到 %LOCALAPPDATA%\\WorkBuddyWhaleWallet\\assets 缓存目录；
    若技能目录下已有二进制素材（本地开发），直接使用。
    """
    if all((ASSETS / n).exists() for n in _ASSET_NAMES):
        return ASSETS
    cache = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "WorkBuddyWhaleWallet" / "assets"
    try:
        cache.mkdir(parents=True, exist_ok=True)
        for name in _ASSET_NAMES:
            dst = cache / name
            src = ASSETS / (name + ".b64")
            if src.exists() and (not dst.exists() or dst.stat().st_size == 0):
                dst.write_bytes(base64.b64decode(src.read_text(encoding="ascii")))
    except Exception as ex:
        sys.stderr.write("[wallet] 还原素材失败：%s\n" % ex)
    if all((cache / n).exists() for n in _ASSET_NAMES):
        return cache
    return ASSETS


ASSETS = _runtime_assets()
STATE_FILE = BASE / "wallet-state.json"
CREDIT_SCRIPT = Path.home() / ".workbuddy" / "skills" / "credit-usage-query" / "scripts" / "wb_credit.py"

BASE_SIZE = 360                 # 绘制基准尺寸（气泡坐标都按这个空间来）
SIZE_DIP = 180                  # 窗口逻辑尺寸（DIP），150% 屏上即 270px，200% 屏上即 360px
MINI_DIP = 46                   # 收起（关闭文字泡）后小图标的逻辑尺寸（DIP）
DOUBLE_SKIP_SEC = 0.35          # 双击第二下后忽略后续单击判定的窗口（秒）
W = H = BASE_SIZE               # 实际窗口尺寸（启动时按 DPI 重算）
S = 2.0                         # 系统缩放比（启动时重算）
KEY = "#ff00fe"                 # 透明色键
REFRESH_SEC = 60                # 自动刷新间隔（秒）
SINGLETON_PORT = 8651
VBS_NAME = "WorkBuddyWhaleWallet.vbs"
OWNER_TITLE = "WorkBuddy"       # 绑定的主窗口标题关键字

# 停靠位置（相对 WorkBuddy 主窗口，单位 DIP）
DOCK_RIGHT_DIP = 20            # 距窗口右边：刚好让开右侧滚动条
DOCK_BOTTOM_DIP = 145          # 距窗口底边：让开底部输入框与发送/停止按钮
DOCK_LEFT_DIP = 8
DOCK_TOP_DIP = 8

ROLL_SEC = 0.55                 # 数字滚动时长
QUIP_SEC = 3.6                  # 俏皮话停留秒数
IDLE_SAY_AFTER = 150            # 安静多久后开始自己说话（秒）
IDLE_SAY_EVERY = 240            # 自说自话间隔（秒）
WB_GONE_QUIT_SEC = 10.0         # WorkBuddy 窗口消失多久后挂件自行退出

# 气泡内可写字区域（按 1026→360 缩放后量得）
BUBBLE_CX, BUBBLE_CY = 158, 99
QUIP_CY = 88                    # 俏皮话（单/双行）在气泡内的视觉中心，比五行明细略靠上
BUBBLE_MAXW = 228

# 页面路由监听：WorkBuddy 每次切换页面都会改写 ~/.workbuddy/<uid>/startup-route.json
# （{"path":"/conversation/<sid>"}、"/experts"、"/skills" …）。
# 只在 /conversation 页面显示完整大肥鱼，其他页面自动收成小图标。
ROUTE_POLL_MS = 600
CONVERSATION_PREFIX = "/conversation"

NAVY = (28, 44, 98, 255)
BLUE = (58, 98, 196, 255)
ORANGE = (214, 104, 42, 255)
GRAY = (124, 136, 170, 255)

QUIPS = [
    "大肥鱼帮你盯着钱包呢～",
    "点我一下，摸摸头～",
    "余额还在，放心用吧！",
    "省着点花，大肥鱼心疼～",
    "今天的积分也记好啦～",
    "别慌，钱包还鼓着呢！",
]
IDLE_LINES = [
    "发什么呆呢～",
    "大肥鱼在陪你哦～",
    "要不要歇一会儿？",
    "钱包我盯着呢，放心～",
    "摸摸鱼，继续加油～",
]

# ---------------------------------------------------------------- 资源与字体
_font_cache = {}
DEBUG = bool(os.environ.get("WALLET_DEBUG"))


def _dlog(msg):
    if not DEBUG:
        return
    try:
        with open(str(BASE / "wallet-debug.log"), "a", encoding="utf-8") as fh:
            fh.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


def _font(bold, px):
    key = (bold, px)
    f = _font_cache.get(key)
    if f is None:
        path = "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"
        try:
            f = ImageFont.truetype(path, px)
        except Exception:
            f = ImageFont.load_default()
        _font_cache[key] = f
    return f


def _base_art():
    """大肥鱼原图，缩放到基准绘制尺寸（RGBA，透明背景）。"""
    im = Image.open(ASSETS / "DSniang02.png").convert("RGBA")
    return im.resize((BASE_SIZE, BASE_SIZE), Image.LANCZOS)


def _hex_rgba(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


# ---------------------------------------------------------------- Win32 窗口跟随
user32 = ctypes.WinDLL("user32", use_last_error=True)
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.restype = wt.BOOL
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_void_p]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p

GWL_STYLE = -16
GWL_EXSTYLE = -20
GWLP_HWNDPARENT = -8
WS_CHILD = 0x40000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000


def sc(v):
    """DIP -> 物理像素"""
    return int(round(v * S))


def find_wb():
    """找 WorkBuddy 主窗口：标题含 WorkBuddy 的 Chrome_WidgetWin 顶层窗口。
    Electron 同一进程里有多个同标题窗口（一个在另一个后面），EnumWindows 是 Z 序，
    取最靠前的可见非最小化窗口；全部最小化时退回取最大的那个（用于判断"最小化了"而非"退出了"）。"""
    best = [0]                 # 第一个可见且非最小化的
    iconic_best = [0, -1]

    def cb(h, l):
        if best[0]:
            return False
        n = user32.GetWindowTextLengthW(h)
        if n <= 0:
            return True
        b = ctypes.create_unicode_buffer(n + 2)
        user32.GetWindowTextW(h, b, n + 1)
        title = b.value.strip().lower()
        if OWNER_TITLE.strip().lower() not in title:
            return True
        if "edge" in title:          # 浏览器标签页标题里带 WorkBuddy 的不算
            return True
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, cls, 256)
        if "Chrome_WidgetWin" not in cls.value and "HwndWrapper" not in cls.value:
            return True
        r = wt.RECT()
        if not user32.GetWindowRect(h, ctypes.byref(r)):
            return True
        area = (r.right - r.left) * (r.bottom - r.top)
        if area <= 0:
            return True
        if user32.IsWindowVisible(h) and not user32.IsIconic(h):
            best[0] = h
        elif area > iconic_best[1]:
            iconic_best[0], iconic_best[1] = h, area
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        pass
    return best[0] or iconic_best[0]


def _toplevel_hwnd(root):
    """Tk 的 winfo_id 往往是内部子窗口，真正的顶层窗口是它的父窗口。"""
    wid = root.winfo_id()
    try:
        parent = user32.GetParent(wid)
        if parent:
            style = user32.GetWindowLongW(parent, GWL_STYLE) & 0xFFFFFFFF
            if not (style & WS_CHILD):
                return parent
        # 没有父窗口时，自身就是顶层
        style = user32.GetWindowLongW(wid, GWL_STYLE) & 0xFFFFFFFF
        if style & WS_CHILD:
            return parent or wid
    except Exception:
        pass
    return wid


def _bind_owner(root, wb):
    """设为 WorkBuddy 的附属窗口：始终压在它上面、随它最小化、被其它应用盖住时一起被盖住。
    返回实际绑定的 Tk 顶层句柄。"""
    hwnd = _toplevel_hwnd(root)
    try:
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
        ex = (ex | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ctypes.c_void_p(ex))
        user32.SetWindowLongPtrW(hwnd, GWLP_HWNDPARENT, ctypes.c_void_p(wb))
    except Exception:
        pass
    return hwnd


def _dock_pos(wb, w=None, h=None):
    """计算挂件窗口左上角坐标：贴 WorkBuddy 窗口右下角、输入框上方、滚动条左侧。"""
    w = W if w is None else w
    h = H if h is None else h
    r = wt.RECT()
    if not user32.GetWindowRect(wb, ctypes.byref(r)):
        return None
    x = r.right - w - sc(DOCK_RIGHT_DIP)
    y = r.bottom - h - sc(DOCK_BOTTOM_DIP)
    min_x = r.left + sc(DOCK_LEFT_DIP)
    min_y = r.top + sc(DOCK_TOP_DIP)
    if x < min_x:
        x = min_x
    if y < min_y:
        y = min_y
    return x, y


# ---------------------------------------------------------------- 音效（MCI）
_sound_lock = threading.Lock()


def play_sound(path):
    """用 Windows MCI 异步播放短音效（不阻塞界面）。"""
    try:
        path = str(path)
        if not os.path.exists(path):
            return
        mci = ctypes.windll.winmm.mciSendStringW
        alias = "wbw%d" % (int(time.time() * 1000) % 100000000)

        def _run(cmd):
            buf = ctypes.create_unicode_buffer(256)
            return mci(cmd, buf, 256, None)

        def go():
            with _sound_lock:
                try:
                    if _run('open "%s" type mpegvideo alias %s' % (path, alias)) == 0:
                        _run("play %s" % alias)
                        time.sleep(0.9)
                        _run("close %s" % alias)
                except Exception:
                    pass

        threading.Thread(target=go, daemon=True).start()
    except Exception:
        pass


# ---------------------------------------------------------------- 取数
def fetch_credit():
    """通过 credit-usage-query 的 WBIPC 通道取余额 / 今日消耗 / 到期信息。"""
    if not CREDIT_SCRIPT.exists():
        raise RuntimeError("缺少 credit-usage-query 技能")
    spec = importlib.util.spec_from_file_location("wb_credit", str(CREDIT_SCRIPT))
    wc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wc)

    pipe, ch = wc.connect()
    try:
        data = wc.business_data(wc.fetch(pipe, ch, 2, wc.SUMMARY_PATH, {}))
        pkgs = data.get("Packages") or []
        remain = sum(wc.count(p.get("CycleRemainCapacity")) for p in pkgs)
        total = sum(wc.count(p.get("CycleTotalCapacity")) for p in pkgs)
        used = sum(wc.count(p.get("CycleUsedCapacity")) for p in pkgs)
        today = datetime.datetime.now(wc.BEIJING_TZ).strftime("%Y-%m-%d")
        rows, _ = wc.fetch_request_rows(pipe, ch, today)
        today_credit = sum(wc.count(r.get("credit")) for r in rows)
        expiry = None
        try:
            exp = wc.package_expiries(pipe, ch, pkgs)
            if exp:
                credit, ms = exp[0]
                expiry = (wc.fmt_date(ms), credit)
        except Exception:
            pass
        return {
            "ok": True,
            "remain": remain,
            "total": total,
            "used": used,
            "today": today_credit,
            "plan": data.get("SubscriptionPackageName") or "",
            "expiry": expiry,
            "ts": time.time(),
        }
    finally:
        try:
            pipe.close()
        except Exception:
            pass


# ---------------------------------------------------------------- 绘制
def _center_text(draw, lines, cx=BUBBLE_CX, cy=BUBBLE_CY, maxw=BUBBLE_MAXW):
    """在气泡内垂直居中绘制多行文本。
    lines: [(text, font_px, bold, color, gap_after)]
    """
    items = []
    total_h = 0
    for text, px, bold, color, gap in lines:
        f = _font(bold, px)
        bb = draw.textbbox((0, 0), text, font=f)
        tw, th, oy = bb[2] - bb[0], bb[3] - bb[1], bb[1]
        while tw > maxw and px > 8:
            px -= 1
            f = _font(bold, px)
            bb = draw.textbbox((0, 0), text, font=f)
            tw, th, oy = bb[2] - bb[0], bb[3] - bb[1], bb[1]
        items.append((text, f, tw, th, oy, bb[0], color, gap))
        total_h += th + gap
    if items:
        total_h -= items[-1][7]
    y = cy - total_h / 2.0
    for text, f, tw, th, oy, ox, color, gap in items:
        # 减去字形左侧 bearing（bb[0]），按墨迹真实边界居中
        draw.text((cx - tw / 2.0 - ox, y - oy), text, font=f, fill=color)
        y += th + gap


def _wrap_text(text, draw, px=17, bold=True, maxw=BUBBLE_MAXW - 6):
    f = _font(bold, px)
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        trial = cur + ch
        bb = draw.textbbox((0, 0), trial, font=f)
        if bb[2] - bb[0] > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def _fmt(v):
    return "{:,.2f}".format(v)


class Renderer:
    def __init__(self):
        self.base = _base_art()
        self._art_cache_key = None
        self._art_cache = None
        self._mini_key = None
        self._mini_photo = None

    def mini_photo(self, w, h):
        """收起状态的小图标：DSniang1.png 圆角头像，双击可展开。"""
        key = (w, h)
        if key == self._mini_key and self._mini_photo is not None:
            return self._mini_photo
        im = Image.open(ASSETS / "DSniang1.png").convert("RGBA")
        side = min(im.width, im.height)
        l = (im.width - side) // 2
        t = (im.height - side) // 2
        im = im.crop((l, t, l + side, t + side)).resize((w, h), Image.LANCZOS)
        ss = 4
        mask = Image.new("L", (w * ss, h * ss), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, w * ss - 1, h * ss - 1], radius=int(w * ss * 0.26), fill=255)
        mask = mask.resize((w, h), Image.LANCZOS)
        # 保留原图自带的透明通道（抠掉背景），圆角只作为额外裁剪，不能覆盖原 alpha
        im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
        alpha = im.getchannel("A")
        m = alpha.point(lambda v: 255 if v >= 56 else 0)
        flat = Image.composite(im.convert("RGB"), Image.new("RGB", (w, h), _hex_rgba(KEY)[:3]), m)
        self._mini_photo = ImageTk.PhotoImage(flat)
        self._mini_key = key
        return self._mini_photo

    def build_lines(self, app):
        d = app.data
        now_txt = time.strftime("%H:%M")

        # 俏皮话 / 系统提示优先显示在气泡里
        if app.quip_text and time.time() < app.quip_until:
            tmp = Image.new("RGBA", (10, 10))
            wraps = _wrap_text(app.quip_text, ImageDraw.Draw(tmp), px=20)
            return [(ln, 20, True, NAVY, 5) for ln in wraps]

        if not d:
            if app.error:
                return [
                    ("大肥鱼找不到钱包", 16, True, NAVY, 5),
                    ("WorkBuddy 没开或未登录", 12, False, GRAY, 4),
                    (now_txt, 9, False, GRAY, 0),
                ]
            return [
                ("大肥鱼翻钱包中…", 16, True, NAVY, 5),
                (now_txt, 9, False, GRAY, 0),
            ]

        remain_val = app.display_remain(d)
        remain_txt = "余额 " + _fmt(remain_val) + " 积分"
        today_txt = "今日 -" + _fmt(d["today"]) + " 积分"

        if not app.detail:
            lines = [
                (remain_txt, 23, True, NAVY, 4),
                (today_txt, 20, True, ORANGE, 4),
            ]
            if app.error:
                lines.append(("离线 · 上次 " + time.strftime("%H:%M", time.localtime(d["ts"])), 12, False, GRAY, 0))
            else:
                lines.append((now_txt + " 更新", 12, False, GRAY, 0))
            return lines

        lines = [
            ("余额 " + _fmt(remain_val) + " 积分", 25, True, NAVY, 2),
            ("今日 -" + _fmt(d["today"]) + " 积分", 21, True, ORANGE, 4),
            ("已用 " + _fmt(d["used"]) + " / " + _fmt(d["total"]), 19, False, BLUE, 3),
        ]
        if d.get("expiry"):
            day, credit = d["expiry"]
            lines.append(("到期 " + day + " · " + _fmt(credit), 16, False, BLUE, 2))
        if app.error:
            lines.append(("离线 · 上次 " + time.strftime("%H:%M", time.localtime(d["ts"])), 12, False, GRAY, 0))
        else:
            lines.append((now_txt + " 更新", 12, False, GRAY, 0))
        return lines

    def art(self, app):
        """生成 RGBA 图：大肥鱼 + 气泡文字（带简单缓存）。"""
        key = (app.detail, app.data and app.data.get("ts"), app.error, app.quip_text,
               app.quip_until if app.quip_text else 0,
               round(app.display_remain(app.data), 2) if app.data else None,
               int(time.time() // 30) if app.data and not app.error else 0)
        if key == self._art_cache_key and self._art_cache is not None:
            return self._art_cache
        art = self.base.copy()
        draw = ImageDraw.Draw(art)
        is_quip = bool(app.quip_text and time.time() < app.quip_until)
        _center_text(draw, self.build_lines(app), cy=(QUIP_CY if is_quip else BUBBLE_CY))
        self._art_cache_key = key
        self._art_cache = art
        return art

    def photo(self, app):
        art = self.art(app)
        sx, sy = app.sx, app.sy
        if abs(sx - 1.0) > 1e-3 or abs(sy - 1.0) > 1e-3:
            nw, nh = max(1, int(round(BASE_SIZE * sx))), max(1, int(round(BASE_SIZE * sy)))
            scaled = art.resize((nw, nh), Image.BILINEAR)
            canvas = Image.new("RGBA", (BASE_SIZE, BASE_SIZE), (0, 0, 0, 0))
            # 底部居中锚点，Q 弹时"脚"不离地
            canvas.alpha_composite(scaled, ((BASE_SIZE - nw) // 2, BASE_SIZE - nh))
            art = canvas
        if (W, H) != (BASE_SIZE, BASE_SIZE):
            art = art.resize((W, H), Image.LANCZOS)
        # 透明色键：半透明抗锯齿像素直接取原色并置为不透明，避免与色键混色产生粉边
        alpha = art.getchannel("A")
        mask = alpha.point(lambda v: 255 if v >= 56 else 0)
        raw_rgb = art.convert("RGB")
        flat = Image.composite(raw_rgb, Image.new("RGB", (W, H), _hex_rgba(KEY)[:3]), mask)
        return ImageTk.PhotoImage(flat)


# ---------------------------------------------------------------- 自启
def _startup_dir():
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def _vbs_path():
    return os.path.join(_startup_dir(), VBS_NAME)


def _has_gui(py_exe):
    """探测某个 python 解释器是否带 tkinter + PIL.ImageTk。"""
    try:
        r = subprocess.run(
            [py_exe, "-c", "import tkinter, PIL.ImageTk"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return r.returncode == 0
    except Exception:
        return False


def _saved_pythonw():
    """deploy.py 一键部署时保存的 GUI pythonw 路径（若还在）。"""
    try:
        f = Path(__file__).resolve().with_name("pythonw-path.txt")
        if f.exists():
            s = f.read_text(encoding="utf-8").strip()
            if s and Path(s).exists():
                return Path(s)
    except Exception:
        pass
    return None


def _pythonw():
    """找一个带 tkinter 的 pythonw.exe（WorkBuddy 自带 Python 没有 tkinter）。"""
    saved = _saved_pythonw()
    if saved:
        return str(saved)
    here = Path(sys.executable).resolve()
    cands = [here.with_name("pythonw.exe")]
    home = Path.home()
    for ver in sorted((home / ".workbuddy" / "binaries" / "python" / "versions").glob("*/pythonw.exe"), reverse=True):
        cands.append(ver)
    for root in (home / "miniconda3", home / "anaconda3", home / "miniforge3",
                 Path("C:/ProgramData/miniconda3"), Path("C:/ProgramData/anaconda3")):
        cands.append(root / "pythonw.exe")
        envs = root / "envs"
        if envs.is_dir():
            for d in sorted(envs.iterdir(), reverse=True):
                cands.append(d / "pythonw.exe")
    cands.append(home / ".dsh" / "dsh-runtimes" / "dsh-primary-runtime" / "dependencies" / "python" / "pythonw.exe")
    seen = set()
    for c in cands:
        s = str(c)
        if s.lower() in seen or not Path(s).exists():
            continue
        seen.add(s.lower())
        py = s[:-len("pythonw.exe")] + "python.exe"
        if Path(py).exists() and _has_gui(py):
            return s
    return str(here.with_name("pythonw.exe")) if here.name.lower() == "python.exe" else str(here)


def _watchdog_path():
    return Path(__file__).resolve().with_name("watchdog.py")


def _any_pythonw():
    """守护进程只用标准库，任意 pythonw 都行（优先一键部署保存的，其次 WorkBuddy 自带的）。"""
    saved = _saved_pythonw()
    if saved:
        return str(saved)
    home = Path.home()
    for ver in sorted((home / ".workbuddy" / "binaries" / "python" / "versions").glob("*/pythonw.exe"), reverse=True):
        return str(ver)
    here = Path(sys.executable).resolve()
    pw = here.with_name("pythonw.exe")
    return str(pw if pw.exists() else here)


def install_autostart():
    """写入启动文件夹 VBS：登录后静默启动 watchdog.py（由它随 WorkBuddy 启停挂件）。"""
    os.makedirs(_startup_dir(), exist_ok=True)
    script = str(_watchdog_path())
    content = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        'sh.CurrentDirectory = "%s"\r\n'
        'sh.Run """%s"" ""%s""", 0, False\r\n' % (str(_watchdog_path().parent), _any_pythonw(), script)
    )
    # UTF-16 LE（带 BOM），和 WorkBuddyTokenBar.vbs 一致
    with open(_vbs_path(), "wb") as fh:
        fh.write(b"\xff\xfe" + content.encode("utf-16-le"))
    return _vbs_path()


def uninstall_autostart():
    p = _vbs_path()
    if os.path.exists(p):
        os.remove(p)
        return True
    return False


def _route_file():
    """找最近改写的 startup-route.json（~/.workbuddy/<uid>/startup-route.json）。"""
    best = None
    try:
        root = Path.home() / ".workbuddy"
        for d in root.iterdir():
            p = d / "startup-route.json"
            try:
                if p.is_file():
                    m = p.stat().st_mtime
                    if best is None or m > best[0]:
                        best = (m, p)
            except OSError:
                continue
    except Exception:
        pass
    return best[1] if best else None


def read_ui_route():
    """读当前界面路由（如 /conversation/<sid>、/experts、/skills）；读不到返回 None。"""
    p = _route_file()
    if not p:
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        path = data.get("path") if isinstance(data, dict) else None
        if isinstance(path, str) and path.startswith("/"):
            return path
    except Exception:
        pass
    return None


def is_conversation_route(path):
    """是否是对话页面（只有对话页才展开完整挂件）。"""
    return bool(path) and (
        path == CONVERSATION_PREFIX
        or path.startswith(CONVERSATION_PREFIX + "/")
        or path.startswith(CONVERSATION_PREFIX + "?")
    )


# ---------------------------------------------------------------- 应用
class WalletApp:
    def __init__(self, root):
        self.root = root
        self.renderer = Renderer()
        self.data = None
        self.error = None
        self.detail = False
        self.quip_text = None
        self.quip_until = 0.0
        self.busy = False
        self.last_fetch = 0.0
        self.last_interact = time.time()
        self.last_idle_say = time.time()
        self.roll = None
        self.sx, self.sy = 1.0, 1.0
        self.q = queue.Queue()
        self.photo = None
        self.moved = False
        self._press = (0, 0, 0, 0)
        self._anim_timer = None
        self._bags = {}
        self._last_quips = {}

        # 停靠状态
        self.wb = 0                 # 绑定的 WorkBuddy 主窗口句柄
        self.tk_hwnd = 0            # 自己的顶层句柄（用于绑定附属关系）
        self.docked_visible = True
        self._last_pos = None
        self._wb_gone_since = None
        self._follow_busy = False

        st = self._load_state()
        self.detail = bool(st.get("detail", False))
        self.sound_on = bool(st.get("sound", True))
        self.auto_say = bool(st.get("auto_say", True))
        self.last_remain = st.get("last_remain")
        self.collapsed = bool(st.get("collapsed", False))   # 手动关闭文字泡（收起成小图标）
        self._skip_click_until = 0.0
        # 自动收起：在助理/专家/技能等非对话页面时收起，回到对话页自动展开
        self.route_path = read_ui_route()
        self.auto_hidden = (self.route_path is not None
                            and not is_conversation_route(self.route_path))
        self._applied_route = self.route_path
        self._shown_collapsed = self._is_collapsed()

        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.sw, self.sh = sw, sh
        x, y = -30000, -30000       # 等 _dock_tick 找到 WorkBuddy 窗口后再定位
        self.cur_w, self.cur_h = ((sc(MINI_DIP), sc(MINI_DIP)) if self._shown_collapsed else (W, H))

        root.overrideredirect(True)
        root.geometry("%dx%d+%d+%d" % (self.cur_w, self.cur_h, x, y))
        root.config(bg=KEY)
        root.attributes("-transparentcolor", KEY)
        root.attributes("-topmost", False)   # 靠附属窗口关系压在 WorkBuddy 之上，不压别的应用

        self.canvas = tk.Canvas(root, width=self.cur_w, height=self.cur_h,
                                bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self._draw()

        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double)
        self.canvas.bind("<Button-3>", self._on_menu)
        root.bind("<F5>", lambda e: self.refresh(force=True))

        self.menu = tk.Menu(root, tearoff=0)
        self.var_snd = tk.BooleanVar(value=self.sound_on)
        self.var_say = tk.BooleanVar(value=self.auto_say)
        self.var_auto = tk.BooleanVar(value=os.path.exists(_vbs_path()))

        root.report_callback_exception = self._report_exc
        self.refresh(force=True)
        root.after(120, self._poll)
        root.after(500, self._tick)
        root.after(30, self._dock_tick)
        root.after(ROUTE_POLL_MS, self._route_tick)

    def _report_exc(self, exc, val, tb):
        import traceback
        try:
            with open(str(BASE / "wallet-error.log"), "a", encoding="utf-8") as fh:
                fh.write("\n[%s]\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                fh.write("".join(traceback.format_exception(exc, val, tb)))
        except Exception:
            pass

    # ---------- 状态文件
    def _load_state(self):
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_state(self):
        try:
            STATE_FILE.write_text(json.dumps({
                "detail": self.detail,
                "sound": self.sound_on,
                "auto_say": self.auto_say,
                "collapsed": self.collapsed,
                "last_remain": self.last_remain,
            }, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    # ---------- 画面
    def display_remain(self, d):
        """余额滚动动画中的显示值。"""
        r = self.roll
        if not r or d.get("remain") != r["to"]:
            return d["remain"]
        p = (time.time() - r["t0"]) / ROLL_SEC
        if p >= 1:
            return d["remain"]
        e = 1 - (1 - p) ** 3
        return r["from"] + (r["to"] - r["from"]) * e

    def _draw(self):
        try:
            if self._is_collapsed():
                self.photo = self.renderer.mini_photo(self.cur_w, self.cur_h)
            else:
                self.photo = self.renderer.photo(self)
            self.canvas.itemconfig(self.item, image=self.photo)
        except Exception:
            pass

    # ---------- 收起 / 展开（手动双击 + 跟随页面自动）
    def _is_collapsed(self):
        """当前是否应该显示为小头像：手动收起 或 不在对话页面自动收起。"""
        return self.collapsed or self.auto_hidden

    def _sync_view(self, save=False):
        """按当前收起状态调整窗口尺寸并重绘。"""
        collapsed = self._is_collapsed()
        if save:
            self._save_state()
        if collapsed == self._shown_collapsed:
            self._draw()
            return
        self._shown_collapsed = collapsed
        self.quip_text = None
        self.quip_until = 0.0
        if collapsed:
            nw, nh = sc(MINI_DIP), sc(MINI_DIP)
        else:
            nw, nh = W, H
        self.cur_w, self.cur_h = nw, nh
        try:
            self.canvas.config(width=nw, height=nh)
            self.root.geometry("%dx%d" % (nw, nh))
            self._last_pos = None
        except Exception:
            pass
        self.sx, self.sy = 1.0, 1.0
        self.last_interact = time.time()
        self._draw()

    def _set_collapsed(self, collapsed):
        """手动收起/展开（双击或右键菜单）。"""
        collapsed = bool(collapsed)
        if collapsed:
            if self.collapsed and self._shown_collapsed:
                return
            self.collapsed = True
        else:
            if not self.collapsed and not self.auto_hidden:
                return
            self.collapsed = False
            self.auto_hidden = False       # 手动展开优先：当前页先不自动收起
            self._applied_route = self.route_path
        self._sync_view(save=True)

    def _toggle_collapsed(self):
        self._set_collapsed(not self._is_collapsed())

    def _apply_route(self, path):
        """页面切换：非对话页自动收起，回到对话页自动展开（手动收起的不动）。"""
        _dlog("route -> %s" % path)
        if is_conversation_route(path):
            if self.auto_hidden:
                self.auto_hidden = False
                self._sync_view()
        else:
            if not self.auto_hidden:
                self.auto_hidden = True
                self._sync_view()

    def _route_tick(self):
        try:
            path = read_ui_route()
            if path is not None and path != self._applied_route:
                self._applied_route = path
                if path != self.route_path:
                    self.route_path = path
                    self._apply_route(path)
        except Exception:
            pass
        try:
            self.root.after(ROUTE_POLL_MS, self._route_tick)
        except Exception:
            pass

    def _roll_tick(self):
        self._anim_timer = None
        if not self.roll:
            return
        if time.time() - self.roll["t0"] >= ROLL_SEC:
            self.roll = None
            self._draw()
            return
        self._draw()
        self._anim_timer = self.root.after(40, self._roll_tick)

    def _start_roll(self, frm, to):
        self.roll = {"from": frm, "to": to, "t0": time.time()}
        if self._anim_timer is None:
            self._roll_tick()

    def _set_scale(self, sx, sy):
        self.sx, self.sy = sx, sy
        self._draw()

    def _spring(self, on_done=None):
        """松开后的 Q 弹回弹。"""
        seq = [(1.018, 0.972), (0.986, 1.018), (1.004, 0.994), (1.0, 1.0)]

        def step(i):
            if i >= len(seq):
                self._set_scale(1.0, 1.0)
                if on_done:
                    on_done()
                return
            self._set_scale(*seq[i])
            self.root.after(36, step, i + 1)

        step(0)

    # ---------- 点击泡泡
    def _pick_quip(self, pool, tag="main"):
        """洗牌袋：一轮内不重复，且不连续撞同一句。"""
        bag = self._bags.get(tag) or []
        if not bag:
            bag = list(pool)
            random.shuffle(bag)
            last = self._last_quips.get(tag)
            if len(bag) > 1 and bag[-1] == last:
                bag[0], bag[-1] = bag[-1], bag[0]
        q = bag.pop()
        self._bags[tag] = bag
        self._last_quips[tag] = q
        return q

    def _show_quip(self, text, sec=QUIP_SEC):
        self.quip_text = text
        self.quip_until = time.time() + sec
        self._draw()

    # ---------- 交互
    def _on_press(self, e):
        _dlog("press %s %s" % (e.x_root, e.y_root))
        self.last_interact = time.time()
        self.moved = False
        self._press = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())
        if self.sound_on:
            play_sound(ASSETS / "Ya1.mp3")
        # 按下去的挤压感
        self._set_scale(1.035, 0.94)

    def _on_drag(self, e):
        # 已停靠在 WorkBuddy 上，不再支持拖拽移动；拖动仅用于取消点击判定
        px, py, _, _ = self._press
        dx, dy = e.x_root - px, e.y_root - py
        if abs(dx) + abs(dy) > 4:
            self.moved = True
            if (self.sx, self.sy) != (1.0, 1.0):
                self._set_scale(1.0, 1.0)

    def _on_release(self, e):
        _dlog("release moved=%s" % self.moved)
        if self.sound_on:
            play_sound(ASSETS / "Ya2.mp3")
        if self.moved:
            self._set_scale(1.0, 1.0)
            return
        if time.time() < self._skip_click_until:
            # 双击的第二下：只回弹，不触发单击冒泡
            self._spring()
            return
        # 单击立即响应（不等待回弹动画结束）；若紧接着是双击，_on_double 会切换状态并清掉这次冒泡
        self._on_click()
        self._spring()

    def _on_click(self):
        _dlog("click -> quip")
        if self._is_collapsed() or time.time() < self._skip_click_until:
            return
        # 点一下：推进泡泡队列（洗牌袋），并顺手刷新过期数据
        self._show_quip(self._pick_quip(QUIPS))
        if time.time() - self.last_fetch > 15:
            self.refresh()

    def _on_double(self, e):
        _dlog("double click -> collapsed=%s" % (not self._is_collapsed()))
        # 双击的第二次 release 不再当作单击：展开后直接显示余额而不是俏皮话
        self._skip_click_until = time.time() + DOUBLE_SKIP_SEC
        self._toggle_collapsed()

    def _on_menu(self, e):
        m = self.menu
        m.delete(0, "end")
        m.add_command(label="立即刷新余额（F5）", command=lambda: self.refresh(force=True))
        m.add_command(label=("切换到明细" if not self.detail else "切换到简洁"), command=self.toggle_detail)
        m.add_command(label=("双击展开大肥鱼" if self._is_collapsed() else "收起成小图标（或双击）"),
                      command=self._toggle_collapsed)
        m.add_checkbutton(label="点击音效", variable=self.var_snd, command=self.toggle_snd)
        m.add_checkbutton(label="空闲自动说话", variable=self.var_say, command=self.toggle_say)
        m.add_checkbutton(label="随 WorkBuddy 自动启停", variable=self.var_auto, command=self.toggle_auto)
        m.add_separator()
        m.add_command(label="退出大肥鱼", command=self.quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def toggle_detail(self):
        self.detail = not self.detail
        self._save_state()
        self._draw()

    def toggle_snd(self):
        self.sound_on = bool(self.var_snd.get())
        self._save_state()

    def toggle_say(self):
        self.auto_say = bool(self.var_say.get())
        self.last_idle_say = time.time()
        self._save_state()

    def toggle_auto(self):
        if self.var_auto.get():
            try:
                install_autostart()
            except Exception:
                self.var_auto.set(False)
        else:
            try:
                uninstall_autostart()
            except Exception:
                pass

    def quit(self):
        self._save_state()
        try:
            self.root.destroy()
        except Exception:
            pass

    # ---------- 刷新
    def refresh(self, force=False):
        if self.busy:
            return
        if not force and time.time() - self.last_fetch < 5:
            return
        self.busy = True

        def worker():
            try:
                d = fetch_credit()
                self.q.put(("ok", d))
            except Exception as ex:
                msg = str(ex)
                if "WBIPC" in msg or "发现文件" in msg or "pipe" in msg.lower():
                    msg = "WorkBuddy 未运行或未登录"
                self.q.put(("err", msg))

        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self.busy = False
                self.last_fetch = time.time()
                if kind == "ok":
                    old_remain = self.last_remain
                    self.data = payload
                    self.error = None
                    # 余额变化 → 数字滚动；上涨（充值）另外冒个泡
                    if old_remain is not None and abs(payload["remain"] - old_remain) >= 0.01:
                        self._start_roll(old_remain, payload["remain"])
                    if (not self._is_collapsed() and old_remain is not None
                            and payload["remain"] > old_remain + 0.5):
                        self.quip_text = None
                        self._show_quip("余额变多啦 +%s ～" % _fmt(payload["remain"] - old_remain), 4.0)
                    if old_remain is None or abs(payload["remain"] - old_remain) >= 0.01:
                        self.last_remain = payload["remain"]
                        self._save_state()
                else:
                    self.error = payload or "获取失败"
                self._draw()
        except queue.Empty:
            pass
        self.root.after(150, self._poll)

    # ---------- 停靠跟随 WorkBuddy
    def _show_widget(self):
        if not self.docked_visible:
            self.docked_visible = True
            try:
                self.root.deiconify()
                self.root.attributes("-transparentcolor", KEY)
                if self.wb and user32.IsWindow(self.wb):
                    self.tk_hwnd = _bind_owner(self.root, self.wb)
            except Exception:
                pass
            self._last_pos = None

    def _hide_widget(self):
        if self.docked_visible:
            self.docked_visible = False
            self._last_pos = None
            try:
                self.root.withdraw()
            except Exception:
                pass

    def _dock_tick(self):
        """每 20ms 跟着 WorkBuddy 主窗口跑：移动跟随、最小化隐藏、关闭后退出。"""
        try:
            wb = self.wb
            if not (wb and user32.IsWindow(wb)):
                wb = find_wb()
                if wb:
                    self.wb = wb
                    self._wb_gone_since = None
                    if self.docked_visible:
                        self.tk_hwnd = _bind_owner(self.root, wb)
                else:
                    self.wb = 0
                    self._hide_widget()
                    now = time.time()
                    if self._wb_gone_since is None:
                        self._wb_gone_since = now
                    elif now - self._wb_gone_since >= WB_GONE_QUIT_SEC:
                        _dlog("workbuddy gone -> quit")
                        self.quit()
                        return
                    self.root.after(60, self._dock_tick)
                    return
            else:
                self._wb_gone_since = None

            if user32.IsIconic(wb) or not user32.IsWindowVisible(wb):
                self._hide_widget()
                self.root.after(60, self._dock_tick)
                return

            if not self.docked_visible:
                self._show_widget()

            pos = _dock_pos(wb, self.cur_w, self.cur_h)
            if pos and pos != self._last_pos:
                self._last_pos = pos
                self.root.geometry("+%d+%d" % pos)
        except Exception:
            pass
        try:
            self.root.after(20, self._dock_tick)
        except Exception:
            pass

    def _tick(self):
        # 到点刷新
        if time.time() - self.last_fetch >= REFRESH_SEC:
            self.refresh(force=True)
        now = time.time()
        # 俏皮话到期后恢复数据
        if self.quip_text and now >= self.quip_until:
            self.quip_text = None
            self._draw()
        # 空闲自动说话（借鉴 DSH 大肥鱼的 autoSay）
        if (not self._is_collapsed() and self.auto_say and not self.quip_text
                and now - self.last_interact >= IDLE_SAY_AFTER
                and now - self.last_idle_say >= IDLE_SAY_EVERY):
            self.last_idle_say = now
            self._show_quip(self._pick_quip(IDLE_LINES, "idle"), 4.0)
        self.root.after(500, self._tick)


def _singleton_guard():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", SINGLETON_PORT))
        s.listen(8)
    except OSError:
        return None

    # 守护进程/脚本靠「能否连上 8651」判断挂件是否活着：
    # 必须持续 accept 并立刻关闭，否则连接队列堵满后探测会超时
    def _accept():
        while True:
            try:
                c, _ = s.accept()
                c.close()
            except Exception:
                break

    threading.Thread(target=_accept, daemon=True).start()
    return s


def main():
    global W, H, S
    args = sys.argv[1:]
    if "--install-autostart" in args:
        print("已写入自启: " + install_autostart())
        return
    if "--uninstall-autostart" in args:
        print("已取消自启" if uninstall_autostart() else "本来就没有自启")
        return
    if "--autostart-status" in args:
        print("自启文件:", _vbs_path(), "存在" if os.path.exists(_vbs_path()) else "不存在")
        return
    if "--check" in args:
        try:
            d = fetch_credit()
            print(json.dumps(d, ensure_ascii=False, indent=1))
            r = Renderer()
            print("renderer ok")
        except Exception as ex:
            print("ERR:", ex)
            raise SystemExit(1)
        return

    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
    try:
        S = max(1.0, ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100.0)
    except Exception:
        S = 1.0
    W = H = sc(SIZE_DIP)

    guard = _singleton_guard()
    if guard is None:
        return

    root = tk.Tk()
    WalletApp(root)
    root.mainloop()
    try:
        guard.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
