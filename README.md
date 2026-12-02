# 日程管理助手

面向个人日常时间管理的轻量桌面应用（记录 / 提醒 / 推进 / 沉淀）。  
同一套源码运行于 **Windows 10/11** 与 **树莓派 4B 桌面**。界面使用标准库 **tkinter**（冷启动快、打包体积小），数据保存在 CouchDB。

数据库地址、库名、账号密码，以及和风天气凭据，都只放本机配置（不要写进源码或提交 Git）。复制仓库根目录的示例文件并填入真实值：

- `connection.example.json` → `connection.json`（`url` / `user` / `password` / `db`）
- `qweather.example.json` → `qweather.json`（API Host 与 JWT）

保存位置：

- Windows：`%APPDATA%\ScheduleAssistant\`
- Linux / 树莓派：`~/.config/schedule-assistant/`

未配置 CouchDB 时可在应用顶部「设置」里填写并测试连接。未配置和风天气时，待机页显示「天气暂不可用」。

## Windows 运行

需要 Python 3.11+（自带 tkinter）。

```powershell
cd d:\Workspace\raspberry
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
schedule-assistant
```

或：

```powershell
python -m schedule_assistant.main
```

打包成可双击运行的程序：双击 `build_win_gui.bat`，生成 `dist\ScheduleAssistant\ScheduleAssistant.exe`。

## 树莓派 4B（Raspberry Pi OS 桌面）

32-bit / 64-bit 均可（不再依赖 PySide6）。

**方式 A：直接跑 Python（开发、日常推荐）**

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip python3-tk python3-pil python3-pil.imagetk fonts-noto-cjk
cd ~/raspberry
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
schedule-assistant
```

**方式 B：打成可执行文件（类似 Windows 绿色版）**

必须在树莓派本机打包，不能用 Windows 编出来的 exe。系统还需 tk/PIL：

```bash
sudo apt install -y python3-venv python3-pip python3-tk python3-pil python3-pil.imagetk
chmod +x build_linux.sh
./build_linux.sh
./dist/ScheduleAssistant/ScheduleAssistant
```

打包后目录里有 `ScheduleAssistant` 二进制，以及 `日程管理助手.desktop`。把 `.desktop` 拷到桌面后，首次可能要右键「允许启动」才能双击。

无系统托盘时，到期提醒会尝试弹出通知；失败则显示主窗口。

## 台历

台历是另一条命令，桌面窗口 `schedule-assistant` 保持不变。页面有日历、周历、月历。日历是平时停留的画面：时钟、公历、农历、节假日、室外天气、Grok 额度、当天的日程和待办。有钟点的未完成任务算日程，没有钟点但落在当天的算待办。点一条即可标成完成。几分钟没有操作会回到日历。

```bash
schedule-calendar
```

浏览器打开 `http://127.0.0.1:8787`。没有 CouchDB、和风或 Pushover 时也能打开：缺的位置显示「未知」或「天气暂不可用」。

配置仍在原来的目录（Windows：`%APPDATA%\ScheduleAssistant\`，Linux / 树莓派：`~/.config/schedule-assistant/`）。把示例抄过去再填真实值：

- `ingest.example.json` → `ingest.json`：重要日期的令牌
- `pushover.example.json` → `pushover.json`：用户、应用令牌、早晨摘要的小时
- `grok.example.json` → `grok.json`：预付余额低于这个数时推一条。额度读数还没有稳定的官方接口，画面上三项先显示「未知」

重要日期发到 `POST /ingest/dates`，请求头 `Authorization: Bearer <令牌>`，正文一行：

```text
2026-12-25 圣诞
12-25 每年 妈妈生日
取消 2026-12-25 圣诞
```

同一天、同一个标题再发一次就是修改。写下之后，如果配置了 Pushover，会回一条「已记下」。Pushover 还会在每天设定的小时发早晨摘要，并在有钟点的日程开始前约 15 分钟提醒一次。没配 Pushover 时这些都安静跳过。

天气、额度和推送去重写在本机数据目录（Linux：`~/.local/share/schedule-assistant/`），不进仓库。

### 树莓派上长期开着

服务用系统级 systemd，全屏浏览器用登录后的用户级 systemd。先把 `deploy/schedule-calendar.service` 里的 `YOUR_USER` 和仓库路径改成你的，再：

```bash
sudo cp deploy/schedule-calendar.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now schedule-calendar.service
mkdir -p ~/.config/systemd/user
cp deploy/calendar-kiosk.service deploy/calendar-kiosk-restart.service deploy/calendar-kiosk-restart.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now calendar-kiosk.service calendar-kiosk-restart.timer
```

若 `chromium` 不在 `/usr/bin/chromium`，改用户服务里的那一行。屏幕还是空白的话，看一下 `WAYLAND_DISPLAY` 是不是 `wayland-0`。

长期亮屏用的是这条全屏命令，而不是双击浏览器再输入网址。双击会带上地址栏、上次的标签，以及断电后的「要恢复页面吗」。这条命令固定打开台历，没有地址栏，凌晨 4 点只重启浏览器，台历进程一直留着。

## 测试

```bash
pytest
```

## 界面约定

顶部仅四钮：新建任务、周期任务、设置、待机。  
左侧仅四视图：月历、今日、看板、记事本。  
看板任务：双击编辑，右键可改状态。
