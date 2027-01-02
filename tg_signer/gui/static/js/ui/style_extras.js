/** Style-specific structural extras: Nothing segmented telemetry hero, M3 Extended FAB, Spatial bottom ornament. */

import { formatNumber, h } from '../dom.js';
import { icon } from '../icons.js';

function segmentedBar(filled, total, variant = 'neutral') {
  const safeTotal = Math.max(8, Math.min(20, total));
  const safeFilled = Math.max(0, Math.min(safeTotal, filled));
  const blocks = [];
  for (let i = 0; i < safeTotal; i++) {
    blocks.push(
      h('span', {
        className: `nd-seg-block ${i < safeFilled ? `is-filled is-${variant}` : ''}`,
      })
    );
  }
  return h('div', { className: 'nd-seg-bar', 'aria-hidden': 'true' }, ...blocks);
}

/** Nothing v3.0 asymmetric hero panel with dot-matrix grid, hero readout, and discrete segmented bars. */
export function renderNothingHero(state) {
  const ov = state.overview;
  if (!ov) return null;
  const counts = ov.task_counts || { automation: 0, signer: 0, monitor: 0 };
  const totalTasks = (counts.automation || 0) + (counts.signer || 0) + (counts.monitor || 0);
  const auto = ov.autostart || {};
  const proxy = ov.proxy || {};

  const maxBucket = Math.max(1, totalTasks);
  const segCount = 12;

  return h(
    'section',
    { className: 'nd-hero dot-grid-subtle', 'aria-label': '系统运行遥测摘要' },
    h(
      'div',
      { className: 'nd-hero-left' },
      h(
        'div',
        { className: 'nd-label-row' },
        h('span', { className: `nd-signal-dot ${auto.running ? 'is-live' : ''}` }),
        h('span', { className: 'nd-kicker' }, auto.running ? 'DAEMON // ACTIVE' : 'DAEMON // STANDBY')
      ),
      h(
        'div',
        { className: 'nd-hero-metric' },
        h('span', { className: 'nd-display-num tabular' }, formatNumber(totalTasks).padStart(2, '0')),
        h('span', { className: 'nd-display-unit' }, 'TASKS')
      ),
      h(
        'div',
        { className: 'nd-meta-line mono tabular' },
        `AUTO ${counts.automation || 0}  |  SIGN ${counts.signer || 0}  |  MON ${counts.monitor || 0}`
      )
    ),
    h(
      'div',
      { className: 'nd-hero-right' },
      h(
        'div',
        { className: 'nd-gauge-row' },
        h('div', { className: 'row-between' }, h('span', { className: 'nd-kicker' }, 'AUTOMATION'), h('span', { className: 'mono tabular nd-val' }, String(counts.automation || 0))),
        segmentedBar(Math.round(((counts.automation || 0) / maxBucket) * segCount), segCount, 'neutral')
      ),
      h(
        'div',
        { className: 'nd-gauge-row' },
        h('div', { className: 'row-between' }, h('span', { className: 'nd-kicker' }, 'SESSION'), h('span', { className: `mono nd-val ${ov.session_ok ? 'is-ok' : 'is-warn'}` }, ov.session_ok ? 'AUTH' : 'NONE')),
        segmentedBar(ov.session_ok ? segCount : 2, segCount, ov.session_ok ? 'ok' : 'warn')
      ),
      h(
        'div',
        { className: 'nd-gauge-row' },
        h('div', { className: 'row-between' }, h('span', { className: 'nd-kicker' }, 'PROXY'), h('span', { className: `mono nd-val ${proxy.configured ? 'is-ok' : 'is-warn'}` }, proxy.configured ? 'LINKED' : 'DIRECT')),
        segmentedBar(proxy.configured ? segCount : 4, segCount, proxy.configured ? 'ok' : 'warn')
      )
    )
  );
}

/** Material 3 Expressive Extended FAB (overview primary action; tasks view uses explicit Save/New controls). */
export function renderM3Fab(state, ctx) {
  if (state.route.view !== 'overview') return null;
  return h(
    'button',
    {
      type: 'button',
      className: 'm3-fab',
      onClick: () =>
        ctx.navigate({ view: 'tasks', kind: 'automation', name: null, mode: 'form' }, { newBlank: true }),
    },
    icon('plus', { size: 20, strokeWidth: 2 }),
    h('span', null, '新建任务')
  );
}

/** visionOS detached Bottom Floating Glass Toolbar Ornament (WN-05 / OR-02). */
export function renderSpatialBottomOrnament(state, ctx) {
  const { view } = state.route;
  const ed = state.editor;
  const actions = [];

  if (view === 'tasks') {
    actions.push(
      h(
        'button',
        { type: 'button', className: 'orn-btn', disabled: !ed.dirty || ed.busy, onClick: () => ctx.revertTask() },
        icon('undo', { size: 16 }),
        h('span', null, '还原')
      ),
      h(
        'button',
        { type: 'button', className: 'orn-btn', disabled: ed.busy, onClick: () => ctx.validateCurrentTask() },
        icon('shield', { size: 16 }),
        h('span', null, '校验')
      ),
      h(
        'button',
        { type: 'button', className: 'orn-btn is-prominent', disabled: ed.busy, onClick: () => ctx.saveCurrentTask() },
        icon('check', { size: 16 }),
        h('span', null, ed.busy ? '保存中…' : '保存任务')
      )
    );
  } else if (view === 'dialogs') {
    actions.push(
      h(
        'button',
        { type: 'button', className: 'orn-btn is-prominent', onClick: () => ctx.fetchDialogs() },
        icon('refresh', { size: 16 }),
        h('span', null, '拉取对话列表')
      )
    );
  } else if (view === 'system') {
    actions.push(
      h(
        'button',
        { type: 'button', className: 'orn-btn is-prominent', onClick: () => ctx.testProxy() },
        icon('shield', { size: 16 }),
        h('span', null, '测试当前代理')
      ),
      h(
        'button',
        { type: 'button', className: 'orn-btn', onClick: () => ctx.refreshAll() },
        icon('refresh', { size: 16 }),
        h('span', null, '刷新状态')
      )
    );
  } else if (view === 'logs') {
    actions.push(
      h(
        'button',
        { type: 'button', className: 'orn-btn is-prominent', onClick: () => ctx.loadLogs() },
        icon('refresh', { size: 16 }),
        h('span', null, '刷新日志')
      )
    );
  } else {
    actions.push(
      h(
        'button',
        {
          type: 'button',
          className: 'orn-btn is-prominent',
          onClick: () => ctx.navigate({ view: 'tasks', kind: 'automation', name: null, mode: 'form' }, { newBlank: true }),
        },
        icon('plus', { size: 16 }),
        h('span', null, '新建任务')
      ),
      h(
        'button',
        { type: 'button', className: 'orn-btn', onClick: () => ctx.refreshAll() },
        icon('refresh', { size: 16 }),
        h('span', null, '刷新')
      ),
      h(
        'button',
        { type: 'button', className: 'orn-btn', onClick: () => ctx.navigate({ view: 'logs' }) },
        icon('logs', { size: 16 }),
        h('span', null, '日志')
      )
    );
  }

  return h(
    'div',
    { className: 'spatial-bottom-ornament glass-ornament', role: 'toolbar', 'aria-label': '快捷操作栏' },
    ...actions
  );
}
