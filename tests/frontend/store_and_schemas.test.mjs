import assert from 'node:assert/strict';
import test from 'node:test';

import {
  HANDLER_DEFS,
  applyChatTargets,
  applyThreadTargets,
  defaultBlankConfig,
  defaultHandlerParams,
  defaultTrigger,
  mergeChatTargets,
  mergeThreadTargets,
  parseFloatOrNull,
  parseIntOrNull,
} from '../../tg_signer/gui/static/js/schemas.js';
import {
  AppStore,
  formatHashRoute,
  parseHashRoute,
} from '../../tg_signer/gui/static/js/store.js';

test('schemas expose all 14 builtin automation handlers', () => {
  assert.equal(HANDLER_DEFS.length, 14);
  for (const def of HANDLER_DEFS) {
    const params = defaultHandlerParams(def.key);
    assert.equal(typeof params, 'object');
    assert.notEqual(params, null);
  }
});

test('numeric parsers preserve explicit zero values', () => {
  assert.equal(parseIntOrNull('0'), 0);
  assert.equal(parseFloatOrNull('0'), 0);
  assert.equal(parseFloatOrNull('0.0'), 0);
  assert.equal(parseIntOrNull(''), null);
  assert.equal(parseFloatOrNull('   '), null);
});

test('plural chat_ids and message_thread_ids are preserved without dropping data', () => {
  const obj = { chat_id: -1001, chat_ids: [-1002, '@demo'], message_thread_id: 10, message_thread_ids: [20, 30] };
  assert.deepEqual(mergeChatTargets(obj), [-1001, -1002, '@demo']);
  assert.deepEqual(mergeThreadTargets(obj), [10, 20, 30]);

  applyChatTargets(obj, '-1005');
  assert.equal(obj.chat_id, -1005);
  assert.equal(obj.chat_ids, undefined);

  applyChatTargets(obj, '-1005, @alpha');
  assert.equal(obj.chat_id, undefined);
  assert.deepEqual(obj.chat_ids, [-1005, '@alpha']);

  applyThreadTargets(obj, '11, 22');
  assert.equal(obj.message_thread_id, undefined);
  assert.deepEqual(obj.message_thread_ids, [11, 22]);
});

test('hash route roundtrip handles task kinds, names, and json mode', () => {
  const route = { view: 'tasks', kind: 'monitor', name: 'alert_1', mode: 'json' };
  const hash = formatHashRoute(route);
  assert.equal(hash, '#tasks/monitor/alert_1?mode=json');
  assert.deepEqual(parseHashRoute(hash), route);
  assert.deepEqual(parseHashRoute('#unknown'), { view: 'overview', kind: 'automation', name: null, mode: 'form' });
});

test('AppStore tracks dirty state, revert, save, and JSON mode sync', () => {
  const store = new AppStore();
  const cfg = defaultBlankConfig('automation');
  store.loadEditorTask({ kind: 'automation', name: 'demo', config: cfg, isNew: false });
  assert.equal(store.state.editor.dirty, false);

  store.updateEditorConfig((draft) => {
    draft.rules[0].triggers.push(defaultTrigger('timer', 2));
  });
  assert.equal(store.state.editor.dirty, true);
  assert.equal(store.state.editor.config.rules[0].triggers.length, 2);

  store.revertEditor();
  assert.equal(store.state.editor.dirty, false);
  assert.equal(store.state.editor.config.rules[0].triggers.length, 1);

  store.setEditorMode('json');
  store.updateJsonDraft(JSON.stringify({ ...cfg, timezone: 'UTC' }, null, 2));
  assert.equal(store.state.editor.dirty, true);
  store.setEditorMode('form');
  assert.equal(store.state.editor.config.timezone, 'UTC');

  store.markEditorSaved('demo', store.state.editor.config);
  assert.equal(store.state.editor.dirty, false);
});
