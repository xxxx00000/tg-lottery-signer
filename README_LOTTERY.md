# Telegram 定时窗口自动化使用指南（基于 `amchii/tg-signer`）

本文档介绍本项目在 [amchii/tg-signer](https://github.com/amchii/tg-signer) 基础上扩展的通用自动化能力，适用于定时窗口监听、群组/论坛话题过滤、内联按钮自动点击、关键词转发以及 Windows 托盘后台运行等场景。

## 核心扩展能力

1. **按时间窗口监控（非目标时段自动断线休眠）**：通过 `active_windows`（如 `["09:00-09:15", "20:00-20:15"]` + `"timezone": "Asia/Shanghai"`），仅在目标时段连线监听，其余时间自动断开 Telegram 连接休眠；留空则为全天候监控。
2. **内联按钮自动点击 (`click_inline_button`)**：自动识别纯文本或带图消息（caption）中的回调按钮，调用 `request_callback_answer` 自动点击、解析弹窗提示与回调链接、支持瞬时超时重试、编辑消息防重触发（`include_edited: false`），以及单消息或跨群正则去重。
3. **窗口内主动轮询兜底 (`poll_interval_seconds`)**：除实时推送外，可按配置间隔对目标群组/话题轻量轮询兜底并自动去重，防止网络闪断漏消息。
4. **论坛话题精确过滤**：支持 `message_thread_id` / `message_thread_ids`，精准定位指定话题分区。
5. **一键导入代理配置 (`import-proxy`)**：支持 Clash/Mihomo `.yaml`、v2rayN/Sing-box `.json`、`tg://socks?...`、`socks5://` / `http://`、`TG_PROXY` `.env` 文件及 Windows 系统代理自动检测，持久化至 `.signer/proxy.json`。
6. **内置本地 Web GUI (`tg-signer gui`)**：可视化新增与管理 `automation` / `signer` / `monitor` 全部三类任务，支持群组/话题 ID 查询、代理测速与实时日志查看。

---

## 快速上手

### 第 1 步：导入代理配置（如需要）
运行 `TGLotterySetup.exe`（或 `import_proxy.bat`），支持自动检测 Windows 系统代理、导入 Clash/v2rayN 配置文件或粘贴 `socks5://127.0.0.1:7890`。

命令行等效操作：
```powershell
tg-signer import-proxy --from-system --test
tg-signer import-proxy "socks5://127.0.0.1:7890" --test
tg-signer import-proxy "C:\path\to\clash.yaml" --test
```

> 说明：`tg://proxy?...` 属于 MTProto 代理协议，Kurigram 仅支持 SOCKS5/HTTP 代理，请使用本地代理软件提供的 SOCKS5/HTTP 端口。

### 第 2 步：扫码登录并查看群组 / 话题 ID
运行 `tg-signer login --qr -n 50`（或在 `TGLotterySetup.exe` 中选择扫码登录）：
1. 打开手机 Telegram → **设置 → 设备 → 链接桌面设备**，扫描终端或自动打开的 `logs/login_qr.png` 二维码即可；
2. 登录后会打印最近对话与论坛群组的话题 ID，也可随后在 Web GUI「群组与话题查询」页一键复制 `chat_id` 与 `message_thread_id`。

如需单独查询某群话题列表：
```powershell
tg-signer list-topics --chat_id -1001111111111 -l 50
```

### 第 3 步：通过 Web GUI 或 JSON 配置任务
推荐使用 `tg-signer gui`（或双击托盘图标）在浏览器中新建和编辑任务，也可参考 [lottery_config.example.json](./lottery_config.example.json) 手动编辑 `.signer/automations/<任务名>/config.json`：
- `active_windows` & `timezone`：自定义生效时间窗口与时区；
- `poll_interval_seconds`：建议在窗口模式下设为 `3.0` 秒作为推送断连兜底；
- `dedup_regex`：填写正则时可对多群相同活动编号自动去重，设为 `null` 则每个匹配群组均会点击。

### 第 4 步：开机自启与无黑窗托盘后台运行
在 Web GUI「代理与后台管理」页或命令行管理后台托盘任务：
```powershell
# 查看自启与后台进程状态
tg-signer autostart status --task <任务名>

# 开启 / 关闭 Windows 开机自启（写入 HKCU\...\Run，无需管理员权限）
tg-signer autostart enable --task <任务名>
tg-signer autostart disable --task <任务名> --stop

# 立即后台静默启动 / 停止
tg-signer autostart start --task <任务名>
tg-signer autostart stop --task <任务名>
```

启动后任务栏右下角会显示三色状态图标：🟢 实时监听中、🔵 窗口外休眠中、🟠 等待代理就绪或异常重连中。双击或右键托盘图标可直接打开 Web GUI、查看日志、编辑配置或退出。
