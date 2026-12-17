---
name: workbuddy-whale-wallet
display_name: 大肥鱼钱包
display_name_en: WorkBuddy Whale Wallet
description: 桌面常驻的「大肥鱼钱包」挂件：以鲸鱼娘形象实时显示 WorkBuddy 积分余额与今日已用，带数字滚动、按压 Q 弹、点击泡泡、空闲说话、双击收起、只在对话页展开（其他页面自动缩小）、随 WorkBuddy 停靠与启停。支持一键部署（自动找 Python、设开机自启、建桌面图标、启动守护进程）。当用户说"打开大肥鱼钱包 / 安装大肥鱼钱包 / 一键部署大肥鱼钱包 / 大肥鱼挂件 / 看看我余额 / 钱包挂件 / whale wallet"时使用。
description_zh: 以鲸鱼娘形象做的桌面积分钱包挂件，显示 WorkBuddy 余额与今日消耗，支持点击泡泡、Q 弹、滚动数字、双击收起、随 WorkBuddy 自动启停，一键部署。
description_en: A desktop whale mascot wallet showing WorkBuddy credit balance and today's usage, with click bubbles, squish animation, rolling numbers, double-click collapse, auto docking with WorkBuddy, and one-click deployment.
examples_zh:
- "打开大肥鱼钱包"
- "安装大肥鱼钱包"
- "一键部署大肥鱼钱包"
- "把大肥鱼钱包关了"
- "大肥鱼钱包状态"
examples_en:
- "Open the whale wallet"
- "Install the whale wallet"
- "Close the whale wallet"
allowed-tools: Bash,Read
version: 1.3.0
---

# 大肥鱼钱包（WorkBuddy 积分桌面挂件）

## 一键部署（首次使用只做这一步）

用户安装本技能后，只要说「打开大肥鱼钱包 / 安装大肥鱼钱包 / 一键部署大肥鱼钱包」，
Agent 直接运行下面这条命令即可完成全部部署，**不需要用户手动配 Python、设自启或建快捷方式**：

```bash
# 在本技能目录下（通常为 ~/.workbuddy/skills/workbuddy-whale-wallet）
python scripts/deploy.py
# 也可以写完整路径：
# python "$USERPROFILE/.workbuddy/skills/workbuddy-whale-wallet/scripts/deploy.py"
```

- 用任意 Python 3 运行都行（WorkBuddy 自带 Python 也可以，脚本只用标准库）。
- 如果 `python` 不在 PATH，可用 `py -3` 或直接执行 `scripts/deploy.bat`（双击也能跑）。
- 脚本幂等：重复运行会停止旧实例、重新部署并启动新版挂件，可放心反复执行。

`deploy.py` 会自动完成 6 步：

1. **找带 tkinter + Pillow 的 Python**（WorkBuddy 自带 Python 没有 tkinter）：
   依次探测上次保存的路径、当前解释器、PATH、`py` 启动器、python.org 安装目录、
   Conda / Miniconda / Anaconda / Miniforge、WorkBuddy 与 DSH 运行时；
   找到带 tkinter 但缺 Pillow 的解释器时会自动 `pip install pillow`（默认源失败自动切清华镜像）。
   选中的 `pythonw.exe` 写入 `scripts/pythonw-path.txt`，后续启动/自启都复用它。
2. **检查数据来源技能** `credit-usage-query` 是否已安装（没装只提示、不阻断）。
3. **写入开机自启**：`启动文件夹\WorkBuddyWhaleWallet.vbs`（登录后静默启动守护进程）。
4. **创建桌面图标**：`桌面\打开大肥鱼钱包.bat`。
5. **启动守护进程** `watchdog.py`：WorkBuddy 启动时拉起挂件，关闭时挂件自行退出。
6. **等待并校验挂件端口 8651**，输出部署结果；若 WorkBuddy 未运行，会说明
   「打开 WorkBuddy 后挂件会自动出现」。

部署完成后向用户汇报三件事即可：挂件在哪（WorkBuddy 窗口右下角）、怎么藏（双击收起/展开）、
怎么停（右键退出或 `deploy.py --stop`）。若第 1 步缺少 Python，提示用户安装
Python 3（python.org 安装包自带 tkinter）后重跑本命令；若缺 `credit-usage-query`，
提示用户在技能中心安装它，否则挂件只会显示「找不到钱包」。

## 日常命令

```bash
# 在技能 scripts 目录下执行；也可直接用 deploy.bat 双击
python scripts/deploy.py              # 一键部署 / 重新部署（幂等）
python scripts/deploy.py --status     # 查看部署状态（Python、自启、桌面图标、端口、数据技能）
python scripts/deploy.py --stop       # 停止挂件与守护进程
python scripts/deploy.py --uninstall  # 停掉并移除自启、桌面图标（技能目录保留）
```

其它底层参数（排查用）：

```bash
python scripts/wallet.py --check                # 打印一次取数结果（自检）
python scripts/wallet.py --install-autostart    # 仅写自启 VBS
python scripts/wallet.py --uninstall-autostart
python scripts/wallet.py --autostart-status
```

单实例：`127.0.0.1:8651` 端口做互斥，重复启动会静默退出。

## 是什么

- 形象：`assets/DSniang02.png.b64`（带对话气泡的整图，挂件直接用它）；收起小图标用 `assets/DSniang1.png.b64`（无音效）。
  素材以 **base64 文本** 随技能分发（技能市场上传禁止二进制文件），挂件首次运行时自动还原到
  `%LOCALAPPDATA%\WorkBuddyWhaleWallet\assets\`，无需手动处理；若技能目录下直接放了同名 `*.png / *.mp3` 则优先用现成的。
  > 注意：若要公开发布/上传市场，请确认这些素材的授权，或替换为你自己的原创形象后再发布。
- 数据：调用 `credit-usage-query` 技能（`~/.workbuddy/skills/credit-usage-query/scripts/wb_credit.py`），
  经 WorkBuddy 本地 WBIPC 通道只读获取：余额（本周期剩余积分）、今日已用、周期已用/总量、最近到期积分。
- 界面：无边框透明窗口（逻辑 180 DIP，150% 屏 270px、200% 屏 360px），自动停靠在 WorkBuddy
  主窗口右下角——输入框上方、右侧滚动条左侧，不挡发送/停止等按钮；气泡内显示：
  - 简洁模式：`余额 3,300.76 积分` / `今日 -101.79 积分` / `10:35 更新`
  - 明细模式：再加 `已用 … / …` 与 `到期 YYYY-MM-DD · 积分`
- 交互：
  - 每 60 秒自动刷新；点一下大肥鱼立即刷新（15 秒内不重复打接口）；余额变化时数字滚动。
  - 按下 Q 弹挤压、松开回弹（静音，无音效）。
  - 点击按「洗牌袋」随机弹俏皮话，一轮内不重复；空闲 2.5 分钟后会自己说话（可关）。
  - 余额上涨（充值/赠金）单独冒泡 `余额变多啦 +X ～`。
  - 双击关闭文字泡：双击大肥鱼收起成 `DSniang1.png` 圆角小头像（约 46 DIP），再双击还原；
    收起状态记在 `wallet-state.json` 的 `collapsed`。右键菜单同样有「收起成小图标 / 双击展开大肥鱼」。
  - 只在对话页显示：每 0.6 秒读取 `~/.workbuddy/<uid>/startup-route.json` 的当前页面路由，
    切到助理 / 专家 / 技能等非 `/conversation` 页面时自动收成小图标，回到对话页自动展开；
    手动双击收起/展开后，以手动状态为准，直到下次切换页面（在非对话页手动展开也会显示到离开该页为止）。
  - 跟随 WorkBuddy：窗口移动/缩放实时跟随；最小化时隐藏、还原时出现；被别的应用盖住时一起被盖住
    （作为主窗口附属窗口，不全局置顶）。
  - 随 WorkBuddy 启停：`watchdog.py` 常驻后台，检测到 WorkBuddy 启动就拉起挂件，关闭后挂件 10 秒内退出。
  - 取数失败沿用上次余额并标 `离线 · 上次 HH:MM`。
  - 右键菜单：立即刷新（F5）/ 切换明细 / 收起成小图标（双击展开）/ 空闲自动说话 /
    随 WorkBuddy 自动启停 / 退出大肥鱼。

## 依赖与注意

1. **仅支持 Windows**：依赖 Win32 窗口 API、tkinter 色键透明与 PowerShell 进程控制。
2. **需要一个带 tkinter + Pillow 的 Python**：`deploy.py` 会自动探测并在缺 Pillow 时自动安装；
   若整机都没有带 tkinter 的 Python，请安装 python.org 的 Python 3 后重新部署。
   WorkBuddy 自带 Python 只用标准库的部分（`deploy.py` / `watchdog.py`）可以正常运行。
3. **数据依赖 `credit-usage-query` 技能**与本机已登录且运行中的 WorkBuddy；缺少该技能时挂件显示「找不到钱包」。
4. 透明用法是 Windows 色键（`-transparentcolor #ff00fe`）：图片里接近该色的像素会被抠空，别把素材染成亮品红。
   素材文件是 `.b64` 文本，首次运行挂件时自动解码到 `%LOCALAPPDATA%\WorkBuddyWhaleWallet\assets\`（删掉缓存可强制重新还原）。
5. 停靠偏移在 `wallet.py` 顶部：`DOCK_RIGHT_DIP`（右距，默认 20）、`DOCK_BOTTOM_DIP`（底距，默认 145）。
6. 调试：环境变量 `WALLET_DEBUG=1` 把按键事件写到 `wallet-debug.log`；Tk 回调异常写到 `wallet-error.log`；
   `scripts/_watchdog.log` 记录守护进程启停日志。

## 文件

```
workbuddy-whale-wallet/
├── SKILL.md
├── assets/               # 均为 base64 文本，运行时还原到 %LOCALAPPDATA%\WorkBuddyWhaleWallet\assets\
│   ├── DSniang02.png.b64 # 鲸鱼娘整图（自带对话气泡），挂件直接用它
│   └── DSniang1.png.b64  # 收起小图标 / 角色头像
├── scripts/
│   ├── deploy.py         # 一键部署（找 Python / 自启 / 桌面图标 / 启动守护 / 状态 / 卸载）
│   ├── deploy.bat        # 双击版一键部署（自动找任意 Python 运行 deploy.py）
│   ├── wallet.py         # 挂件本体（取数 / 绘制 / 交互 / 动画 / 跟随 WorkBuddy）
│   ├── watchdog.py       # 守护进程：WorkBuddy 启动→拉起挂件，挂件被误杀→重启
│   ├── start-wallet.bat  # 启动守护进程（自动复用 pythonw-path.txt 或重新探测）
│   ├── stop-wallet.bat   # 停止挂件与守护进程
│   └── pythonw-path.txt  # 部署时生成：选中的 GUI pythonw 路径
└── wallet-state.json     # 运行时生成：模式、开关、上次余额
```

## 排障

- 画面不出现：运行 `deploy.py --status`，看 WorkBuddy 是否运行、端口 8651 是否在线；
  再看 `scripts/_watchdog.log` 与 `wallet-error.log`。
- 数字不更新：确认 WorkBuddy 开着并已登录；运行 `python scripts/wallet.py --check` 看是否报 WBIPC 错误。
- 气泡文字错位：检查 `C:\Windows\Fonts\msyhbd.ttc` 是否存在（微软雅黑粗体）。
- 想恢复默认外观：删掉 `wallet-state.json` 后重启挂件（`deploy.py --stop` 再 `deploy.py`）。
