# TG Lottery Signer — Telegram 定时窗口自动抽奖工具

> **项目声明**
> - **上游基础**：本项目基于开源项目 **[amchii/tg-signer](https://github.com/amchii/tg-signer)**（遵循 BSD-3-Clause 协议，详见 [LICENSE](./LICENSE)）进行二次开发与功能定制。
> - **AI 生成说明**：本仓库在原项目基础上新增的全部定制功能、单元测试、Windows 系统托盘与开机自启模块、PyInstaller EXE 打包脚本以及本说明文档，**全部由 Google Gemini 生成**。

---

## 核心特性

在完整保留 `tg-signer` 原有签到、监控与自动化规则引擎能力的基础上，针对 Telegram 群组/论坛话题定时抽奖场景新增了以下能力：

1. **按时间窗口自动上线与休眠**：支持配置 `active_windows`（如 `["19:55-20:10", "21:55-22:10"]` + `Asia/Shanghai`），仅在目标时段连线监听，非窗口时段自动断开 Telegram 连接休眠。
2. **内联按钮自动抢点 (`click_inline_button`)**：支持带图消息（caption）中的回调按钮点击、瞬时超时自动重试、弹窗结果与回调链接解析、`include_edited: false` 防重复触发，以及单消息与跨群活动号去重（可选关闭以实现多群同时点击）。
3. **实时推送 + 窗口内主动轮询双保险**：在监控窗口内除被动接收 MTProto 推送外，支持配置 `poll_interval_seconds` 对目标群/话题进行轻量轮询兜底（并自动关闭 Kurigram 无用的 `fetch_topics`/`fetch_replies` 阻塞 RPC），即便网络闪断导致推送丢失也能在数秒内捕获新抽奖消息并自动去重。
4. **论坛话题精确过滤**：支持 `message_thread_id` / `message_thread_ids`，精准监听指定群组内的特定话题分区。
5. **二维码免验证码登录 & 一键代理导入**：支持 `login --qr` 手机 Telegram 扫码登录；支持自动检测 Windows 系统代理或导入 Clash YAML、v2rayN/Sing-box JSON、`socks5://`/`http://`/`tg://socks` 链接并持久化至 `.signer/proxy.json`。
6. **Windows 双单文件 EXE + 系统托盘 + 开机自启**：
   - `TGLotteryTray.exe`：无黑框静默运行，右下角托盘图标三色指示状态（🟢 实时监听中 / 🔵 窗口外休眠 / 🟠 等待代理或重连），右键可查看日志、编辑配置、一键开关开机自启或退出。
   - `TGLotterySetup.exe`：中文交互式配置工具（兼作完整 CLI），一站式完成代理导入、扫码登录、查群/话题 ID、后台与自启管理。

---

## 快速上手（Windows EXE 免环境版）

推荐直接从本仓库 **[Releases](../../releases)** 下载以下两个单文件可执行程序，放入同一个空白文件夹：

- `TGLotteryTray.exe`（无黑框托盘常驻监控版）
- `TGLotterySetup.exe`（控制台配置与管理工具）

### 使用步骤

1. **配置代理（如需要）**  
   双击 `TGLotterySetup.exe` → 选择 `1. 导入 / 检测代理配置`，直接回车自动检测 Windows 系统代理，或输入本地代理地址（如 `socks5://127.0.0.1:7890`）、拖入 Clash/v2rayN 配置文件。
2. **扫码登录并查询群组 / 话题 ID**  
   选择 `2. 扫码登录 & 查看群组 / 话题 ID`，推荐使用手机 Telegram 扫码登录（设置 → 设备 → 链接桌面设备）。登录后终端会列出最近群组与论坛话题 ID，记下目标群组的 `id` 和话题 `message_thread_id`。
3. **创建抽奖规则配置**  
   参考 [lottery_config.example.json](./lottery_config.example.json)，在同目录创建 `.signer\automations\lottery\config.json`，填入你的群组 ID、话题 ID 及监控时间窗口。
   - 若多群共享同一奖池，保留 `"dedup_regex": "活动\\s*#(\\d+)"` 可在某一群成功后跳过其余群；
   - 若希望所有目标群都点击一次，将 `dedup_regex` 设为 `null`。
4. **开启后台托盘与开机自启**  
   在 `TGLotterySetup.exe` 中选择 `3. 后台托盘与开机自启管理` → 选 `1` 开启开机自启并立即后台启动；或直接双击 `TGLotteryTray.exe` 启动托盘监控。

> 详细参数说明与排错指南也可参考 [README_LOTTERY.md](./README_LOTTERY.md)。

---

## 从源码运行与自行打包 EXE

需要 Python 3.10 及以上版本：

```powershell
# 1. 创建并激活虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安装项目与依赖
pip install -e ".[yaml]"
pip install tzdata qrcode pillow pystray pytest pytest-asyncio

# 3. 运行单元测试
pytest -q

# 4. 自行打包双单文件 EXE（需先 pip install pyinstaller）
python -X utf8 packaging\build_exe.py
```

打包完成后将在 `dist\` 与项目根目录生成 `TGLotteryTray.exe` 和 `TGLotterySetup.exe`。

---

## 隐私与安全说明

- **切勿提交或分享敏感文件**：`.signer/`（含个人群组配置、代理与运行状态）、`*.session`、`*.session_string`、`logs/`、`.env` 均已在 `.gitignore` 中忽略，请勿手动上传至公开仓库。
- **EXE 不含账号数据**：Release 中的可执行文件不包含任何个人会话、配置或代理信息，所有运行时数据均保存在 EXE 同目录的本地文件中。
- **自定义 API 凭据（可选）**：如需使用自己在 `my.telegram.org` 申请的 `api_id` / `api_hash`，在运行目录创建 `.env` 文件并写入 `TG_API_ID` 与 `TG_API_HASH` 即可自动读取。

---

## 致谢与开源协议

- 感谢上游项目 **[amchii/tg-signer](https://github.com/amchii/tg-signer)** 及 Telegram 客户端库 **[Kurigram](https://github.com/KurimuzonAkuma/kurigram)**。
- 本项目沿用上游 **[BSD 3-Clause License](./LICENSE)**。
- 上游原版英文文档保留于 [README_EN.md](./README_EN.md)。
