/** Injectable HTTP adapter around the local /api/* interface (zero DOM dependency). */

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export function createApiClient(fetchImpl = null) {
  const request = async (path, { method = 'GET', body = undefined, signal = undefined } = {}) => {
    const doFetch = fetchImpl || globalThis.fetch;
    if (typeof doFetch !== 'function') {
      throw new ApiError('当前环境缺少 fetch 实现', 0);
    }
    const opts = {
      method,
      headers: { Accept: 'application/json' },
      signal,
    };
    if (body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const resp = await doFetch(path, opts);
    let payload = null;
    try {
      payload = await resp.json();
    } catch {
      throw new ApiError(`服务返回非 JSON 响应 (HTTP ${resp.status})`, resp.status);
    }
    if (!resp.ok || !payload || payload.ok === false) {
      const msg = payload && payload.error ? payload.error : `请求失败 (HTTP ${resp.status})`;
      throw new ApiError(msg, resp.status);
    }
    return payload.data;
  };

  return {
    request,
    getOverview: (task) => request(task ? `/api/overview?task=${encodeURIComponent(task)}` : '/api/overview'),
    getTemplates: () => request('/api/templates'),
    listTasks: (kind, signal) => request(`/api/tasks?kind=${encodeURIComponent(kind)}`, { signal }),
    getTask: (kind, name, signal) =>
      request(`/api/tasks/${encodeURIComponent(kind)}/${encodeURIComponent(name)}`, { signal }),
    validateTask: (kind, name, config) =>
      request(`/api/tasks/${encodeURIComponent(kind)}/${encodeURIComponent(name || 'check')}/validate`, {
        method: 'POST',
        body: { config },
      }),
    saveTask: (kind, name, config) =>
      request(`/api/tasks/${encodeURIComponent(kind)}/${encodeURIComponent(name)}`, {
        method: 'POST',
        body: { config },
      }),
    renameTask: (kind, oldName, newName) =>
      request(`/api/tasks/${encodeURIComponent(kind)}/${encodeURIComponent(oldName)}/rename`, {
        method: 'POST',
        body: { new_name: newName },
      }),
    deleteTask: (kind, name) =>
      request(`/api/tasks/${encodeURIComponent(kind)}/${encodeURIComponent(name)}`, {
        method: 'DELETE',
      }),
    getDialogs: (limit = 40) => request(`/api/dialogs?limit=${encodeURIComponent(limit)}`),
    getProxy: (test = false) => request(test ? '/api/proxy?test=1' : '/api/proxy'),
    saveProxy: (payload) => request('/api/proxy', { method: 'POST', body: payload }),
    clearProxy: () => request('/api/proxy', { method: 'DELETE' }),
    getAutostart: (task) => request(`/api/autostart?task=${encodeURIComponent(task)}`),
    autostartAction: (action, task, proxyWait = 180) =>
      request(`/api/autostart/${encodeURIComponent(action)}`, {
        method: 'POST',
        body: { task, proxy_wait: proxyWait },
      }),
    getLogs: (file, lines, signal) =>
      request(`/api/logs?file=${encodeURIComponent(file)}&lines=${encodeURIComponent(lines)}`, { signal }),
  };
}

export const api = createApiClient();
