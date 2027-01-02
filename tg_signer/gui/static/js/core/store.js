/** Unidirectional headless state store with routing, appearance prefs, notices, and draft tracking. */

import { DEFAULT_STYLE, DEFAULT_THEME, normalizeThemePref, normalizeUiStyle } from './preferences.js';
import { deepClone, defaultBlankConfig, stableSerialize } from './schemas.js';

export const VALID_VIEWS = ['overview', 'tasks', 'dialogs', 'system', 'logs'];
export const VALID_KINDS = ['automation', 'signer', 'monitor'];

export function parseHashRoute(hashStr = '') {
  const clean = String(hashStr || '').replace(/^#\/?/, '');
  if (!clean) return { view: 'overview', kind: 'automation', name: null, mode: 'form' };

  const [pathPart, queryPart = ''] = clean.split('?');
  const segs = pathPart.split('/').filter(Boolean).map(decodeURIComponent);
  const params = new URLSearchParams(queryPart);
  const mode = params.get('mode') === 'json' ? 'json' : 'form';

  const head = segs[0] || 'overview';
  if (head === 'tasks') {
    const kind = VALID_KINDS.includes(segs[1]) ? segs[1] : 'automation';
    const name = segs[2] || null;
    return { view: 'tasks', kind, name, mode };
  }
  if (VALID_VIEWS.includes(head)) {
    return { view: head, kind: 'automation', name: null, mode: 'form' };
  }
  return { view: 'overview', kind: 'automation', name: null, mode: 'form' };
}

export function formatHashRoute(route) {
  if (!route || route.view === 'overview') return '#overview';
  if (route.view === 'tasks') {
    const kind = VALID_KINDS.includes(route.kind) ? route.kind : 'automation';
    const base = route.name
      ? `#tasks/${encodeURIComponent(kind)}/${encodeURIComponent(route.name)}`
      : `#tasks/${encodeURIComponent(kind)}`;
    return route.mode === 'json' ? `${base}?mode=json` : base;
  }
  return `#${encodeURIComponent(route.view)}`;
}

export function createInitialState(initialRoute = null, prefs = {}) {
  const route = initialRoute || { view: 'overview', kind: 'automation', name: null, mode: 'form' };
  return {
    route,
    uiStyle: normalizeUiStyle(prefs.uiStyle || DEFAULT_STYLE),
    themePref: normalizeThemePref(prefs.themePref || DEFAULT_THEME),
    resolvedTheme: prefs.resolvedTheme === 'dark' ? 'dark' : 'light',
    sidebarCollapsed: Boolean(prefs.sidebarCollapsed),
    loading: {
      overview: false,
      tasks: false,
      dialogs: false,
      proxy: false,
      autostart: false,
      logs: false,
    },
    overview: null,
    templates: {},
    tasks: [],
    dialogs: [],
    dialogsLoaded: false,
    proxy: null,
    autostart: null,
    logs: {
      file: 'autostart.log',
      lines: 150,
      filter: '',
      autoRefresh: false,
      autoScroll: true,
      path: '',
      content: '',
      total: 0,
      count: 0,
      exists: false,
    },
    editor: {
      kind: route.kind || 'automation',
      originalName: null,
      name: '',
      isNew: true,
      mode: route.mode || 'form',
      config: defaultBlankConfig(route.kind || 'automation'),
      jsonDraft: '',
      savedSnapshot: '',
      dirty: false,
      status: { type: '', message: '' },
      busy: false,
    },
    lastStatus: { type: '', message: '', ts: 0 },
    notices: [],
    confirmModal: null,
    // Kept for backwards compatibility with any caller checking state.toasts
    toasts: [],
  };
}

export class AppStore {
  constructor(initialRoute = null, prefs = {}) {
    this.state = createInitialState(initialRoute, prefs);
    this._listeners = new Set();
    this._noticeSeq = 0;
  }

  subscribe(fn) {
    this._listeners.add(fn);
    return () => this._listeners.delete(fn);
  }

  notify(reason = 'update') {
    for (const fn of this._listeners) fn(this.state, reason);
  }

  setRoute(nextRoute, { silent = false } = {}) {
    this.state.route = { ...this.state.route, ...nextRoute };
    if (!silent) this.notify('route');
  }

  setAppearance({ uiStyle, themePref, resolvedTheme }, { silent = false } = {}) {
    if (uiStyle !== undefined) this.state.uiStyle = normalizeUiStyle(uiStyle);
    if (themePref !== undefined) this.state.themePref = normalizeThemePref(themePref);
    if (resolvedTheme !== undefined) {
      this.state.resolvedTheme = resolvedTheme === 'dark' ? 'dark' : 'light';
    }
    if (!silent) this.notify('appearance');
  }

  setSidebarCollapsed(collapsed, { silent = false } = {}) {
    this.state.sidebarCollapsed = Boolean(collapsed);
    if (!silent) this.notify('sidebar');
  }

  setLoading(key, flag, { silent = false } = {}) {
    if (key in this.state.loading) {
      this.state.loading[key] = Boolean(flag);
      if (!silent) this.notify('loading');
    }
  }

  setOverview(ov, { silent = false } = {}) {
    this.state.overview = ov;
    if (ov) {
      this.state.proxy = ov.proxy;
      this.state.autostart = ov.autostart;
    }
    if (!silent) this.notify('overview');
  }

  setTemplates(templates, { silent = false } = {}) {
    this.state.templates = templates || {};
    if (!silent) this.notify('templates');
  }

  setTasks(items, { silent = false } = {}) {
    this.state.tasks = Array.isArray(items) ? items : [];
    if (!silent) this.notify('tasks');
  }

  setDialogs(rows, { silent = false } = {}) {
    this.state.dialogs = Array.isArray(rows) ? rows : [];
    this.state.dialogsLoaded = true;
    if (!silent) this.notify('dialogs');
  }

  setProxy(proxyData, { silent = false } = {}) {
    this.state.proxy = proxyData;
    if (this.state.overview) this.state.overview.proxy = proxyData;
    if (!silent) this.notify('proxy');
  }

  setAutostart(autoData, { silent = false } = {}) {
    this.state.autostart = autoData;
    if (this.state.overview) this.state.overview.autostart = autoData;
    if (!silent) this.notify('autostart');
  }

  setLogsPayload(data, { silent = false } = {}) {
    this.state.logs.path = data.path || '';
    this.state.logs.content = data.content || '';
    this.state.logs.count = data.line_count || 0;
    this.state.logs.total = data.total_lines || 0;
    this.state.logs.exists = Boolean(data.exists);
    if (!silent) this.notify('logs');
  }

  updateLogsPrefs(patch) {
    Object.assign(this.state.logs, patch);
    this.notify('logs-prefs');
  }

  setLastStatus(type, message, { silent = false } = {}) {
    this.state.lastStatus = { type: type || '', message: message || '', ts: Date.now() };
    if (!silent) this.notify('status');
  }

  pushNotice({ message, type = 'info', ts = Date.now() }) {
    const text = String(message || '');
    const deduped = this.state.notices.filter((n) => !(n.type === type && n.message === text));
    const notice = { id: ++this._noticeSeq, type, message: text, ts };
    this.state.notices = [...deduped.slice(-1), notice];
    this.state.toasts = this.state.notices;
    this.state.lastStatus = { type, message: notice.message, ts };
    this.notify('notice');
    return notice;
  }

  dismissNotice(id) {
    this.state.notices = this.state.notices.filter((n) => n.id !== id);
    this.state.toasts = this.state.notices;
    this.notify('notice');
  }

  clearNotices() {
    this.state.notices = [];
    this.state.toasts = [];
    this.notify('notice');
  }

  setEditorBusy(busy) {
    this.state.editor.busy = Boolean(busy);
    this.notify('editor');
  }

  loadEditorTask({ kind, name, config, isNew = false, mode = 'form' }) {
    const cloned = deepClone(config);
    const snapshot = stableSerialize({ name: name || '', config: cloned });
    this.state.editor = {
      kind,
      originalName: isNew ? null : name,
      name: name || '',
      isNew,
      mode,
      config: cloned,
      jsonDraft: JSON.stringify(cloned, null, 2),
      savedSnapshot: snapshot,
      dirty: isNew && Boolean(name),
      status: { type: '', message: '' },
      busy: false,
    };
    this.notify('editor');
  }

  updateEditorName(nextName) {
    this.state.editor.name = nextName;
    this._recomputeDirty();
    this.notify('editor-dirty');
  }

  updateEditorConfig(mutator, { rerender = true } = {}) {
    mutator(this.state.editor.config);
    this.state.editor.jsonDraft = JSON.stringify(this.state.editor.config, null, 2);
    this._recomputeDirty();
    this.notify(rerender ? 'editor-preview' : 'editor-dirty');
  }

  updateJsonDraft(rawText) {
    this.state.editor.jsonDraft = rawText;
    try {
      const parsed = JSON.parse(rawText);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        this.state.editor.config = parsed;
        this.state.editor.status = { type: '', message: '' };
      }
    } catch {
      this.state.editor.dirty = true;
      this.notify('editor-dirty');
      return;
    }
    this._recomputeDirty();
    this.notify('editor-preview');
  }

  setEditorMode(mode) {
    if (mode === 'form' && this.state.editor.mode === 'json') {
      const parsed = JSON.parse(this.state.editor.jsonDraft);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('JSON 顶层必须是对象');
      }
      this.state.editor.config = parsed;
    } else if (mode === 'json') {
      this.state.editor.jsonDraft = JSON.stringify(this.state.editor.config, null, 2);
    }
    this.state.editor.mode = mode;
    this.state.route.mode = mode;
    this.notify('editor');
  }

  setEditorStatus(type, message) {
    this.state.editor.status = { type, message };
    this.notify('editor-status');
  }

  markEditorSaved(savedName, normalizedConfig) {
    const cloned = deepClone(normalizedConfig);
    this.state.editor.name = savedName;
    this.state.editor.originalName = savedName;
    this.state.editor.isNew = false;
    this.state.editor.config = cloned;
    this.state.editor.jsonDraft = JSON.stringify(cloned, null, 2);
    this.state.editor.savedSnapshot = stableSerialize({ name: savedName, config: cloned });
    this.state.editor.dirty = false;
    this.state.route.name = savedName;
    this.notify('editor');
  }

  revertEditor() {
    if (!this.state.editor.savedSnapshot) return;
    const saved = JSON.parse(this.state.editor.savedSnapshot);
    this.state.editor.name = saved.name;
    this.state.editor.config = deepClone(saved.config);
    this.state.editor.jsonDraft = JSON.stringify(saved.config, null, 2);
    this.state.editor.dirty = false;
    this.state.editor.status = { type: '', message: '' };
    this.notify('editor');
  }

  _recomputeDirty() {
    const current = stableSerialize({
      name: this.state.editor.name,
      config: this.state.editor.config,
    });
    this.state.editor.dirty = current !== this.state.editor.savedSnapshot;
  }
}
