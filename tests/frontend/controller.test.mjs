import assert from 'node:assert/strict';
import test from 'node:test';

import { createApiClient } from '../../tg_signer/gui/static/js/core/api.js';
import { createAppController } from '../../tg_signer/gui/static/js/core/controller.js';
import {
  STYLE_KEY,
  THEME_KEY,
  VALID_STYLES,
  createMemoryStorage,
  getThemeColor,
  loadPreferences,
  resolveEffectiveTheme,
} from '../../tg_signer/gui/static/js/core/preferences.js';
import { defaultBlankConfig } from '../../tg_signer/gui/static/js/core/schemas.js';
import { AppStore } from '../../tg_signer/gui/static/js/core/store.js';

function createFakeTimers() {
  let seq = 0;
  const timeouts = new Map();
  const intervals = new Map();
  return {
    timeouts,
    intervals,
    setTimeout(fn) {
      const id = ++seq;
      timeouts.set(id, fn);
      return id;
    },
    clearTimeout(id) {
      timeouts.delete(id);
    },
    setInterval(fn) {
      const id = ++seq;
      intervals.set(id, fn);
      return id;
    },
    clearInterval(id) {
      intervals.delete(id);
    },
    async runIntervals() {
      for (const fn of [...intervals.values()]) await fn();
    },
  };
}

function createFakeFetch(routes) {
  const calls = [];
  const fn = async (path, opts = {}) => {
    calls.push({ path, method: opts.method || 'GET', body: opts.body ? JSON.parse(opts.body) : undefined });
    const key = `${opts.method || 'GET'} ${path}`;
    const handler = routes[key] || routes[path];
    if (!handler) {
      return {
        ok: false,
        status: 404,
        json: async () => ({ ok: false, error: `missing fake route: ${key}` }),
      };
    }
    const data = typeof handler === 'function' ? handler(opts) : handler;
    return {
      ok: true,
      status: 200,
      json: async () => ({ ok: true, data }),
    };
  };
  return { fn, calls };
}

test('preferences validate style/theme and compute theme-color for all 4x2 combinations', () => {
  const storage = createMemoryStorage({ [STYLE_KEY]: 'invalid', [THEME_KEY]: 'bad' });
  const loaded = loadPreferences(storage);
  assert.deepEqual(loaded, { themePref: 'system', uiStyle: 'apple', sidebarCollapsed: false });
  assert.equal(resolveEffectiveTheme('system', true), 'dark');
  assert.equal(resolveEffectiveTheme('system', false), 'light');
  assert.equal(resolveEffectiveTheme('dark', false), 'dark');

  for (const style of VALID_STYLES) {
    assert.match(getThemeColor(style, 'light'), /^#[0-9a-f]{6}$/i);
    assert.match(getThemeColor(style, 'dark'), /^#[0-9a-f]{6}$/i);
  }
});

test('controller switches uiStyle, themePref, and sidebarCollapsed with persistence', () => {
  const storage = createMemoryStorage();
  const applied = [];
  let sysDark = false;
  const store = new AppStore();
  const ctrl = createAppController({
    store,
    api: createApiClient(createFakeFetch({}).fn),
    storage,
    getSystemDark: () => sysDark,
    uiPort: { applyAppearance: (a) => applied.push(a) },
  });

  ctrl.setUiStyle('nothing');
  assert.equal(store.state.uiStyle, 'nothing');
  assert.equal(storage.getItem(STYLE_KEY), 'nothing');

  ctrl.setThemePref('dark');
  assert.equal(store.state.resolvedTheme, 'dark');
  assert.equal(storage.getItem(THEME_KEY), 'dark');

  ctrl.setThemePref('system');
  sysDark = true;
  ctrl.handleSystemThemeChange();
  assert.equal(store.state.resolvedTheme, 'dark');

  ctrl.toggleSidebar();
  assert.equal(store.state.sidebarCollapsed, true);
  assert.equal(storage.getItem('app-sidebar-collapsed'), '1');
  assert.ok(applied.length >= 4);
  ctrl.dispose();
});

test('controller handles bootstrap, dirty guard, save, rename, delete, and log timer disposal', async () => {
  const cfg = defaultBlankConfig('automation');
  const timers = createFakeTimers();
  let confirmReply = false;
  const hashes = [];

  const { fn: fetchFn, calls } = createFakeFetch({
    'GET /api/overview': { task_counts: { automation: 1, signer: 0, monitor: 0 }, tasks: [], autostart: {}, proxy: {} },
    'GET /api/templates': { tpl_1: { kind: 'automation', title: 'Template', suggested_name: 't1', config: cfg } },
    'GET /api/tasks?kind=automation': [{ name: 'demo', kind: 'automation' }],
    'GET /api/tasks/automation/demo': { name: 'demo', config: cfg },
    'POST /api/tasks/automation/demo': () => ({ name: 'demo', config: cfg, path: 'automation/demo/config.json' }),
    'POST /api/tasks/automation/demo/rename': () => ({ name: 'renamed', config: cfg }),
    'DELETE /api/tasks/automation/renamed': { deleted: true },
    'GET /api/logs?file=autostart.log&lines=150': { path: 'logs/autostart.log', content: 'ok', line_count: 1, total_lines: 1, exists: true },
  });

  const store = new AppStore({ view: 'overview', kind: 'automation', name: null, mode: 'form' });
  const ctrl = createAppController({
    store,
    api: createApiClient(fetchFn),
    storage: createMemoryStorage(),
    timers,
    uiPort: {
      confirm: async () => confirmReply,
      syncHash: (h) => hashes.push(h),
    },
  });

  await ctrl.bootstrap();
  assert.equal(store.state.overview.task_counts.automation, 1);

  await ctrl.navigate({ view: 'tasks', kind: 'automation', name: 'demo', mode: 'form' });
  assert.equal(store.state.editor.name, 'demo');
  assert.equal(store.state.editor.dirty, false);

  ctrl.updateName('demo_edited');
  assert.equal(store.state.editor.dirty, true);

  // Dirty guard cancels navigation when user declines
  const blocked = await ctrl.navigate({ view: 'logs' });
  assert.equal(blocked, false);
  assert.equal(store.state.route.view, 'tasks');

  // Allow save then rename
  ctrl.updateName('demo');
  assert.equal(await ctrl.saveCurrentTask(), true);
  assert.equal(store.state.editor.dirty, false);

  confirmReply = 'renamed';
  assert.equal(await ctrl.promptRenameTask(), true);
  assert.equal(store.state.editor.originalName, 'renamed');

  // Logs auto-refresh starts interval and stops on route leave / dispose
  await ctrl.navigate({ view: 'logs' });
  ctrl.setLogAutoRefresh(true);
  assert.equal(timers.intervals.size, 1);
  await timers.runIntervals();
  await ctrl.navigate({ view: 'overview' });
  assert.equal(timers.intervals.size, 0);

  ctrl.dispose();
  assert.equal(timers.intervals.size, 0);
  assert.ok(calls.some((c) => c.path.includes('/rename')));
});

test('controller surfaces inline loading/error status and notices cleanly', async () => {
  const timers = createFakeTimers();
  const { fn: fetchFn } = createFakeFetch({
    'POST /api/tasks/automation/check/validate': () => {
      throw new Error('boom');
    },
  });
  const store = new AppStore();
  const ctrl = createAppController({
    store,
    api: createApiClient(fetchFn),
    storage: createMemoryStorage(),
    timers,
  });

  const ok = await ctrl.validateCurrentTask();
  assert.equal(ok, false);
  assert.equal(store.state.editor.status.type, 'err');
  assert.equal(store.state.lastStatus.type, 'err');
  assert.equal(store.state.notices.length, 1);

  // Duplicate identical errors coalesce and stack stays capped at 2.
  ctrl.toast('same error', 'err');
  ctrl.toast('same error', 'err');
  ctrl.toast('second error', 'err');
  assert.equal(store.state.notices.length, 2);
  assert.equal(store.state.notices[1].message, 'second error');
  ctrl.dispose();
});
