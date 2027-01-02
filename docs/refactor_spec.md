# v2.0 Refactoring Specification

## Problem Statement

Organic feature growth left `tg-signer` with oversized modules mixing unrelated concerns (`core.py`, `cli/signer.py`, `automation/engine.py`, `automation/handlers.py`, `gui/static/index.html`), duplicated config/window/formatting/log-tail helpers, process-global mutable locks and deduplication caches, a circular import between daemon and tray modules, 12 confirmed runtime/security bugs, and a single-file Web GUI exposing only 4 of 14 automation handlers with inline `onclick` escaping flaws and no unsaved-draft protection.

## Solution

Refactor the codebase around cohesive deep modules with explicit interfaces and seams while keeping 100% compatibility with existing CLI commands, aliases, JSON/YAML config schemas, SQLite record schemas, Windows Registry autostart keys, and dual single-file EXEs. Fix all 12 audited bugs test-first using vertical TDD slices. Replace the monolithic Web GUI with a zero-build modular frontend (`ES Modules` + semantic CSS tokens) following a `proof` workspace layout ("edits beside their effect") and high-contrast Light/Dark dual themes (**Drafting Paper** / **Graphite Instrument**).

## User Stories

1. As a desktop user, I want to create, validate, edit, rename, and delete `automation`, `signer`, and `monitor` tasks in a local Web GUI with lossless switching between structured forms and JSON.
2. As an automation user, I want form editors for all 14 builtin handlers, all 3 trigger types (`message`, `timer`, `startup`), plural `chat_ids`/`message_thread_ids`, `time_windows`, `timezone`, and complete `click_inline_button` retry/dedup/keyword options.
3. As an automation user, I want a live Signal Pipeline Preview synchronized beside the inspector showing window → trigger → filter → action execution order, plus clear Saved / Draft / Error status.
4. As a user editing tasks, I want unsaved-draft warnings on navigation/unload and an accessible confirmation dialog before destructive deletions or clearing proxy settings.
5. As a proxy user, I want URL, `tg://socks`, Clash YAML, v2rayN/Sing-box/Xray JSON, `.env`, Windows registry, and disabled-proxy local port fallback detection with RFC 1928/1929 SOCKS5 handshake checks and daemon hot-reload.
6. As a background daemon user, I want automatic window sleep/wake, exponential backoff reset after healthy runs, PID identity verification, orphan task cleanup on retries, and tray editing that respects `.yaml`/`.yml` configs.
7. As a forum/multi-group user, I want read-only dialog and forum topic ID fetching that avoids lock conflicts with running daemons and avoids event-loop lock leaks across repeated HTTP requests.
8. As a log inspection user, I want chunked backward tailing, source switching, keyword filtering, pauseable auto-scroll, and polling that stops immediately when leaving the logs view.
9. As a desktop user, I want Light / Dark / System themes persisted in `localStorage("app-theme")` with zero FOUC, high contrast in both appearances, monochrome vector icons, and `tabular-nums`.
10. As a keyboard and assistive-tech user, I want a skip link, hierarchical headings, semantic buttons/labels, `:focus-visible` focus rings, `aria-live` feedback, `prefers-reduced-motion` support, and proper native `<select>` dark-mode colors.
11. As a CLI user, I want all existing commands and aliases preserved, with local-only commands (`list`, `export`, `import`, `validate`, `init`) executing without instantiating a Telegram client.
12. As a maintainer, I want zero module-global mutable client/dedup locks, no circular imports, one canonical `TaskStore`, and fast unit/contract tests running cleanly offline (Python `pytest` + Node `node --test`).

## Implementation Decisions

- **Deep module seams**:
  - `tg_signer/common/`: `time_windows`, `formatting` (`SafeFormatDict` + template rendering), `log_reader` (backward chunk tailing), `atomic_io` (temp file + `os.replace`).
  - `tg_signer/storage/task_store.py`: canonical `TaskStore` for all 3 task kinds with safe name validation, atomic writes, JSON+YAML reading, V1/V2/V3 migrations, validation, rename, export, and import (`create_if_missing=False` by default).
  - `tg_signer/client/manager.py`: explicit `ClientManager` owning per-`(account_key, event_loop)` locks/refcounts, login bootstrap cache, QR login, `call_api()` throttling/FloodWait retries, and read-only `fetch_dialogs()`.
  - `tg_signer/integrations/forwarders.py`: pure UDP/HTTP webhook adapters that copy headers without mutation and emit valid JSON payloads; fix `ai_tools.has_config()` (`or` instead of `and`).
  - `tg_signer/automation/matcher.py` & `tg_signer/automation/dedup.py`: unified case-insensitive `@username` matching, `re.error` guards, `from_user=None` handling, and bounded instance-scoped `ActivityDedupStore` without `id(loop)` lock keys.
  - `tg_signer/runtime/`: `registry.py` (`RegistryAdapter` seam), `process.py` (`ProcessControl` with PID identity check + stop file), `daemon.py` (healthy-run backoff reset + injected tray factory), `tray.py` (no circular import, supports `.yaml`/`.yml`).
  - `tg_signer/cli/`: slimmed command modules using shared `task_cli.py` helpers over `TaskStore`.
  - `tg_signer/gui/`: `server.py` (adds `Host` header validation, explicit port conflict handling, fixes `proxy_wait=0`), `service.py` (thin composition over `TaskStore`, `log_reader`, `proxy_import`, `ProcessControl`, `ClientManager`), and zero-build ES Modules under `static/`.
- **Compatibility facades**: keep `tg_signer/core.py`, `tg_signer/autostart.py`, `tg_signer/tray.py`, `tg_signer/proxy_import.py` importing and re-exporting public symbols so existing callers and packaging entries continue to work seamlessly.
- **Bug fixes bundled**: all 12 audited bugs enumerated in the approved plan (`get_client` `workdir`, loop-scoped locks, `normal_run` duplicate handlers, `from_user=None`, `http_api_callback` header mutation/JSON serialization, case-insensitive `_match_chat`, `re.error`/`rule_value=None` guards, `timeout=0`/`retry_interval_seconds=0` & `message_thread_id` & rate-limiting in automation handlers, `backoff` reset + PID reuse + `.yaml` tray edit, `Host` check + `proxy_wait=0` + chunked log tail, frontend XSS/escaping + plural fields + dirty guard + `openTaskFromDashboard` race + `logTimer` leak, `ai_tools.has_config()`).
- **Minimal security patch in legacy NiceGUI WebUI**: add `validate_task_name()` path traversal guard to `tg_signer/webui/data.py` while keeping NiceGUI UI frozen.

## Testing Decisions

Tests assert observable behavior through public interfaces (never internals or mocked collaborators behind the seam):
1. `TaskStore` seam (`tmp_path` filesystem)
2. `ClientManager` + `TelegramServer` offline TL seam
3. `UserAutomation` / `UserSigner` / `UserMonitor` engine seam (windowing, matching, 14 handlers, dedup, `ExternalForwarder`)
4. `ProxyConfig`, `ProcessControl`, and in-memory `RegistryAdapter` seam
5. `LocalGuiServer` live loopback HTTP contract seam (`port=0`)
6. Frontend pure JS seam (`node --test` against `store.js`, `schemas.js`, `json_sync.js`) + live dual-theme browser QA

## Out of Scope

- Reading, modifying, or committing `.signer/`, `*.session*`, `.env`, or `logs/`.
- Breaking CLI command names, JSON/YAML config formats, or SQLite `data.sqlite3` schemas.
- Adding Node/npm build steps or CDN runtime dependencies.
- Pushing to GitHub or publishing Releases unless explicitly requested later.
