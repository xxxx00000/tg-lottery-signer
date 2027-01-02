/** System view: Proxy configuration / handshake test and Daemon / Windows Autostart management. */

import { formatDateTime, h } from '../dom.js';
import { icon } from '../icons.js';
import { renderAppearanceCard } from '../ui/switchers.js';

export function renderSystemView(state, ctx) {
  const proxy = state.proxy || state.overview?.proxy || {};
  const auto = state.autostart || state.overview?.autostart || {};
  const allAutoTasks = (state.overview?.tasks || [])
    .filter((t) => t.kind === 'automation')
    .map((t) => t.name);
  const currentTask = auto.task || state.overview?.default_task || 'lottery';
  if (!allAutoTasks.includes(currentTask)) allAutoTasks.unshift(currentTask);

  const proxyInput = h('textarea', {
    id: 'proxySourceInput',
    rows: 4,
    className: 'mono',
    placeholder: 'socks5://127.0.0.1:7890 或粘贴 Clash YAML / v2rayN JSON 片段…',
    autocomplete: 'off',
    spellcheck: 'false',
  });

  const testInfo = proxy.test
    ? h(
        'div',
        { className: `feedback ${proxy.test.ok ? 'feedback-ok' : 'feedback-err'}` },
        icon(proxy.test.ok ? 'check' : 'alert', { size: 15 }),
        h(
          'span',
          null,
          proxy.test.ok
            ? `握手正常 · ${proxy.test.latency_ms} ms${proxy.test.checked_at ? ` · 检测于 ${formatDateTime(proxy.test.checked_at)}` : ''}`
            : `连接失败：${proxy.test.error || '未知错误'}`
        )
      )
    : null;

  const proxyCard = h(
    'section',
    { className: 'surface' },
    h(
      'div',
      { className: 'surface-head' },
      h('h2', { className: 'surface-title' }, '代理设置与握手检测'),
      h(
        'span',
        { className: `pill ${proxy.configured ? 'pill-ok' : 'pill-warn'}` },
        proxy.configured ? '已配置' : '直连 / TUN'
      )
    ),
    h(
      'div',
      { className: 'surface-body stack' },
      h(
        'div',
        { className: 'kv-box' },
        h('div', { className: 'muted', style: 'font-size:12px;' }, '当前保存地址'),
        h('div', { className: 'mono', style: 'font-weight:600;' }, proxy.display || '未保存代理（直连或系统 TUN 模式）')
      ),
      testInfo,
      h(
        'div',
        { className: 'field' },
        h('label', { for: 'proxySourceInput' }, '代理地址 / 配置文件路径 / YAML 或 JSON 内容'),
        proxyInput
      ),
      h(
        'div',
        { className: 'row', style: 'gap:8px;' },
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-primary has-leading-icon',
            onClick: () => ctx.saveProxy({ source: proxyInput.value, test: true }),
          },
          icon('check', { size: 14 }),
          '保存并测试'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn',
            onClick: () => ctx.saveProxy({ from_system: true, test: true }),
          },
          '自动检测代理'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn',
            onClick: () => ctx.testProxy(),
          },
          '测试当前代理'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-danger',
            disabled: !proxy.configured,
            onClick: () => ctx.promptClearProxy(),
          },
          '清除'
        )
      )
    )
  );

  const taskSelect = h(
    'select',
    {
      id: 'autostartTaskSelect',
      onChange: (e) => ctx.refreshAutostart(e.target.value),
    },
    ...allAutoTasks.map((name) => h('option', { value: name, selected: name === currentTask }, name))
  );

  const daemonCard = h(
    'section',
    { className: 'surface' },
    h(
      'div',
      { className: 'surface-head' },
      h('h2', { className: 'surface-title' }, '后台守护与开机自启'),
      h(
        'span',
        { className: `pill ${auto.running ? 'pill-ok' : 'pill-sleep'}` },
        auto.running ? `运行中 · PID ${auto.pid}` : '未运行'
      )
    ),
    h(
      'div',
      { className: 'surface-body stack' },
      h('div', { className: 'field' }, h('label', { for: 'autostartTaskSelect' }, '目标自动化任务'), taskSelect),
      h(
        'div',
        { className: 'kv-box' },
        h('div', { className: 'row-between' }, h('span', { className: 'muted' }, '开机自启'), h('span', { className: `pill ${auto.enabled ? 'pill-ok' : ''}` }, auto.enabled ? '已开启' : '未开启')),
        h('div', { className: 'row-between' }, h('span', { className: 'muted' }, '注册表项'), h('span', { className: 'mono' }, auto.reg_name || '—')),
        h('div', { className: 'row-between' }, h('span', { className: 'muted' }, '会话状态'), h('span', { className: `pill ${auto.session_ok ? 'pill-ok' : 'pill-warn'}` }, auto.session_ok ? '已登录' : '未登录')),
        auto.command ? h('div', { className: 'mono muted', style: 'font-size:12px; border-top:1px solid var(--border-subtle); padding-top:6px; word-break:break-all;' }, auto.command) : null
      ),
      h(
        'div',
        { className: 'row', style: 'gap:8px;' },
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-primary has-leading-icon',
            disabled: Boolean(auto.running),
            onClick: () => ctx.runAutostart('start', taskSelect.value),
          },
          icon('play', { size: 14 }),
          '后台启动'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-danger has-leading-icon',
            disabled: !auto.running,
            onClick: () => ctx.runAutostart('stop', taskSelect.value),
          },
          icon('stop', { size: 14 }),
          '停止后台'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn',
            onClick: () => ctx.runAutostart(auto.enabled ? 'disable' : 'enable', taskSelect.value),
          },
          auto.enabled ? '关闭开机自启' : '开启开机自启'
        )
      )
    )
  );

  return h(
    'div',
    { className: 'stack', style: 'gap:16px;' },
    renderAppearanceCard(state, ctx),
    h('div', { className: 'two-col' }, proxyCard, daemonCard)
  );
}
