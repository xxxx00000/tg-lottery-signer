# TG Lottery Signer — Telegram 定时窗口自动化与签到工具

> **项目声明**
> - **上游基础**：本项目基于开源项目 **[amchii/tg-signer](https://github.com/amchii/tg-signer)**（遵循 BSD-3-Clause 协议，详见 [LICENSE](./LICENSE)）进行二次开发与功能定制。
> - **AI 生成说明**：本仓库在原项目基础上新增的全部定制功能、本地 Web GUI、单元测试、Windows 系统托盘与开机自启模块、PyInstaller EXE 打包脚本以及本说明文档，**全部由 Google Gemini 生成**。

---

## 核心特性

在完整保留 `tg-signer` 原有签到、监控与自动化规则引擎能力的基础上，针对 Telegram 群组、论坛话题与机器人交互自动化场景新增了以下通用能力：

1. **按时间窗口自动上线与休眠**：支持配置 `active_windows`（如 `["09:00-09:15", "20:00-20:15"]` + 自定义时区 `Asia/Shanghai`），仅在目标时段连线监听，非窗口时段自动断开 Telegram 连接休眠。
2. **内联回调按钮自动点击 (`click_inline_button`)**：支持纯文本及带图消息（caption）中的回调按钮匹配与点击、瞬时超时自动重试、弹窗结果与回调链接解析、`include_edited: false` 防重复触发，以及单消息与跨群正则去重（支持按需开启或关闭）。
3. **实时推送 + 窗口内主动轮询双保险**：在监控窗口内除被动接收 MTProto 推送外，支持配置 `poll_interval_seconds` 对目标群组/话题进行轻量轮询兜底（并自动关闭 Kurigram 无用的 `fetch_topics`/`fetch_replies` 阻塞 RPC），即便网络抖动导致推送丢失也能在数秒内捕获新消息并自动去重。
4. **论坛话题精确过滤**：支持 `message_thread_id` / `message_thread_ids`，精准监听指定群组内的特定话题分区。
5. **二维码免验证码登录 & 一键代理导入**：支持 `login --qr` 手机 Telegram 扫码登录；支持自动检测 Windows 系统代理或导入 Clash YAML、v2rayN/Sing-box JSON、`socks5://`/`http://`/`tg://socks` 链接并持久化至 `.signer/proxy.json`。
6. **内置零依赖可视化 Web GUI (`tg-signer gui`)**：
   - 采用零构建 **原生 ES Modules + 无 UI 核心状态/API 层 (`js/core/`) + 语义化 CSS Token** 架构（`tg_signer/gui/static/`），内置 **4 套可实时切换的完整 UI 风格**（**Apple 精致桌面** / **Material 3 动态** / **Nothing 极客工业** / **Spatial 空间玻璃**），每套均支持 **浅色 / 深色 / 跟随系统** 三态切换与 `localStorage` 首屏零闪屏持久化；风格切换器位于 **「系统与设置」** 顶部，各页顶栏仅保留深浅主题切换。
   - 提供 **Proof「编辑即预览」任务工作台**：编辑时并排实时渲染执行流预览（窗口 → 触发 → 过滤 → 动作链），完整覆盖全部 **14 个自动化处理器**、3 类触发器（含复数 `chat_ids` / `message_thread_ids`）、5 类签到动作与监控外部转发，内置草稿未保存拦截、重命名、无障碍确认弹窗及 **结构表单 ↔ 高级 JSON** 双向同步。
   - 内置 Telegram 群组与论坛话题 ID 查询器（只读不抢锁）、代理导入与测速、后台进程启停、开机自启开关以及实时日志面板，仅绑定 `127.0.0.1` 本机访问。
7. **Windows 双单文件 EXE + 系统托盘 + 开机自启**：
   - `TGLotteryTray.exe`：无黑框静默运行，右下角托盘图标三色指示状态（🟢 实时监听中 / 🔵 窗口外休眠 / 🟠 等待代理或重连），**双击托盘图标或右键点击「打开可视化管理界面 (GUI)」**即可在浏览器打开控制台；亦可查看日志、编辑配置、一键开关开机自启或退出。
   - `TGLotterySetup.exe`：中文交互式配置工具（兼作完整 CLI），内置启动 Web GUI、代理导入、扫码登录、查群/话题 ID、后台与自启管理。

---

## 快速上手（Windows EXE 免环境版）

推荐直接从本仓库 **[Releases](../../releases)** 下载以下两个单文件可执行程序，放入同一个空白文件夹：

- `TGLotteryTray.exe`（无黑框托盘常驻监控版）
- `TGLotterySetup.exe`（控制台配置与管理工具）

### 使用步骤

1. **打开可视化管理界面或命令行菜单**
   - 方式 A（推荐）：双击 `TGLotterySetup.exe` → 选择 `1. 打开可视化管理界面 (Web GUI，推荐)`（或在终端执行 `TGLotterySetup.exe gui`），浏览器会自动打开 `http://127.0.0.1:18765/`。
   - 方式 B：如果已运行 `TGLotteryTray.exe`，直接**双击右下角托盘图标**或右键点击 **「打开可视化管理界面 (GUI)」** 即可打开。
2. **配置代理（如需要）**  
   在 Web GUI 的「代理与后台管理」页（或 `TGLotterySetup.exe` 选项 `2`），一键自动检测 Windows 系统代理，或输入本地代理地址（如 `socks5://127.0.0.1:7890`）、粘贴 Clash 配置片段并测速。
3. **扫码登录并查询群组 / 话题 ID**  
   在 `TGLotterySetup.exe` 选择 `3. 扫码登录 & 查看群组 / 话题 ID`，使用手机 Telegram 扫码登录（设置 → 设备 → 链接桌面设备）。登录后即可在 Web GUI「群组与话题查询」页随时一键拉取并复制群组 `chat_id` 与论坛话题 `message_thread_id`。
4. **可视化新建或修改任务**  
   在 Web GUI 总览面板点击模板一键创建 **自动化 (`automation`) / 每日签到 (`signer`) / 消息监控 (`monitor`)** 任务，或在对应分类页通过表单 / JSON 编辑器保存（也可参考 [lottery_config.example.json](./lottery_config.example.json)）。
   - 如需多群同一活动只触发一次，可填写 `dedup_regex`（如 `"#(\\d+)"`）；
   - 如需所有目标群都各自点击一次，将 `dedup_regex` 设为 `null`。
5. **开启后台托盘与开机自启**  
   在 Web GUI「代理与后台管理」页或 `TGLotterySetup.exe` 选项 `4` 中开启开机自启并启动后台托盘；或直接双击 `TGLotteryTray.exe` 运行。

> 详细命令行用法与配置说明也可参考 [README_LOTTERY.md](./README_LOTTERY.md)。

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

# 3. 启动可视化管理界面
tg-signer gui

# 4. 运行后端与前端单元测试
pytest -q
node --test tests/frontend/store_and_schemas.test.mjs tests/frontend/controller.test.mjs

# 5. 自行打包双单文件 EXE（需先 pip install pyinstaller）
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
