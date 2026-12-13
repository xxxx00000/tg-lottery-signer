# Telegram 双群定时窗口自动抽奖工具（基于 `amchii/tg-signer` 定制）

本项目基于开源项目 [amchii/tg-signer](https://github.com/amchii/tg-signer) 改造，专门适配 **Telegram 话题群 `💰 每日抽奖`（每晚 20:00 与 22:00 前后）** 的抢点参与场景，重点新增了：

1. **按时间窗口监控（非目标时段自动断线休眠）**：通过 `active_windows`（如 `["19:55-20:10", "21:55-22:10"]` + `"timezone": "Asia/Shanghai"`），仅在抽奖时间点前后几分钟连线监听，其余时间自动断开 Telegram 连接休眠。
2. **毫秒级内联按钮抢点 (`click_inline_button`)**：自动识别带图消息（caption）中的 `🎁 参与抽奖` 内联按钮，调用 `request_callback_answer` 自动点击、解析弹窗提示、支持瞬时超时重试、编辑消息防重触发（`include_edited: false`），以及单消息/跨群活动号去重。
3. **话题（Topic）精确过滤**：支持 `message_thread_id` / `message_thread_ids`，只盯两个群的 `💰 每日抽奖` 分区。
4. **一键导入代理配置 (`import-proxy`)**：支持 Clash/Mihomo `.yaml`、v2rayN/Sing-box `.json`、`tg://socks?...`、`socks5://` / `http://`、`TG_PROXY` `.env` 文件及 Windows 系统代理自动检测，导入后持久化至 `.signer/proxy.json` 并被所有命令自动加载。

---

## 快速上手（Windows 4 步）

### 第 1 步：导入代理配置
双击 `import_proxy.bat`，可选择以下任意一种方式：
- **直接按回车**：自动读取当前 Windows 系统代理（适合 Clash / v2rayN 已开启系统代理的情况）并测试连通性；
- **拖入配置文件**：直接把 Clash 的 `config.yaml`、v2rayN/Sing-box 的 `.json` 或 `.env` 拖进窗口；
- **直接粘贴代理链接**：如 `socks5://127.0.0.1:7890`、`http://127.0.0.1:7890` 或 `tg://socks?...`。

命令行等效操作：
```powershell
.\.venv\Scripts\tg-signer.exe import-proxy --from-system --test
.\.venv\Scripts\tg-signer.exe import-proxy "socks5://127.0.0.1:7890" --test
.\.venv\Scripts\tg-signer.exe import-proxy "C:\path\to\clash.yaml" --test
```

> 说明：`tg://proxy?...` 属于 MTProto 代理协议，Telegram 客户端库 Kurigram 仅支持 SOCKS5/HTTP 代理，如遇到该提示请使用本地代理软件提供的 SOCKS5/HTTP 端口。

---

### 第 2 步：首次登录并查看双群 ID 与话题 ID
双击 `list_groups.bat`（或运行 `.\.venv\Scripts\tg-signer.exe login --qr -n 50`）：
1. 默认推荐选择 **`[1] 手机 Telegram 扫码登录`**（免验证码、不受 `Too many attempts` 频率限制）：打开手机 Telegram → **设置 → 设备 → 链接桌面设备**，扫描终端或自动弹出的 `logs/login_qr.png` 二维码即可（如开启两步验证再输入密码）；也可选择 `[2]` 用手机号验证码登录；
2. 登录成功后会自动打印最近 50 个对话以及论坛群组的话题列表，从中找到你的两个群组与 `💰 每日抽奖` 话题，记下：
   - 两个群组的 `id`（通常以 `-100` 开头，如 `-1001234567890`）
   - 两个群内 `每日抽奖` 分区的 `message_thread_id`（如 `123`、`456`）

> 提示：如需使用自己在 `my.telegram.org` 申请的专属 `api_id` / `api_hash`，在项目根目录新建 `.env` 文件并写入 `TG_API_ID=...` 与 `TG_API_HASH=...` 即可自动读取。

如果某群话题没有完整列出，可在脚本提示时输入该群 `chat_id`，或手动运行：
```powershell
.\.venv\Scripts\tg-signer.exe list-topics --chat_id -1001234567890 -l 50
```

---

### 第 3 步：修改抽奖配置
编辑 `.signer\automations\lottery\config.json`：

1. **填写两个群组的 ID 和话题 ID**：
   - `chat_ids`: 填入你的两个群组 ID（如 `[-1001234567890, -1009876543210]`）
   - `message_thread_ids`: 填入两个群的 `💰 每日抽奖` 话题 ID（如 `[12, 34]`）；若某群未分话题可保持 `null`
   - `from_user_ids`（可选）: 可填入抽奖机器人的 `@用户名` 或数字 ID，防止群友讨论干扰

2. **自定义监控前后几分钟的时间窗口**：
   - `active_windows` 和触发器里的 `time_windows` 默认为 `["19:55-20:10", "21:55-22:10"]`（即每晚 20:00 和 22:00 前 5 分钟到后 10 分钟，北京时间 `Asia/Shanghai`）。
   - 如果想进一步收窄（例如前后 3 分钟），可改为 `["19:57-20:03", "21:57-22:03"]`。

3. **关于双群「共享活动」与「独立抽奖」**：
   - 截图显示规则为「各群共享奖品，每人每期最多中奖一次」，默认配置开启了 `dedup_regex: "活动\\s*#(\\d+)"` 与 `dedup_on_success_only: true`：
     - 当某一群率先抢点成功（如 `活动 #74`），另一个群同活动号会自动跳过，避免无效重复点击；
     - 若第一群点击失败（比如报错/未成功），另一群仍会继续尝试；
   - 如果你的两个群是**各自独立开奖**、两边都要点，只需把 `dedup_regex` 改为 `null` 即可。

4. **可选：自动转发中奖私聊兑换码**：
   - 由于抽奖「满员即开，或最晚 60 分钟后自动开奖」，若希望同时自动收集抽奖机器人的私聊中奖兑换码，可将 `capture_win_code` 规则的 `enabled` 改为 `true`、填入机器人 `@username`，并将 `active_windows` 放宽（如 `["19:55-21:05", "21:55-23:05"]`）或删除顶层 `active_windows` 改为全天连接仅在 `time_windows` 内点击。

---

### 第 4 步：校验并启动
双击 `start_lottery.bat`，程序会自动：
1. 显示当前代理配置；
2. 运行 `tg-signer automation validate lottery` 校验配置；
3. 启动 `tg-signer automation run lottery`：不在时间段内时自动休眠，临近 19:55 / 21:55 自动上线监听并抢点，结果通过「收藏夹（Saved Messages）」私信通知你。

---

### 第 5 步：开机自启与无黑窗后台运行（推荐）
完成上述代理导入、首次登录和配置校验后，双击 **`autostart.bat`** 即可进入开机自启管理菜单：
- **选项 1（开启开机自启）**：将静默启动命令写入当前用户注册表 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\TGLotterySigner`（无需管理员权限），开机后通过 `.venv\Scripts\pythonw.exe` 无黑窗后台运行。
- **无黑窗 + 系统托盘图标**：启动后会在 Windows 右下角任务栏显示托盘图标，一眼可知运行状态（🟢 **绿色**：实时监听窗口中；🔵 **蓝色**：窗口外休眠待机中；🟠 **橙色**：等待代理就绪/异常重连中）。右键托盘图标可直接查看日志、编辑配置、切换开机自启或退出后台监控。
- **开机等待代理就绪**：由于开机后 Clash / v2rayN 客户端往往晚几秒启动，后台守护进程会自动先等待 `.signer/proxy.json` 端口连通（默认最长等待 180 秒），代理就绪后立即进入抽奖时间窗口监听；遇到网络异常退出会自动退避重启。
- **选项 2~5**：支持一键关闭自启、立即后台静默启动、停止后台进程，以及查看 `logs/autostart.log` 和 `logs/tg-signer.log`。

命令行等效操作：
```powershell
# 查看自启与后台进程状态
.\.venv\Scripts\tg-signer.exe autostart status --task lottery

# 开启 / 关闭开机自启
.\.venv\Scripts\tg-signer.exe autostart enable --task lottery
.\.venv\Scripts\tg-signer.exe autostart disable --task lottery --stop

# 手动后台启动 / 停止
.\.venv\Scripts\tg-signer.exe autostart start --task lottery
.\.venv\Scripts\tg-signer.exe autostart stop --task lottery
```

---

## 常见命令速查
```powershell
# 查看/测试当前代理
.\.venv\Scripts\tg-signer.exe import-proxy --show --test

# 清除保存的代理
.\.venv\Scripts\tg-signer.exe import-proxy --clear

# 校验配置
.\.venv\Scripts\tg-signer.exe automation validate lottery

# 运行抽奖自动化
.\.venv\Scripts\tg-signer.exe automation run lottery

# 运行单元测试
.\.venv\Scripts\python.exe -m pytest
```
