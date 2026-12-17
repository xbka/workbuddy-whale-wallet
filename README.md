# 大肥鱼钱包（WorkBuddy Whale Wallet）

一个常驻在 **WorkBuddy** 窗口右下角的「大肥鱼钱包」桌面挂件：用鲸鱼娘形象实时显示你的 WorkBuddy 积分余额、今日已用与到期积分，带数字滚动、按压 Q 弹、点击泡泡、空闲说话、双击收起、只在对话页展开，并随 WorkBuddy 自动停靠与启停。

> 仅支持 **Windows**，数据来自本机 WorkBuddy（通过 `credit-usage-query` 技能的本地 WBIPC 只读通道，不经过任何第三方服务器）。

## 功能

- **实时积分**：余额、今日已用、周期已用/总量、到期积分；每 60 秒自动刷新，点大肥鱼立即刷新
- **停靠跟随**：自动吸附在 WorkBuddy 右下角（输入框上方、滚动条左侧，不挡发送/停止按钮），随窗口移动/缩放，最小化时隐藏
- **只在对话页显示**：切到助理 / 专家 / 技能等页面自动收成小图标，回到对话页自动展开
- **双击关闭文字泡**：双击大肥鱼收起成圆角小头像（约 46 DIP），再双击还原并显示余额
- **交互与动效**：按下 Q 弹挤压、松开回弹、点击洗牌袋随机俏皮话、余额变化数字滚动、充值单独冒泡、空闲自动说话、点击音效（可关）
- **随 WorkBuddy 启停**：守护进程 `watchdog.py` 在 WorkBuddy 启动时拉起挂件，关闭后自动退出；支持开机自启
- **一键部署**：`deploy.py` 自动找带 tkinter + Pillow 的 Python（缺 Pillow 自动 pip 安装）、写开机自启、建桌面图标、启动守护进程
- **右键菜单**：立即刷新 / 切换明细 / 收起成小图标 / 点击音效 / 空闲自动说话 / 随 WorkBuddy 自动启停 / 退出

## 快速开始

### 方式一：作为 WorkBuddy 技能使用（推荐）

把本仓库放到 WorkBuddy 的技能目录：

```bash
git clone https://github.com/xbka/workbuddy-whale-wallet.git \
  "$USERPROFILE/.workbuddy/skills/workbuddy-whale-wallet"
```

然后在 WorkBuddy 里对 Agent 说「**打开大肥鱼钱包**」或「**一键部署大肥鱼钱包**」，Agent 会执行：

```bash
python scripts/deploy.py
```

也可以直接双击 `scripts/deploy.bat`。

### 方式二：手动运行部署脚本

```bash
# 在仓库根目录
python scripts/deploy.py              # 一键部署（幂等，可重复执行）
python scripts/deploy.py --status     # 查看部署状态
python scripts/deploy.py --stop       # 停止挂件与守护进程
python scripts/deploy.py --uninstall  # 移除自启与桌面图标并停止
```

`deploy.py` 只用标准库，用任意 Python 3 都能跑（包括 WorkBuddy 自带的 Python）；真正运行挂件的 Python 需要 tkinter + Pillow，脚本会自动探测并安装缺失的 Pillow。

## 前置依赖

1. **Windows 10/11**（依赖 Win32 窗口 API、tkinter 色键透明、PowerShell 进程管理）
2. **一个带 tkinter 的 Python 3**（python.org 安装包自带；Conda 环境亦可）。`deploy.py` 会自动查找并安装 Pillow。
3. **WorkBuddy 已登录并运行**，且已安装 `credit-usage-query` 技能（WorkBuddy 技能中心可装）；缺少时挂件会显示「找不到钱包」。

## 文件结构

```
workbuddy-whale-wallet/
├── SKILL.md                 # 技能说明（Agent 读这个来一键部署）
├── assets/                  # 素材以 base64 文本存放（市场禁止上传二进制文件）
│   ├── DSniang02.png.b64    # 鲸鱼娘整图（带对话气泡）
│   ├── DSniang1.png.b64     # 收起小图标 / 头像
│   └── Ya1.mp3.b64 / Ya2.mp3.b64  # 按压 / 松开音效
└── scripts/
    ├── deploy.py            # 一键部署 / 状态 / 停止 / 卸载
    ├── deploy.bat           # 双击版一键部署
    ├── wallet.py            # 挂件本体（取数 / 绘制 / 交互 / 跟随）
    ├── watchdog.py          # 守护进程：随 WorkBuddy 启停挂件
    ├── start-wallet.bat     # 启动守护进程
    └── stop-wallet.bat      # 停止挂件与守护进程
```

素材首次运行挂件时会自动从 `*.b64` 解码到 `%LOCALAPPDATA%\WorkBuddyWhaleWallet\assets\`，无需手动处理；删除该缓存目录可强制重新还原。

## 常见问题

- **画面不出现**：运行 `python scripts/deploy.py --status`，检查 WorkBuddy 是否运行、端口 8651 是否在线；再看 `scripts/_watchdog.log` 与 `wallet-error.log`。
- **数字不更新**：确认 WorkBuddy 开着并已登录；`python scripts/wallet.py --check` 可打印一次取数结果。
- **想恢复默认外观**：删掉 `wallet-state.json` 后 `deploy.py --stop` 再 `deploy.py`。
- **停靠位置微调**：改 `scripts/wallet.py` 顶部的 `DOCK_RIGHT_DIP` / `DOCK_BOTTOM_DIP`。

## 素材与授权说明

- 鲸鱼娘形象与点击音效（`DSniang02` / `DSniang1` / `Ya1` / `Ya2`）来自 DSH 插件素材，仅作个人使用与学习交流；若要公开分发或商用，请先确认原素材授权，或替换为你自己的原创形象（同名替换 `assets/*.b64` 即可）。
- 本仓库代码可自由用于学习与个人使用。
