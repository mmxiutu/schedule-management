# 台历

浏览器里的日历、周历和月历。日历是平时停留的画面：时钟、公历、农历、节假日、室外天气、Grok 用量、当天的日程和待办。有钟点的未完成任务算日程，没有钟点但落在当天的算待办。点一条即可标成完成。几分钟没有操作会回到日历。

时钟用国家授时中心的时间，按北京时间显示到秒。还没对上时，时钟写「时间校准中」，提醒先不发。

用量显示三项：本周已用百分比、下次重置日、本月额外用量。读数来自登录后的用量接口，大约每 30 分钟更新一次。没配 Cookie 或请求失败时，这三项显示「未知」；曾经成功过就继续显示上一次的读数。

## 使用前配置

下面这些文件都不要提交 Git。仓库里只有 `*.example.json`。复制到配置目录后，去掉 `.example`，再填真实值。

- Windows：`%APPDATA%\ScheduleAssistant\`
- Linux / 树莓派：`~/.config/schedule-assistant/`

资源管理器地址栏可以直接粘贴 `%APPDATA%\ScheduleAssistant`。目录不存在就先建一个。

### CouchDB

`connection.example.json` → `connection.json`

| 字段 | 含义 |
| --- | --- |
| `url` | 数据库地址，以 `/` 结尾 |
| `user` | 用户名 |
| `password` | 密码 |
| `db` | 库名，不存在时台历会创建 |

没配或连不上时，页面仍能打开，顶部提示数据库未连接。

### 和风天气

`qweather.example.json` → `qweather.json`。用控制台里的 JWT 凭据，不是把 Key 当成 Bearer。

| 字段 | 含义 |
| --- | --- |
| `host` | API Host，例如 `abc123.re.qweatherapi.com`，不要写 `https://` |
| `kid` | JWT 凭据 ID |
| `iss` | 开发者 ID |
| `sub` | 项目 ID |
| `private_key` | Ed25519 私钥全文，保留 `BEGIN` / `END` 两行。JSON 里的换行写成 `\n` |

可选 `lat`、`lon`，不写就用上海 `31.23, 121.47`。缺配置或请求失败时，日历显示「天气暂不可用」。

### Grok 用量

`grok.example.json` → `grok.json`。代理和 Cookie 只用于这一次用量请求，天气和 CouchDB 不走代理。

```json
{
  "cookie": "从浏览器复制的 Cookie 全文",
  "proxyScheme": "http",
  "proxyHost": "127.0.0.1",
  "proxyPort": 7890
}
```

| 字段 | 含义 |
| --- | --- |
| `cookie` | 用量请求的 Cookie 头全文。见下面的复制方法 |
| `proxyScheme` | `http` 或 `socks5`。别的值会忽略，改成直连 |
| `proxyHost` | 代理地址。留空则直连 |
| `proxyPort` | 代理端口。`proxyHost` 为空或端口不是正整数时直连 |

Cookie 复制方法：

1. 浏览器登录后打开 `https://grok.com/dashboard/usage`。
2. 在开发者工具的网络面板里找到 `usage-status?scope=user`。
3. 复制该请求的 Cookie 请求头，只粘贴冒号后面的内容，不要带 `Cookie:` 这几个字。
4. 整段放进 `cookie`。里面的引号要按 JSON 转义。

`cf_clearance` 过期很快，会话本身也会过期。用量又变成「未知」时，按上面的步骤重新复制 Cookie。

### 重要日期与 Pushover

这两项不配也能看台历。

- `ingest.example.json` → `ingest.json`：`token` 是写入重要日期的令牌。
- `pushover.example.json` → `pushover.json`：`user`、`token`，以及早晨摘要的 `morningHour`（0–23，默认 8）。

重要日期发到 `POST /ingest/dates`，请求头 `Authorization: Bearer <令牌>`，正文一行：

```text
2026-12-25 圣诞
12-25 每年 妈妈生日
取消 2026-12-25 圣诞
```

同一天、同一个标题再发一次就是修改。写下之后，如果配置了 Pushover，会回一条「已记下」。Pushover 还会在每天设定的小时发早晨摘要，并在有钟点的日程开始前约 15 分钟提醒一次。

天气、用量和推送去重写在本机数据目录（Windows：`%LOCALAPPDATA%\ScheduleAssistant\`，Linux：`~/.local/share/schedule-assistant/`），不进仓库。

## Windows 运行

需要 Python 3.11+。

```powershell
cd d:\Workspace\raspberry
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
schedule-calendar
```

浏览器打开 `http://127.0.0.1:8787`。停掉时在这个窗口按 Ctrl+C。

## Linux / 树莓派运行

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip fonts-noto-cjk
cd ~/raspberry
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
schedule-calendar
```

浏览器打开 `http://127.0.0.1:8787`。

### 长期开着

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
