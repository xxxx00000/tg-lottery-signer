/** Polymorphic Shell Factory: builds 4 structurally distinct workspace layouts over one state/controller. */

import { h } from '../dom.js';
import { formatHashRoute } from '../core/store.js';
import { icon } from '../icons.js';
import { KIND_META } from '../schemas.js';
import { formatInlineBracketStatus } from './feedback.js';
import { renderM3Fab, renderSpatialBottomOrnament } from './style_extras.js';
import { renderThemeSwitcher } from './switchers.js';

function getNavEntries(state) {
  const counts = state.overview?.task_counts || { automation: 0, signer: 0, monitor: 0 };
  const r = state.route;
  return [
    { group: '工作台', items: [{ label: '总览面板', short: '总览', icon: 'overview', route: { view: 'overview' }, active: r.view === 'overview', badge: null }] },
    {
      group: '任务管理',
      items: [
        { label: '自动化任务', short: '自动化', icon: 'automation', route: { view: 'tasks', kind: 'automation', name: null, mode: 'form' }, active: r.view === 'tasks' && r.kind === 'automation', badge: counts.automation || 0 },
        { label: '每日定时签到', short: '签到', icon: 'signer', route: { view: 'tasks', kind: 'signer', name: null, mode: 'form' }, active: r.view === 'tasks' && r.kind === 'signer', badge: counts.signer || 0 },
        { label: '消息监控转发', short: '监控', icon: 'monitor', route: { view: 'tasks', kind: 'monitor', name: null, mode: 'form' }, active: r.view === 'tasks' && r.kind === 'monitor', badge: counts.monitor || 0 },
      ],
    },
    {
      group: '工具与运维',
      items: [
        { label: '群组与话题', short: '对话', icon: 'dialogs', route: { view: 'dialogs' }, active: r.view === 'dialogs', badge: null },
        { label: '系统与设置', short: '设置', icon: 'system', route: { view: 'system' }, active: r.view === 'system', badge: null },
        { label: '运行日志', short: '日志', icon: 'logs', route: { view: 'logs' }, active: r.view === 'logs', badge: null },
      ],
    },
  ];
}

function getTopbarMeta(state) {
  const { view, kind } = state.route;
  if (view === 'overview') return { title: '总览面板', sub: state.overview?.workdir || '本地配置工作台' };
  if (view === 'tasks') {
    const m = KIND_META[kind] || KIND_META.automation;
    return { title: m.label, sub: m.desc };
  }
  if (view === 'dialogs') return { title: '群组与话题查询', sub: '只读拉取 chat_id 与 message_thread_id' };
  if (view === 'system') return { title: '系统与设置', sub: '界面风格、代理握手与后台自启' };
  return { title: '实时运行日志', sub: '分块尾读本地日志文件' };
}

export function getPageTitle(state) {
  return `${getTopbarMeta(state).title} · TG Signer`;
}

function sidebarNavLink(entry, ctx, { showBadge = true, m3Pill = false } = {}) {
  return h(
    'a',
    {
      href: formatHashRoute(entry.route),
      className: `nav-link ${m3Pill ? 'm3-rail-item' : ''}`,
      'aria-current': entry.active ? 'page' : null,
      title: entry.label,
      onClick: (e) => {
        e.preventDefault();
        ctx.navigate(entry.route);
      },
    },
    h(
      'span',
      { className: m3Pill ? 'm3-rail-icon-wrap' : 'nav-link-left' },
      h('span', { className: 'nav-icon-pill' }, icon(entry.icon, { size: m3Pill ? 18 : 16 })),
      h('span', { className: 'nav-label' }, m3Pill ? entry.short : entry.label)
    ),
    showBadge && entry.badge !== null ? h('span', { className: 'nav-badge tabular' }, String(entry.badge)) : null
  );
}

/** 1. Apple macOS Desktop Shell: Collapsible Vibrancy Source List + Unified Translucent Toolbar. */
function buildAppleShell(state, ctx, viewEl) {
  const collapsed = Boolean(state.sidebarCollapsed);
  const topMeta = getTopbarMeta(state);
  const groups = getNavEntries(state);

  const sidebar = h(
    'nav',
    { className: 'nav-rail apple-sidebar', 'aria-label': '主导航' },
    h(
      'div',
      { className: 'brand' },
      h('div', { className: 'brand-mark' }, icon('brand', { size: 15 })),
      h('div', { className: 'brand-copy min-w-0' }, h('div', { className: 'brand-title' }, 'TG Signer'), h('div', { className: 'brand-sub' }, 'macOS Console'))
    ),
    ...groups.flatMap((g) => [
      h('div', { className: 'nav-section' }, g.group),
      h('div', { className: 'nav-list' }, ...g.items.map((it) => sidebarNavLink(it, ctx))),
    ]),
    h('div', { className: 'rail-footer' }, h('div', null, '127.0.0.1 本机访问'), h('div', { className: 'tabular' }, 'Apple HIG · Glass'))
  );

  const topbar = h(
    'header',
    { className: 'topbar apple-toolbar' },
    h(
      'div',
      { className: 'topbar-meta' },
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-ghost btn-icon',
          'aria-label': collapsed ? '展开侧边栏' : '收起侧边栏',
          'aria-pressed': collapsed ? 'true' : 'false',
          title: collapsed ? '展开侧边栏 (Ctrl+\\)' : '收起侧边栏 (Ctrl+\\)',
          onClick: () => ctx.toggleSidebar(),
        },
        icon('sidebar', { size: 16 })
      ),
      h('h1', { className: 'topbar-title' }, topMeta.title),
      h('span', { className: 'topbar-sep', 'aria-hidden': 'true' }),
      h('span', { className: 'topbar-sub' }, topMeta.sub)
    ),
    h(
      'div',
      { className: 'topbar-controls' },
      renderThemeSwitcher(state, ctx),
      h(
        'button',
        { type: 'button', className: 'btn btn-sm btn-icon', 'aria-label': '刷新状态', title: '刷新状态', onClick: () => ctx.refreshAll() },
        icon('refresh', { size: 14 })
      )
    )
  );

  const mainCol = h(
    'div',
    { className: 'main-column' },
    topbar,
    h('main', { id: 'mainContent', className: 'content-scroll', tabindex: '-1' }, viewEl)
  );

  return h('div', { className: `shell-frame shell-apple ${collapsed ? 'is-collapsed' : ''}` }, sidebar, mainCol);
}

/** 2. Material 3 Adaptive Shell: Collapsible/Expanded Navigation Rail + Flexible Top App Bar + Extended FAB. */
function buildMaterial3Shell(state, ctx, viewEl) {
  const expanded = !state.sidebarCollapsed;
  const topMeta = getTopbarMeta(state);
  const allItems = getNavEntries(state).flatMap((g) => g.items);

  const rail = h(
    'nav',
    { className: `nav-rail m3-nav-rail ${expanded ? 'is-expanded' : ''}`, 'aria-label': '主导航' },
    h(
      'div',
      { className: 'm3-rail-top' },
      h(
        'button',
        {
          type: 'button',
          className: 'm3-icon-btn',
          'aria-label': expanded ? '收起导航栏' : '展开导航栏',
          title: expanded ? '收起导航栏' : '展开导航栏',
          onClick: () => ctx.toggleSidebar(),
        },
        icon('sidebar', { size: 18 })
      ),
      expanded ? h('span', { className: 'brand-title' }, 'TG Signer') : null
    ),
    h(
      'div',
      { className: 'nav-list m3-rail-list' },
      ...allItems.map((it) => sidebarNavLink(it, ctx, { showBadge: expanded, m3Pill: true }))
    )
  );

  const topbar = h(
    'header',
    { className: 'topbar m3-app-bar' },
    h(
      'div',
      { className: 'topbar-meta' },
      h('h1', { className: 'topbar-title' }, topMeta.title),
      h('span', { className: 'topbar-sub' }, topMeta.sub)
    ),
    h(
      'div',
      { className: 'topbar-controls' },
      renderThemeSwitcher(state, ctx),
      h(
        'button',
        { type: 'button', className: 'm3-icon-btn', 'aria-label': '刷新状态', title: '刷新状态', onClick: () => ctx.refreshAll() },
        icon('refresh', { size: 16 })
      )
    )
  );

  const mainCol = h(
    'div',
    { className: 'main-column' },
    topbar,
    h('main', { id: 'mainContent', className: 'content-scroll m3-scroll', tabindex: '-1' }, viewEl),
    renderM3Fab(state, ctx)
  );

  return h('div', { className: `shell-frame shell-m3 ${expanded ? 'is-expanded' : 'is-collapsed'}` }, rail, mainCol);
}

/** 3. Nothing Industrial Shell: NO sidebar! Horizontal bracketed mono command bar + inline status readout. */
function buildNothingShell(state, ctx, viewEl) {
  const allItems = getNavEntries(state).flatMap((g) => g.items);
  const topMeta = getTopbarMeta(state);

  const cmdBar = h(
    'header',
    { className: 'nd-command-bar' },
    h(
      'div',
      { className: 'nd-brand-row' },
      h(
        'div',
        { className: 'nd-brand-left' },
        h('span', { className: `nd-signal-dot ${state.overview?.autostart?.running ? 'is-live' : ''}` }),
        h('span', { className: 'nd-wordmark mono' }, 'TG.SIGNER'),
        h('span', { className: 'nd-divider-pipe', 'aria-hidden': 'true' }, '/'),
        h('h1', { className: 'nd-page-title mono' }, topMeta.title)
      ),
      h(
        'div',
        { className: 'topbar-controls nd-controls' },
        h(
          'span',
          {
            id: 'nothingInlineStatus',
            className: 'nd-inline-status mono',
            role: 'status',
            'aria-live': 'polite',
            dataset: { statusType: state.lastStatus?.type || 'idle' },
          },
          formatInlineBracketStatus(state.lastStatus)
        ),
        renderThemeSwitcher(state, ctx)
      )
    ),
    h(
      'nav',
      { className: 'nd-nav-row', 'aria-label': '主导航' },
      h(
        'div',
        { className: 'nd-nav-links' },
        ...allItems.map((it) =>
          h(
            'a',
            {
              href: formatHashRoute(it.route),
              className: 'nd-nav-link mono',
              'aria-current': it.active ? 'page' : null,
              onClick: (e) => {
                e.preventDefault();
                ctx.navigate(it.route);
              },
            },
            it.active ? `[ ${it.short} ]` : it.short,
            it.badge !== null ? h('span', { className: 'nd-nav-count tabular' }, `:${it.badge}`) : null
          )
        )
      ),
      h(
        'button',
        { type: 'button', className: 'btn btn-sm nd-sync-btn mono', onClick: () => ctx.refreshAll() },
        'SYNC'
      )
    )
  );

  return h(
    'div',
    { className: 'shell-frame shell-nothing' },
    cmdBar,
    h('main', { id: 'mainContent', className: 'content-scroll nd-scroll', tabindex: '-1' }, viewEl)
  );
}

/** 4. visionOS Spatial Glass Shell: Ambient stage + detached Leading Ornament + Main Glass Window + Bottom Ornament. */
function buildSpatialShell(state, ctx, viewEl) {
  const topMeta = getTopbarMeta(state);
  const allItems = getNavEntries(state).flatMap((g) => g.items);

  const leadingOrnament = h(
    'nav',
    { className: 'spatial-leading-ornament glass-ornament', 'aria-label': '主导航' },
    h('div', { className: 'orn-brand', title: 'TG Signer Spatial' }, icon('brand', { size: 18 })),
    h('div', { className: 'orn-sep', 'aria-hidden': 'true' }),
    ...allItems.map((it) =>
      h(
        'a',
        {
          href: formatHashRoute(it.route),
          className: 'orn-nav-btn',
          'aria-current': it.active ? 'page' : null,
          'aria-label': it.label,
          title: it.label,
          onClick: (e) => {
            e.preventDefault();
            ctx.navigate(it.route);
          },
        },
        icon(it.icon, { size: 18 }),
        h('span', { className: 'orn-label' }, it.short)
      )
    )
  );

  const winHeader = h(
    'header',
    { className: 'topbar spatial-window-bar' },
    h(
      'div',
      { className: 'topbar-meta' },
      h('h1', { className: 'topbar-title' }, topMeta.title),
      h('span', { className: 'topbar-sep', 'aria-hidden': 'true' }),
      h('span', { className: 'topbar-sub' }, topMeta.sub)
    ),
    h(
      'div',
      { className: 'topbar-controls' },
      renderThemeSwitcher(state, ctx)
    )
  );

  const glassWindow = h(
    'div',
    { className: 'spatial-window' },
    winHeader,
    h('main', { id: 'mainContent', className: 'content-scroll spatial-scroll', tabindex: '-1' }, viewEl)
  );

  const stageCenter = h(
    'div',
    { className: 'spatial-window-column' },
    glassWindow,
    renderSpatialBottomOrnament(state, ctx)
  );

  return h('div', { className: 'shell-frame shell-spatial' }, leadingOrnament, stageCenter);
}

export function renderAppShell(state, ctx, viewEl) {
  switch (state.uiStyle) {
    case 'material3':
      return buildMaterial3Shell(state, ctx, viewEl);
    case 'nothing':
      return buildNothingShell(state, ctx, viewEl);
    case 'spatial':
      return buildSpatialShell(state, ctx, viewEl);
    case 'apple':
    default:
      return buildAppleShell(state, ctx, viewEl);
  }
}
