#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大肥鱼钱包 · 一键部署

用法（装好本技能后，在 WorkBuddy 里说「打开大肥鱼钱包 / 一键部署大肥鱼钱包」即可）：

    python scripts/deploy.py              # 一键部署：找 Python → 自启 → 桌面图标 → 启动守护
    python scripts/deploy.py --status     # 查看部署状态
    python scripts/deploy.py --stop       # 停止挂件和守护进程
    python scripts/deploy.py --uninstall  # 卸载自启与桌面图标并停止

本脚本只用标准库，用任意 Python 3 运行都行（包括 WorkBuddy 自带的 Python）。
真正跑挂件的 Python 需要 tkinter + Pillow，脚本会自动探测；缺 Pillow 会自动 pip 安装。
"""
import os
import sys
import time
import shutil
import socket
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent           # scripts/
BASE = HERE.parent                               # 技能根目录
WALLET = HERE / "wallet.py"
WATCHDOG = HERE / "watchdog.py"
SAVED_PYW = HERE / "pythonw-path.txt"
VBS_NAME = "WorkBuddyWhaleWallet.vbs"
DESKTOP_BAT_NAME = "打开大肥鱼钱包.bat"
PORT = 8651
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def say(msg=""):
    print(msg, flush=True)


def _appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")


def _startup_dir():
    return Path(_appdata()) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def vbs_path():
    return _startup_dir() / VBS_NAME


def desktop_dir():
    """桌面目录（兼容 OneDrive 重定向，读注册表失败时退回 ~/Desktop）。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            v, _ = winreg.QueryValueEx(k, "Desktop")
        p = Path(os.path.expandvars(v))
        if p.is_dir():
            return p
    except Exception:
        pass
    return Path.home() / "Desktop"


def desktop_bat_path():
    return desktop_dir() / DESKTOP_BAT_NAME


def _run(cmd, timeout=20, capture=True):
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                           stderr=subprocess.STDOUT if capture else subprocess.DEVNULL,
                           timeout=timeout, creationflags=CREATE_NO_WINDOW)
        out = r.stdout.decode("utf-8", "replace") if (capture and r.stdout) else ""
        return r.returncode, out
    except Exception as ex:
        return 1, str(ex)


# ---------------------------------------------------------------- 探测 GUI Python
def _has_tk(py):
    code, _ = _run([py, "-c", "import tkinter"], timeout=15)
    return code == 0


def _has_pil(py):
    code, _ = _run([py, "-c", "import PIL.ImageTk"], timeout=15)
    return code == 0


def _ensure_pil(py):
    """缺 Pillow 时尝试 pip 安装，返回是否成功。"""
    for extra in ([], ["-i", "https://pypi.tuna.tsinghua.edu.cn/simple",
                       "--trusted-host", "pypi.tuna.tsinghua.edu.cn"]):
        cmd = [py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "pillow"] + extra
        code, _ = _run(cmd, timeout=180)
        if code == 0 and _has_pil(py):
            return True
    return False


def _python_of(pyw):
    s = str(pyw)
    if s.lower().endswith("pythonw.exe"):
        return s[:-len("pythonw.exe")] + "python.exe"
    return s


def _conda_roots():
    home = Path.home()
    roots = []
    for env in ("CONDA_PREFIX",):
        v = os.environ.get(env)
        if v:
            roots.append(Path(v))
    exe = os.environ.get("CONDA_EXE")
    if exe:
        p = Path(exe)
        roots.append(p.parent.parent)          # condabin/conda.exe -> root
    roots += [
        home / "miniconda3", home / "anaconda3", home / "miniforge3", home / "mambaforge",
        Path("C:/ProgramData/miniconda3"), Path("C:/ProgramData/anaconda3"),
        Path("C:/Miniconda3"), Path("C:/Anaconda3"),
        Path("C:/ProgramData/miniforge3"), Path("C:/ProgramData/mambaforge"),
    ]
    return roots


def candidate_pythonw():
    """按优先级收集候选 pythonw.exe 路径。"""
    out = []
    home = Path.home()

    # 1) 上次部署保存的路径
    try:
        if SAVED_PYW.exists():
            s = SAVED_PYW.read_text(encoding="utf-8").strip()
            if s:
                out.append(Path(s))
    except Exception:
        pass

    # 2) 当前解释器同目录
    cur = Path(sys.executable).resolve()
    out.append(cur.with_name("pythonw.exe"))

    # 3) PATH 里的 python / pythonw（含本机 conda 环境，如 .../envs/myenv/python.exe）
    for name in ("pythonw.exe", "python.exe", "python3.exe"):
        for hit in _find_all_on_path(name):
            out.append(Path(hit))
            out.append(Path(hit).with_name("pythonw.exe"))
    # 3b) 如果 PATH 里的 python 位于 <conda>/envs/<name>/ 下，把同级 pythonw 也收进来
    for hit in _find_all_on_path("python.exe"):
        p = Path(hit)
        if p.parent.parent.name.lower() == "envs":
            out.append(p.with_name("pythonw.exe"))

    # 4) py 启动器注册的解释器
    code, txt = _run(["py", "-0p"], timeout=10)
    if code == 0:
        for line in txt.splitlines():
            line = line.strip()
            if line.lower().endswith("python.exe") or line.lower().endswith("pythonw.exe"):
                p = Path(line.split()[0] if " " in line else line)
                out.append(p.with_name("pythonw.exe"))
                out.append(p)
            elif "\\" in line and ":" in line:
                idx = line.lower().find("python.exe")
                if idx > 0:
                    out.append(Path(line[:idx] + "pythonw.exe"))

    # 5) 常见安装位置
    roots = [home / "AppData" / "Local" / "Programs" / "Python"]
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    for base in (Path(pf), Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))):
        roots.append(base)
    for root in roots[:1]:
        if root.is_dir():
            for d in sorted(root.iterdir(), reverse=True):
                out.append(d / "pythonw.exe")
    for base in roots[1:]:
        if base.is_dir():
            for d in sorted(base.glob("Python*"), reverse=True):
                out.append(d / "pythonw.exe")

    # 6) Conda / Anaconda / Miniforge：根环境与 envs/*
    for root in _conda_roots():
        out.append(root / "pythonw.exe")
        envs = root / "envs"
        if envs.is_dir():
            for d in sorted(envs.iterdir(), reverse=True):
                out.append(d / "pythonw.exe")

    # 7) WorkBuddy 自带 Python 与 DSH 运行时（通常没有 tkinter，仅作兜底）
    for d in sorted((home / ".workbuddy" / "binaries" / "python" / "versions").glob("*/pythonw.exe"), reverse=True):
        out.append(d)
    out.append(home / ".dsh" / "dsh-runtimes" / "dsh-primary-runtime" / "dependencies" / "python" / "pythonw.exe")

    # 去重保序
    seen = set()
    uniq = []
    for p in out:
        try:
            s = str(p)
        except Exception:
            continue
        if not s:
            continue
        k = s.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq


def _find_all_on_path(name):
    """相当于 Windows 的 where：返回 PATH 里所有匹配项，不依赖 where.exe。"""
    hits = []
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip().strip('"')
        if not d:
            continue
        try:
            p = Path(d) / name
            if p.is_file():
                hits.append(str(p))
        except Exception:
            pass
    return hits


def find_gui_python(verbose=True):
    """找一个带 tkinter + Pillow 的 pythonw.exe。找不到 Pillow 时会尝试安装。"""
    cands = candidate_pythonw()
    tk_ok = []
    for pyw in cands:
        if not pyw.exists():
            continue
        py = _python_of(pyw)
        if not Path(py).exists():
            continue
        if not _has_tk(py):
            continue
        if _has_pil(py):
            return pyw
        tk_ok.append(pyw)
    # 有 tkinter 但缺 Pillow：尝试安装
    for pyw in tk_ok:
        py = _python_of(pyw)
        if verbose:
            say("  发现带 tkinter 的 Python 但缺少 Pillow，正在安装：%s" % py)
        if _ensure_pil(py):
            return pyw
    return None


# ---------------------------------------------------------------- 进程 / 端口
def port_alive(port=PORT, timeout=0.5):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        s.close()
        return True
    except Exception:
        return False


def _ps(cmd):
    return _run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd], timeout=25)


def stop_processes():
    """结束本技能的挂件与守护进程。
    先结束 watchdog 再结束 wallet，避免 wallet 刚被杀就被守护重新拉起；
    路径统一转成 / 再匹配（不同方式启动时 CommandLine 里的斜杠方向不一致）。
    """
    sd_bs = str(HERE)
    sd_fs = sd_bs.replace("\\", "/")

    def kill(script_name):
        ps = (
            "Get-CimInstance Win32_Process | Where-Object {{ $_.Name -like 'python*' -and "
            "($_.CommandLine -like '*{bs}*{n}*' -or $_.CommandLine -like '*{fs}*{n}*') }} | "
            "ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
        ).format(bs=sd_bs, fs=sd_fs, n=script_name)
        _ps(ps)

    kill("watchdog.py")
    time.sleep(0.3)
    kill("wallet.py")
    time.sleep(0.4)


def wb_running():
    """WorkBuddy 主程序是否在运行。"""
    r = _ps("Get-Process -Name 'WorkBuddy','WorkBuddy-app' -ErrorAction SilentlyContinue | Select-Object -First 1 | ForEach-Object { $_.Name }")
    return bool(r[1].strip())


# ---------------------------------------------------------------- 安装项
def write_autostart(pyw):
    d = _startup_dir()
    d.mkdir(parents=True, exist_ok=True)
    content = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        'sh.CurrentDirectory = "%s"\r\n'
        'sh.Run """%s"" ""%s""", 0, False\r\n' % (str(HERE), str(pyw), str(WATCHDOG))
    )
    with open(vbs_path(), "wb") as fh:
        fh.write(b"\xff\xfe" + content.encode("utf-16-le"))
    return vbs_path()


def write_desktop_bat():
    bat = desktop_bat_path()
    content = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        'call "%s"\r\n' % (HERE / "start-wallet.bat")
    )
    bat.write_bytes(content.encode("utf-8"))
    return bat


def launch_watchdog(pyw):
    try:
        subprocess.Popen(
            [str(pyw), str(WATCHDOG)], cwd=str(HERE),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, close_fds=True,
        )
        return True
    except Exception as ex:
        say("  [警告] 启动守护进程失败：%s" % ex)
        return False


def check_credit_skill():
    p = Path.home() / ".workbuddy" / "skills" / "credit-usage-query" / "scripts" / "wb_credit.py"
    return p, p.exists()


# ---------------------------------------------------------------- 命令
def cmd_deploy():
    say("== 大肥鱼钱包 · 一键部署 ==")
    if sys.platform != "win32":
        say("[失败] 本技能仅支持 Windows。")
        return 1
    # 素材以 base64 文本（*.b64）随技能分发；若目录里已有二进制文件也接受
    assets_dir = BASE / "assets"
    missing = []
    for f in ("DSniang02.png", "DSniang1.png"):
        if not ((assets_dir / f).exists() or (assets_dir / (f + ".b64")).exists()):
            missing.append(f)
    missing += [f for f in ("wallet.py", "watchdog.py", "start-wallet.bat", "stop-wallet.bat")
                if not (HERE / f).exists()]
    if missing:
        say("[失败] 技能文件不完整，缺少：%s" % ", ".join(missing))
        return 1

    say("[1/6] 查找带 tkinter + Pillow 的 Python ...")
    pyw = find_gui_python()
    if not pyw:
        say("  [失败] 没有找到带 tkinter + Pillow 的 Python。")
        say("  请安装 Python 3（python.org 安装包自带 tkinter）后重新运行本脚本：")
        say("      python \"%s\"" % Path(__file__).resolve())
        return 1
    SAVED_PYW.write_text(str(pyw), encoding="utf-8")
    say("  使用：%s" % pyw)

    say("[2/6] 检查数据来源技能 credit-usage-query ...")
    cpath, cok = check_credit_skill()
    if cok:
        say("  已安装")
    else:
        say("  [提示] 未检测到 credit-usage-query 技能，挂件会显示「找不到钱包」。")
        say("         请先在 WorkBuddy 技能中心/市场安装 credit-usage-query（实时积分条同款数据源）。")

    say("[3/6] 写入开机自启 ...")
    try:
        say("  %s" % write_autostart(pyw))
    except Exception as ex:
        say("  [警告] 写入自启失败：%s" % ex)

    say("[4/6] 创建桌面启动图标 ...")
    try:
        say("  %s" % write_desktop_bat())
    except Exception as ex:
        say("  [警告] 创建桌面图标失败：%s" % ex)

    say("[5/6] 启动守护进程 ...")
    stop_processes()
    launched = launch_watchdog(pyw)

    say("[6/6] 等待挂件上线 ...")
    alive = False
    for _ in range(20):
        time.sleep(0.5)
        if port_alive():
            alive = True
            break
    say()
    if alive:
        say("部署完成：大肥鱼钱包已显示在 WorkBuddy 窗口右下角。")
        say("  · 双击大肥鱼：收起 / 展开文字泡")
        say("  · 右键：切换明细、音效、空闲说话、退出")
        say("  · 之后随 WorkBuddy 自动启停，开机自启")
        return 0
    if wb_running():
        say("守护进程已启动，但挂件暂未上线。请查看日志：%s" % (HERE / "_watchdog.log"))
        if launched:
            log = HERE / "_watchdog.log"
            if log.exists():
                tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-6:]
                for line in tail:
                    say("  | " + line)
        return 1
    say("部署完成（守护进程已就绪）。WorkBuddy 当前没有运行——")
    say("打开 WorkBuddy 后，大肥鱼钱包会自动出现在窗口右下角。")
    return 0


def cmd_status():
    say("== 大肥鱼钱包 · 部署状态 ==")
    pyw = SAVED_PYW.read_text(encoding="utf-8").strip() if SAVED_PYW.exists() else "(未部署)"
    say("GUI Python : %s" % pyw)
    say("开机自启   : %s" % (vbs_path() if vbs_path().exists() else "未设置"))
    say("桌面图标   : %s" % (desktop_bat_path() if desktop_bat_path().exists() else "未创建"))
    say("WorkBuddy  : %s" % ("运行中" if wb_running() else "未运行"))
    say("挂件端口   : %s" % ("在线 (127.0.0.1:%d)" % PORT if port_alive() else "离线"))
    cpath, cok = check_credit_skill()
    say("data技能   : %s" % ("credit-usage-query 已安装" if cok else "缺 credit-usage-query"))
    return 0


def cmd_stop():
    stop_processes()
    say("已停止大肥鱼钱包与守护进程。")
    return 0


def cmd_uninstall():
    stop_processes()
    removed = []
    if vbs_path().exists():
        try:
            vbs_path().unlink()
            removed.append("开机自启")
        except Exception as ex:
            say("[警告] 删除自启失败：%s" % ex)
    if desktop_bat_path().exists():
        try:
            desktop_bat_path().unlink()
            removed.append("桌面图标")
        except Exception as ex:
            say("[警告] 删除桌面图标失败：%s" % ex)
    if SAVED_PYW.exists():
        try:
            SAVED_PYW.unlink()
        except Exception:
            pass
    say("已卸载大肥鱼钱包（%s）。技能目录与状态文件保留，可随时重新部署。" % ("、".join(removed) or "无残留"))
    return 0


def main():
    args = sys.argv[1:]
    if "--status" in args:
        return cmd_status()
    if "--stop" in args:
        return cmd_stop()
    if "--uninstall" in args:
        return cmd_uninstall()
    if "--help" in args or "-h" in args:
        say(__doc__)
        return 0
    return cmd_deploy()


if __name__ == "__main__":
    raise SystemExit(main())
