/** Headless application controller: all async business workflows, zero DOM dependencies. */

import {
  loadPreferences,
  resolveEffectiveTheme,
  saveSidebarCollapsed,
  saveThemePref,
  saveUiStyle,
} from './preferences.js';
import { deepClone, defaultBlankConfig } from './schemas.js';
import { formatHashRoute } from './store.js';

const DEFAULT_TIMERS = {
  setTimeout: (...args) => globalThis.setTimeout(...args),
  clearTimeout: (id) => globalThis.clearTimeout(id),
  setInterval: (...args) => globalThis.setInterval(...args),
  clearInterval: (id) => globalThis.clearInterval(id),
};

const ACTION_LABELS = {
  start: '已启动后台进程',
  stop: '已发送停止指令',
  enable: '已开启开机自启',
  disable: '已关闭开机自启',
};

export function createAppController({
  store,
  api,
  storage = null,
  uiPort = {},
  timers = DEFAULT_TIMERS,
  abortFactory = () => new AbortController(),
  getSystemDark = () => false,
  noticeDurationMs = 3400,
} = {}) {
  let logTimer = null;
  let listAbort = null;
  let taskAbort = null;
  let logAbort = null;
  const noticeTimers = new Set();

  const port = {
    confirm: async () => true,
    applyAppearance: () => {},
    syncHash: () => {},
    focusTaskName: () => {},
    patchLogs: () => {},
    syncDirty: () => {},
    updateStatusBanner: () => {},
    copyText: async () => false,
    ...uiPort,
  };

  function stopLogTimer() {
    if (logTimer !== null) {
      timers.clearInterval(logTimer);
      logTimer = null;
    }
  }

  function toast(message, type = 'info') {
    const notice = store.pushNotice({ message, type });
    const tid = timers.setTimeout(() => {
      noticeTimers.delete(tid);
      store.dismissNotice(notice.id);
    }, noticeDurationMs);
    noticeTimers.add(tid);
    return notice;
  }

  function syncRouteHash() {
    port.syncHash(formatHashRoute(store.state.route));
  }

  function readCurrentPayload() {
    const ed = store.state.editor;
    if (ed.mode === 'json') {
      const parsed = JSON.parse(ed.jsonDraft);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('JSON 顶层必须是对象');
      }
      ed.config = parsed;
      return parsed;
    }
    return ed.config;
  }

  async function confirmDiscardIfDirty() {
    if (!store.state.editor.dirty || store.state.route.view !== 'tasks') return true;
    const ok = await port.confirm({
      title: '放弃未保存的草稿？',
      description: '当前任务存在尚未保存的修改。继续切换将丢失这些草稿改动。',
      confirmLabel: '放弃改动',
      danger: true,
    });
    return Boolean(ok);
  }

  function applyPreferences({ uiStyle, themePref, sidebarCollapsed } = {}, { persist = true } = {}) {
    const nextStyle = uiStyle !== undefined
      ? (persist ? saveUiStyle(storage, uiStyle) : uiStyle)
      : store.state.uiStyle;
    const nextPref = themePref !== undefined
      ? (persist ? saveThemePref(storage, themePref) : themePref)
      : store.state.themePref;
    const nextCollapsed = sidebarCollapsed !== undefined
      ? (persist ? saveSidebarCollapsed(storage, sidebarCollapsed) : Boolean(sidebarCollapsed))
      : store.state.sidebarCollapsed;
    const resolvedTheme = resolveEffectiveTheme(nextPref, Boolean(getSystemDark()));

    store.setAppearance({ uiStyle: nextStyle, themePref: nextPref, resolvedTheme }, { silent: true });
    store.setSidebarCollapsed(nextCollapsed, { silent: true });
    port.applyAppearance({
      uiStyle: store.state.uiStyle,
      themePref: store.state.themePref,
      resolvedTheme: store.state.resolvedTheme,
      sidebarCollapsed: store.state.sidebarCollapsed,
    });
    store.notify('appearance');
  }

  const ctx = {
    store,
    toast,

    setThemePref(pref) {
      applyPreferences({ themePref: pref }, { persist: true });
    },

    setUiStyle(style) {
      applyPreferences({ uiStyle: style }, { persist: true });
    },

    toggleSidebar() {
      applyPreferences({ sidebarCollapsed: !store.state.sidebarCollapsed }, { persist: true });
    },

    handleSystemThemeChange() {
      if (store.state.themePref === 'system') {
        applyPreferences({ themePref: 'system' }, { persist: false });
      }
    },

    syncPreferencesFromStorage() {
      const prefs = loadPreferences(storage);
      applyPreferences(prefs, { persist: false });
    },

    dismissNotice(id) {
      store.dismissNotice(id);
    },

    async copyValue(text, successLabel = '已复制到剪贴板') {
      const ok = await port.copyText(String(text ?? ''));
      if (ok) toast(successLabel, 'ok');
      else toast('复制失败，请手动选中复制', 'err');
      return ok;
    },

    async bootstrap() {
      ctx.syncPreferencesFromStorage();
      store.setLoading('overview', true, { silent: true });
      store.setLastStatus('loading', '正在读取本地状态…');
      try {
        const [ov, tpl] = await Promise.all([api.getOverview(), api.getTemplates()]);
        store.setTemplates(tpl || {}, { silent: true });
        store.setOverview(ov, { silent: true });
        store.setLastStatus('', '', { silent: true });
      } catch (err) {
        toast(err.message, 'err');
      } finally {
        store.setLoading('overview', false, { silent: true });
      }
      await ctx.navigate(store.state.route, { skipDirty: true });
    },

    async navigate(nextRoute, { newBlank = false, skipDirty = false } = {}) {
      if (!skipDirty && !(await confirmDiscardIfDirty())) return false;
      if (nextRoute.view !== 'logs') stopLogTimer();

      store.setRoute(nextRoute, { silent: true });
      syncRouteHash();

      if (nextRoute.view === 'overview') {
        store.notify('route');
        await ctx.refreshOverview();
      } else if (nextRoute.view === 'tasks') {
        const kind = nextRoute.kind || 'automation';
        await ctx.loadTasksForKind(kind, {
          targetName: nextRoute.name,
          newBlank,
          mode: nextRoute.mode || 'form',
        });
      } else if (nextRoute.view === 'dialogs') {
        store.notify('route');
      } else if (nextRoute.view === 'system') {
        store.notify('route');
        await Promise.all([ctx.refreshProxy(), ctx.refreshAutostart()]);
      } else if (nextRoute.view === 'logs') {
        store.notify('route');
        await ctx.loadLogs();
        if (store.state.logs.autoRefresh) ctx.setLogAutoRefresh(true);
      }
      return true;
    },

    async refreshAll() {
      store.setLastStatus('loading', '正在刷新状态…');
      try {
        const [ov, tpl] = await Promise.all([api.getOverview(), api.getTemplates()]);
        store.setOverview(ov, { silent: true });
        store.setTemplates(tpl || {}, { silent: true });
        if (store.state.route.view === 'tasks') {
          const items = await api.listTasks(store.state.editor.kind);
          store.setTasks(items, { silent: true });
        }
        store.setLastStatus('ok', '状态已刷新');
        store.notify('refresh');
      } catch (err) {
        toast(err.message, 'err');
      }
    },

    async refreshOverview() {
      store.setLoading('overview', true, { silent: true });
      try {
        const ov = await api.getOverview();
        store.setOverview(ov, { silent: true });
        store.notify('overview');
      } catch (err) {
        toast(err.message, 'err');
      } finally {
        store.setLoading('overview', false, { silent: true });
      }
    },

    async loadTasksForKind(kind, { targetName = null, newBlank = false, mode = 'form' } = {}) {
      if (listAbort) listAbort.abort();
      listAbort = abortFactory();
      store.setLoading('tasks', true, { silent: true });
      try {
        const items = await api.listTasks(kind, listAbort.signal);
        store.setTasks(items, { silent: true });
        if (newBlank) {
          store.loadEditorTask({ kind, name: '', config: defaultBlankConfig(kind), isNew: true, mode });
        } else if (targetName) {
          await ctx.selectTask(kind, targetName, { skipDirty: true, mode });
        } else if (items.length > 0) {
          await ctx.selectTask(kind, items[0].name, { skipDirty: true, mode });
        } else {
          store.loadEditorTask({ kind, name: '', config: defaultBlankConfig(kind), isNew: true, mode });
        }
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        toast(err.message, 'err');
        store.notify('tasks');
      } finally {
        store.setLoading('tasks', false, { silent: true });
      }
    },

    async selectTask(kind, name, { skipDirty = false, mode = 'form' } = {}) {
      if (!skipDirty && !(await confirmDiscardIfDirty())) return false;
      if (taskAbort) taskAbort.abort();
      taskAbort = abortFactory();
      try {
        const data = await api.getTask(kind, name, taskAbort.signal);
        store.setRoute({ view: 'tasks', kind, name: data.name, mode }, { silent: true });
        syncRouteHash();
        store.loadEditorTask({ kind, name: data.name, config: data.config, isNew: false, mode });
        return true;
      } catch (err) {
        if (err && err.name === 'AbortError') return false;
        toast(err.message, 'err');
        return false;
      }
    },

    async startBlankTask(kind) {
      if (!(await confirmDiscardIfDirty())) return false;
      store.setRoute({ view: 'tasks', kind, name: null, mode: 'form' }, { silent: true });
      syncRouteHash();
      store.loadEditorTask({ kind, name: '', config: defaultBlankConfig(kind), isNew: true, mode: 'form' });
      toast('已新建空白任务草稿', 'info');
      return true;
    },

    async applyTemplate(tplKey) {
      const tpl = store.state.templates[tplKey];
      if (!tpl) return false;
      if (!(await confirmDiscardIfDirty())) return false;
      const items = await api.listTasks(tpl.kind).catch(() => []);
      store.setTasks(items, { silent: true });
      store.setRoute({ view: 'tasks', kind: tpl.kind, name: null, mode: 'form' }, { silent: true });
      syncRouteHash();
      store.loadEditorTask({
        kind: tpl.kind,
        name: tpl.suggested_name || 'new_task',
        config: deepClone(tpl.config),
        isNew: true,
        mode: 'form',
      });
      toast(`已套用模板「${tpl.title}」`, 'ok');
      return true;
    },

    updateName(val) {
      store.updateEditorName(val);
      port.syncDirty(store.state.editor.dirty, store.state.editor.busy);
    },

    switchEditorMode(mode) {
      try {
        store.setEditorMode(mode);
        syncRouteHash();
      } catch (err) {
        store.setEditorStatus('err', `JSON 解析失败，无法切回表单：${err.message}`);
        toast('JSON 格式有误，请修正后再切换', 'err');
      }
    },

    async validateCurrentTask() {
      try {
        const payload = readCurrentPayload();
        const ed = store.state.editor;
        store.setLastStatus('loading', '正在校验配置…');
        await api.validateTask(ed.kind, ed.name || 'check', payload);
        store.setEditorStatus('ok', '配置校验通过，可以直接保存。');
        toast('配置校验通过', 'ok');
        return true;
      } catch (err) {
        store.setEditorStatus('err', err.message);
        toast('配置校验失败', 'err');
        return false;
      }
    },

    async saveCurrentTask() {
      const ed = store.state.editor;
      if (ed.busy) return false;
      const name = (ed.name || '').trim();
      if (!name) {
        store.setEditorStatus('err', '请先填写任务名称（例如 button_task）。');
        port.focusTaskName();
        return false;
      }
      let payload;
      try {
        payload = readCurrentPayload();
      } catch (err) {
        store.setEditorStatus('err', `JSON 解析失败：${err.message}`);
        return false;
      }
      store.setEditorBusy(true);
      store.setLastStatus('loading', '正在保存任务…');
      try {
        const saved = await api.saveTask(ed.kind, name, payload);
        store.state.editor.busy = false;
        store.markEditorSaved(saved.name, saved.config);
        store.setEditorStatus('ok', `已保存到 ${saved.path}`);
        syncRouteHash();
        const [items, ov] = await Promise.all([api.listTasks(ed.kind), api.getOverview()]);
        store.setTasks(items, { silent: true });
        store.setOverview(ov, { silent: true });
        toast(`已保存任务「${saved.name}」`, 'ok');
        store.notify('editor');
        return true;
      } catch (err) {
        store.state.editor.busy = false;
        store.setEditorStatus('err', err.message);
        toast('保存失败', 'err');
        store.notify('editor');
        return false;
      }
    },

    revertTask() {
      store.revertEditor();
      toast('已还原至上次保存状态', 'info');
    },

    async promptRenameTask() {
      const ed = store.state.editor;
      if (ed.isNew || !ed.originalName) return false;
      const nextName = await port.confirm({
        title: `重命名任务「${ed.originalName}」`,
        description: '输入新的任务名称（仅支持中英文、数字、下划线或短横线）。',
        confirmLabel: '确认重命名',
        inputConfig: { value: ed.originalName, placeholder: 'new_task_name…', label: '新任务名称' },
      });
      if (!nextName || nextName === ed.originalName) return false;
      try {
        const res = await api.renameTask(ed.kind, ed.originalName, nextName);
        store.markEditorSaved(res.name, res.config);
        syncRouteHash();
        const [items, ov] = await Promise.all([api.listTasks(ed.kind), api.getOverview()]);
        store.setTasks(items, { silent: true });
        store.setOverview(ov, { silent: true });
        toast(`已重命名为「${res.name}」`, 'ok');
        store.notify('editor');
        return true;
      } catch (err) {
        toast(err.message, 'err');
        return false;
      }
    },

    async promptDeleteTask() {
      const ed = store.state.editor;
      if (ed.isNew || !ed.originalName) return false;
      const confirmed = await port.confirm({
        title: `删除任务「${ed.originalName}」？`,
        description: '此操作将永久移除本地配置文件，无法撤销。',
        confirmLabel: '永久删除',
        danger: true,
      });
      if (!confirmed) return false;
      try {
        await api.deleteTask(ed.kind, ed.originalName);
        toast(`已删除任务「${ed.originalName}」`, 'ok');
        const [items, ov] = await Promise.all([api.listTasks(ed.kind), api.getOverview()]);
        store.setTasks(items, { silent: true });
        store.setOverview(ov, { silent: true });
        if (items.length) await ctx.selectTask(ed.kind, items[0].name, { skipDirty: true });
        else store.loadEditorTask({ kind: ed.kind, name: '', config: defaultBlankConfig(ed.kind), isNew: true });
        return true;
      } catch (err) {
        toast(err.message, 'err');
        return false;
      }
    },

    async fetchDialogs() {
      store.setLoading('dialogs', true, { silent: true });
      store.setLastStatus('loading', '正在拉取对话列表…');
      toast('正在只读拉取 Telegram 对话列表…', 'info');
      try {
        const rows = await api.getDialogs(40);
        store.setDialogs(rows, { silent: true });
        toast(`已拉取 ${rows.length} 条对话`, 'ok');
        store.notify('dialogs');
        return rows;
      } catch (err) {
        toast(err.message, 'err');
        return [];
      } finally {
        store.setLoading('dialogs', false, { silent: true });
      }
    },

    async refreshProxy(test = false) {
      store.setLoading('proxy', true, { silent: true });
      try {
        const data = await api.getProxy(test);
        store.setProxy(data);
        return data;
      } catch (err) {
        toast(err.message, 'err');
        return null;
      } finally {
        store.setLoading('proxy', false, { silent: true });
      }
    },

    async saveProxy(payload) {
      store.setLoading('proxy', true, { silent: true });
      store.setLastStatus('loading', '正在保存代理并检测握手…');
      try {
        const data = await api.saveProxy(payload);
        store.setProxy(data, { silent: true });
        const ok = data.test?.ok;
        toast(ok ? `代理已保存并连通 (${data.test.latency_ms} ms)` : `代理已保存：${data.display}`, ok ? 'ok' : 'info');
        store.notify('proxy');
        return data;
      } catch (err) {
        toast(err.message, 'err');
        return null;
      } finally {
        store.setLoading('proxy', false, { silent: true });
      }
    },

    async testProxy() {
      store.setLoading('proxy', true, { silent: true });
      store.setLastStatus('loading', '正在测试代理握手…');
      try {
        const data = await api.getProxy(true);
        store.setProxy(data, { silent: true });
        if (!data.configured) toast('尚未配置代理', 'info');
        else if (data.test?.ok) toast(`代理握手正常 (${data.test.latency_ms} ms)`, 'ok');
        else toast(`代理连接失败：${data.test?.error || '未知错误'}`, 'err');
        store.notify('proxy');
        return data;
      } catch (err) {
        toast(err.message, 'err');
        return null;
      } finally {
        store.setLoading('proxy', false, { silent: true });
      }
    },

    async promptClearProxy() {
      const ok = await port.confirm({
        title: '清除已保存的代理？',
        description: '清除后工具将按直连或系统 TUN 模式连接 Telegram。',
        confirmLabel: '确认清除',
        danger: true,
      });
      if (!ok) return false;
      try {
        const data = await api.clearProxy();
        store.setProxy(data, { silent: true });
        toast('已清除代理配置', 'ok');
        store.notify('proxy');
        return true;
      } catch (err) {
        toast(err.message, 'err');
        return false;
      }
    },

    async refreshAutostart(taskName) {
      store.setLoading('autostart', true, { silent: true });
      try {
        const target = taskName || store.state.autostart?.task || store.state.overview?.default_task || 'lottery';
        const data = await api.getAutostart(target);
        store.setAutostart(data);
        return data;
      } catch (err) {
        toast(err.message, 'err');
        return null;
      } finally {
        store.setLoading('autostart', false, { silent: true });
      }
    },

    async runAutostart(action, taskName) {
      store.setLoading('autostart', true, { silent: true });
      try {
        const data = await api.autostartAction(action, taskName, 180);
        store.setAutostart(data, { silent: true });
        toast(ACTION_LABELS[action] || '操作成功', 'ok');
        store.notify('autostart');
        return data;
      } catch (err) {
        toast(err.message, 'err');
        return null;
      } finally {
        store.setLoading('autostart', false, { silent: true });
      }
    },

    async loadLogs() {
      if (logAbort) logAbort.abort();
      logAbort = abortFactory();
      store.setLoading('logs', true, { silent: true });
      try {
        const data = await api.getLogs(store.state.logs.file, store.state.logs.lines, logAbort.signal);
        store.setLogsPayload(data, { silent: true });
        port.patchLogs(store.state);
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        toast(err.message, 'err');
      } finally {
        store.setLoading('logs', false, { silent: true });
      }
    },

    setLogAutoRefresh(on) {
      store.updateLogsPrefs({ autoRefresh: Boolean(on) });
      stopLogTimer();
      if (on && store.state.route.view === 'logs') {
        logTimer = timers.setInterval(() => {
          if (store.state.route.view === 'logs') ctx.loadLogs();
          else stopLogTimer();
        }, 3000);
      }
    },

    dispose() {
      stopLogTimer();
      if (listAbort) { listAbort.abort(); listAbort = null; }
      if (taskAbort) { taskAbort.abort(); taskAbort = null; }
      if (logAbort) { logAbort.abort(); logAbort = null; }
      for (const tid of noticeTimers) timers.clearTimeout(tid);
      noticeTimers.clear();
    },
  };

  return ctx;
}
