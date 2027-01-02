# Domain Glossary

Canonical vocabulary for `tg-signer` architecture, specs, tests, and UI copy.

- **Task**: A named, persisted configuration under `.signer/<kind_dir>/<task_name>/config.json` (or `.yaml`/`.yml` for automation). Kinds are `automation`, `signer`, and `monitor`.
- **TaskStore**: The single filesystem repository module responsible for safe task-name validation, atomic persistence, JSON/YAML loading, V1/V2/V3 migration, validation, renaming, export, and import across all three task kinds.
- **Active Window**: A recurring `HH:MM-HH:MM` interval evaluated in a configured timezone (cross-midnight and full-day supported) controlling when an automation worker connects to Telegram versus sleeps disconnected.
- **ClientManager**: An explicit, instance-scoped coordinator managing Kurigram `Client` caching, per-`(account, event_loop)` reference counts and locks, shared login bootstrap, QR login, and rate-limited `FloodWait`-aware RPC execution.
- **Worker**: A long-running or one-shot task executor consuming a `ClientManager` and `TaskStore`: `UserSigner`, `UserMonitor`, or `UserAutomation`.
- **Matcher**: Pure in-process predicate evaluator for chat ID / case-insensitive `@username`, forum `message_thread_id`, sender IDs / `me` / `self`, active time windows, and text rules (`exact`, `contains`, `regex`, `all`).
- **ActivityDedupStore**: Instance-scoped, bounded deduplication tracker guarding per-message (`chat_id:msg_id`) and cross-group regex (`activity_id`) handler executions without process-global locks or unbounded memory.
- **ExternalForwarder**: Stateless transport adapter dispatching matched messages to external UDP sockets or HTTP POST webhooks without mutating caller headers.
- **ProxyConfig**: Normalized `socks5` / `socks4` / `http` proxy specification parsed from URLs, `tg://socks`, Clash YAML, v2rayN/Sing-box/Xray JSON, `.env`, or Windows system/local port fallback probing, verified with RFC 1928/1929 handshake for SOCKS5.
- **ProcessControl**: Daemon lifecycle module managing PID files (with process creation/command verification), graceful `.stop` signal files, and detached process spawning.
- **RegistryAdapter**: Narrow seam wrapping Windows `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` autostart registration (production `winreg` adapter and in-memory test fake).
- **Signal Pipeline Preview**: The read-only live diagram inside the Web GUI `proof` workspace translating a draft task configuration into its runtime flow (window → trigger → filter → actions).
