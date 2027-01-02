/** Thin browser bootstrapper: binds storage/timers/events to headless AppController and polymorphic shell. */

import { api } from './core/api.js';
import { createAppController } from './core/controller.js';
import { getThemeColor, loadPreferences } from './core/preferences.js';
import { AppStore, parseHashRoute } from './core/store.js';
import { copyToClipboard, replaceContent } from './dom.js';
import { setDefaultIconStroke } from './icons.js';
import { renderFeedbackRegion } from './ui/feedback.js';
import { showConfirmModal } from './ui/modal.js';
import { getPageTitle, renderAppShell } from './ui/shell.js';
import { getStyleDef } from './ui/style_registry.js';
import { renderDialogsView } from './views/dialogs.js';
import { patchLogOutput, renderLogsView } from './views/logs.js';
import { renderOverviewView } from './views/overview.js';
import { renderSystemView } from './views/system.js';
import { renderTasksView, syncDirtyControls, updateStatusBanner } from './views/tasks.js';

const initialPrefs = loadPreferences(window.localStorage);
const getSystemDark = () => Boolean(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);

const store = new AppStore(parseHashRoute(window.location.hash), {
  ...initialPrefs,
  resolvedTheme:
    initialPrefs.themePref === 'system' ? (getSystemDark() ? 'dark' : 'light') : initialPrefs.themePref,
});

let renderScheduled = false;

function applyAppearanceToDom({ uiStyle, themePref, resolvedTheme, sidebarCollapsed }) {
  const root = document.documentElement;
  root.dataset.style = uiStyle;
  root.dataset.theme = resolvedTheme;
  root.dataset.themePref = themePref;
  root.dataset.sidebar = sidebarCollapsed ? 'collapsed' : 'expanded';
  const meta = document.getElementById('themeColorMeta');
  if (meta) meta.setAttribute('content', getThemeColor(uiStyle, resolvedTheme));
  setDefaultIconStroke(getStyleDef(uiStyle).iconStroke);
}

const ctx = createAppController({
  store,
  api,
  storage: window.localStorage,
  getSystemDark,
  uiPort: {
    confirm: (opts) => showConfirmModal(opts, store.state.uiStyle),
    applyAppearance: applyAppearanceToDom,
    syncHash: (hash) => {
      if (window.location.hash !== hash) window.history.replaceState(null, '', hash);
    },
    focusTaskName: () => document.getElementById('taskNameInput')?.focus(),
    patchLogs: (state) => patchLogOutput(state),
    syncDirty: (dirty, busy) => syncDirtyControls(dirty, busy),
    updateStatusBanner: (status) => updateStatusBanner(document.getElementById('editorStatusMount'), status),
    copyText: copyToClipboard,
  },
});

function renderApp() {
  const root = document.getElementById('app');
  if (!root) return;
  const st = store.state;
  setDefaultIconStroke(getStyleDef(st.uiStyle).iconStroke);

  let viewEl;
  if (st.route.view === 'overview') viewEl = renderOverviewView(st, ctx);
  else if (st.route.view === 'tasks') viewEl = renderTasksView(st, ctx);
  else if (st.route.view === 'dialogs') viewEl = renderDialogsView(st, ctx);
  else if (st.route.view === 'system') viewEl = renderSystemView(st, ctx);
  else viewEl = renderLogsView(st, ctx);

  replaceContent(root, renderAppShell(st, ctx, viewEl));
  document.title = getPageTitle(st);
  renderFeedbackRegion(st, ctx);
}

function scheduleRender() {
  if (renderScheduled) return;
  renderScheduled = true;
  queueMicrotask(() => {
    renderScheduled = false;
    renderApp();
  });
}

store.subscribe((state, reason) => {
  if (reason === 'editor-dirty' || reason === 'editor-preview') return;
  if (reason === 'editor-status') {
    updateStatusBanner(document.getElementById('editorStatusMount'), state.editor.status);
    return;
  }
  if (reason === 'notice' || reason === 'status') {
    renderFeedbackRegion(state, ctx);
    return;
  }
  scheduleRender();
});

if (window.matchMedia) {
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    ctx.handleSystemThemeChange();
  });
}

window.addEventListener('beforeunload', (e) => {
  if (store.state.editor.dirty) {
    e.preventDefault();
    e.returnValue = '';
  }
});

window.addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key.toLowerCase() === 's' && store.state.route.view === 'tasks') {
    e.preventDefault();
    ctx.saveCurrentTask();
  } else if (mod && e.key === '\\' && (store.state.uiStyle === 'apple' || store.state.uiStyle === 'material3')) {
    e.preventDefault();
    ctx.toggleSidebar();
  }
});

window.addEventListener('hashchange', () => {
  ctx.navigate(parseHashRoute(window.location.hash));
});

window.addEventListener('DOMContentLoaded', () => {
  ctx.bootstrap();
});
