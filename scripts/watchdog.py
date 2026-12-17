# -*- coding: utf-8 -*-
"""大肥鱼钱包 · 守护进程

职责（与 Token 状态条 watchdog 同一套思路）：
  1. 常驻后台，每秒轮询 WorkBuddy 主程序是否在运行
  2. WorkBuddy 启动 -> 自动拉起大肥鱼钱包（wallet.py）
  3. WorkBuddy 退出 -> 钱包自己会在 10 秒内检测到窗口消失并退出（wallet.py 内置），本进程继续等待下次启动
  4. 钱包被误杀 -> 自动重启

本身无窗口、不占任务栏，由启动文件夹里的 WorkBuddyWhaleWallet.vbs 随系统自启。
Wallet 需要 tkinter + PIL，守护进程本身只用标准库，所以守护用哪个 pythonw 都行。
"""
import ctypes
import os
import socket
import subprocess
import sys
import time
from ctypes import wintypes as wt

HERE = os.path.dirname(os.path.abspath(__file__))
WALLET = os.path.join(HERE, "wallet.py")
SELF_MUTEX = "Local\\WBWhaleWalletWatchdog"
SELF_HANDLE = None
WALLET_PORT = 8651          # wallet.py 的单例端口，能连上就说明它活着

# 主程序进程名在不同版本间变过：旧版 WorkBuddy.exe，5.12 起 WorkBuddy-app.exe。
WB_EXES = ("workbuddy.exe", "workbuddy-app.exe")
WB_EXCLUDE_PREFIX = ("workbuddy-cu", "workbuddy-computer")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi")

k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.OpenProcess.restype = wt.HANDLE
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                           ctypes.POINTER(wt.DWORD)]
k32.QueryFullProcessImageNameW.restype = wt.BOOL
k32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
k32.CreateMutexW.restype = wt.HANDLE
k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
k32.OpenMutexW.restype = wt.HANDLE
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
k32.WaitForSingleObject.restype = wt.DWORD
k32.ReleaseMutex.argtypes = [wt.HANDLE]
k32.ReleaseMutex.restype = wt.BOOL
psapi.EnumProcesses.argtypes = [ctypes.POINTER(wt.DWORD), wt.DWORD,
                                ctypes.POINTER(wt.DWORD)]
psapi.EnumProcesses.restype = wt.BOOL

SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CREATE_NO_WINDOW = 0x08000000
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0

LOGFILE = os.path.join(HERE, "_watchdog.log")


def log(msg):
    try:
        line = "%s  %s\n" % (time.strftime("%m-%d %H:%M:%S"), msg)
        with open(LOGFILE, "a", encoding="utf-8") as f:
            f.write(line)
        if os.path.getsize(LOGFILE) > 64 * 1024:
            with open(LOGFILE, "r", encoding="utf-8", errors="ignore") as f:
                keep = f.readlines()[-200:]
            with open(LOGFILE, "w", encoding="utf-8") as f:
                f.writelines(keep)
    except Exception:
        pass


def is_wb_exe(name):
    n = (name or "").lower()
    if n in WB_EXES:
        return True
    if n.startswith(WB_EXCLUDE_PREFIX):
        return False
    return n.startswith("workbuddy")


def wb_running():
    arr = (wt.DWORD * 4096)()
    need = wt.DWORD()
    if not psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(need)):
        return False
    n = need.value // ctypes.sizeof(wt.DWORD)
    for i in range(n):
        pid = arr[i]
        if not pid:
            continue
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wt.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                if is_wb_exe(os.path.basename(buf.value)):
                    return True
        finally:
            k32.CloseHandle(h)
    return False


def wallet_alive():
    try:
        s = socket.create_connection(("127.0.0.1", WALLET_PORT), timeout=0.4)
        s.close()
        return True
    except Exception:
        return False


def _has_gui(py_exe):
    """探测某个解释器是否带 tkinter + PIL.ImageTk（WorkBuddy 自带 Python 没有 tkinter）。"""
    try:
        r = subprocess.run(
            [py_exe, "-c", "import tkinter, PIL.ImageTk"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15, creationflags=CREATE_NO_WINDOW,
        )
        return r.returncode == 0
    except Exception:
        return False


def gui_pythonw():
    """找一个带 tkinter + PIL 的 pythonw.exe 来跑 wallet.py。
    优先级：deploy.py 保存的路径 → 当前解释器 → 常见 Python / Conda 安装位置 → PATH。
    """
    here = os.path.abspath(sys.executable)
    home = os.path.expanduser("~")
    cands = []
    saved = os.path.join(HERE, "pythonw-path.txt")
    if os.path.isfile(saved):
        try:
            with open(saved, encoding="utf-8") as fh:
                s = fh.read().strip()
            if s:
                cands.append(s)
        except Exception:
            pass
    cands.append(os.path.join(os.path.dirname(here), "pythonw.exe"))
    for fixed in (os.path.join(home, "AppData", "Local", "Programs", "Python"),):
        if os.path.isdir(fixed):
            for d in sorted(os.listdir(fixed), reverse=True):
                cands.append(os.path.join(fixed, d, "pythonw.exe"))
    conda_roots = [
        os.environ.get("CONDA_PREFIX", ""),
        os.path.join(home, "miniconda3"), os.path.join(home, "anaconda3"),
        os.path.join(home, "miniforge3"), os.path.join(home, "mambaforge"),
        r"C:\ProgramData\miniconda3", r"C:\ProgramData\anaconda3",
        r"C:\Miniconda3", r"C:\Anaconda3",
    ]
    for root in conda_roots:
        if not root:
            continue
        cands.append(os.path.join(root, "pythonw.exe"))
        envs = os.path.join(root, "envs")
        if os.path.isdir(envs):
            for d in sorted(os.listdir(envs), reverse=True):
                cands.append(os.path.join(envs, d, "pythonw.exe"))
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip().strip('"')
        if d:
            cands.append(os.path.join(d, "pythonw.exe"))
    cands.append(os.path.join(home, ".dsh", "dsh-runtimes", "dsh-primary-runtime",
                              "dependencies", "python", "pythonw.exe"))
    for root in (os.path.join(home, ".workbuddy"), "C:/.workbuddy", "D:/.workbuddy"):
        vers = os.path.join(root, "binaries", "python", "versions")
        if os.path.isdir(vers):
            for d in sorted(os.listdir(vers), reverse=True):
                cands.append(os.path.join(vers, d, "pythonw.exe"))
    seen = set()
    for c in cands:
        c = os.path.abspath(c)
        if c.lower() in seen or not os.path.isfile(c):
            continue
        seen.add(c.lower())
        py = c[:-len("pythonw.exe")] + "python.exe"
        if os.path.isfile(py) and _has_gui(py):
            return c
    return None


def launch_wallet(pyw):
    try:
        subprocess.Popen([pyw, WALLET], cwd=HERE,
                         creationflags=CREATE_NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True)
        return True
    except Exception as e:
        log("拉起钱包失败: %r" % e)
        return False


def acquire_singleton(poll=3.0, max_wait=15.0):
    waited = 0.0
    while True:
        ctypes.set_last_error(0)
        h = k32.CreateMutexW(None, False, SELF_MUTEX)
        if h and ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
            return h
        if h:
            k32.CloseHandle(h)
        if max_wait is not None and waited >= max_wait:
            return None
        time.sleep(poll)
        waited += poll


def main():
    log("启动：python=%s" % sys.executable)
    if not os.path.isfile(WALLET):
        log("异常：找不到 %s" % WALLET)
        return
    global SELF_HANDLE
    SELF_HANDLE = acquire_singleton()
    if SELF_HANDLE is None:
        log("已有守护进程在运行，本实例退出")
        return
    log("已取得单例，进入守护循环")

    pyw = None
    last_state = None
    while True:
        try:
            running = wb_running()
            if running:
                if not wallet_alive():
                    if pyw is None:
                        pyw = gui_pythonw()
                        log("GUI pythonw: %s" % pyw)
                    if pyw and launch_wallet(pyw):
                        log("WorkBuddy 在运行，拉起大肥鱼钱包")
                        time.sleep(2.5)
                        log("钱包端口 8651: %s" % ("已监听" if wallet_alive() else "未监听"))
            if running != last_state:
                log("WorkBuddy 运行状态 -> %s" % running)
                last_state = running
        except Exception as e:
            log("循环异常: %r" % e)
        time.sleep(1.0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        log("崩溃退出: " + traceback.format_exc().replace("\n", " | "))
