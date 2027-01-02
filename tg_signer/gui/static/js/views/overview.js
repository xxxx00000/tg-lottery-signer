/** Operational Overview view — live status strip, task index table, and quick templates. */

import { formatNumber, h } from '../dom.js';
import { icon } from '../icons.js';
import { KIND_META } from '../schemas.js';
import { renderNothingHero } from '../ui/style_extras.js';

export function renderOverviewView(state, ctx) {
  const ov = state.overview;
  const wrap = h('div', { className: 'stack', style: 'gap:16px;' });

  if (!ov) {
    wrap.appendChild(h('div', { className: 'surface surface-body muted' }, '正在读取本地运行状态…'));
    return wrap;
  }

  const auto = ov.autostart || {};
  const proxy = ov.proxy || {};
  const counts = ov.task_counts || { automation: 0, signer: 0, monitor: 0 };
  const totalTasks = (counts.automation || 0) + (counts.signer || 0) + (counts.monitor || 0);

  // Status strip (Nothing uses its asymmetric dot-matrix hero + segmented bars instead)
  if (state.uiStyle === 'nothing') {
    const hero = renderNothingHero(state);
    if (hero) wrap.appendChild(hero);
  } else {
    wrap.appendChild(
      h(
        'div',
        { className: 'status-strip', role: 'region', 'aria-label': '系统运行状态' },
        h(
          'div',
          { className: 'status-cell' },
          h('div', { className: 'status-label' }, '后台守护进程'),
          h(
            'div',
            { className: 'status-value' },
            h('span', { className: `dot ${auto.running ? 'dot-ok' : 'dot-sleep'}` }),
            auto.running ? '运行中' : '未启动'
          ),
          h(
            'div',
            { className: 'status-meta tabular' },
            auto.running ? `PID ${auto.pid} · 任务 ${auto.task}` : `默认任务 ${auto.task || '—'}`
          )
        ),
        h(
          'div',
          { className: 'status-cell' },
          h('div', { className: 'status-label' }, 'Telegram 会话'),
          h(
            'div',
            { className: 'status-value' },
            h('span', { className: `dot ${ov.session_ok ? 'dot-ok' : 'dot-warn'}` }),
            ov.session_ok ? '已登录' : '未登录'
          ),
          h('div', { className: 'status-meta mono' }, ov.account || 'my_account')
        ),
        h(
          'div',
          { className: 'status-cell' },
          h('div', { className: 'status-label' }, '代理连接'),
          h(
            'div',
            { className: 'status-value' },
            h('span', { className: `dot ${proxy.configured ? 'dot-ok' : 'dot-warn'}` }),
            proxy.configured ? '已配置' : '直连 / TUN'
          ),
          h('div', { className: 'status-meta mono' }, proxy.display || '点击「系统与设置」配置')
        ),
        h(
          'div',
          { className: 'status-cell' },
          h('div', { className: 'status-label' }, '本地任务总数'),
          h('div', { className: 'status-value tabular' }, formatNumber(totalTasks)),
          h(
            'div',
            { className: 'status-meta tabular' },
            `自动化 ${counts.automation || 0} · 签到 ${counts.signer || 0} · 监控 ${counts.monitor || 0}`
          )
        )
      )
    );
  }

  // Two-column operational workspace: Tasks table + Quick Templates
  const tasks = Array.isArray(ov.tasks) ? ov.tasks : [];
  const tasksCard = h(
    'section',
    { className: 'surface' },
    h(
      'div',
      { className: 'surface-head' },
      h('h2', { className: 'surface-title tabular' }, `已有任务 (${tasks.length})`),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-sm has-leading-icon',
          onClick: () => ctx.navigate({ view: 'tasks', kind: 'automation', name: null, mode: 'form' }, { newBlank: true }),
        },
        icon('plus', { size: 14 }),
        '新建任务'
      )
    )
  );

  if (!tasks.length) {
    tasksCard.appendChild(
      h(
        'div',
        { className: 'empty-state' },
        icon('automation', { size: 22 }),
        h('span', null, '当前尚无已保存的任务，可从右侧模板快速创建。')
      )
    );
  } else {
    const hasRunning = tasks.some((t) => Boolean(t.running_pid));
    const tbody = h('tbody');
    tasks.forEach((t) => {
      const meta = KIND_META[t.kind] || { short: t.kind };
      tbody.appendChild(
        h(
          'tr',
          null,
          h(
            'td',
            null,
            h(
              'button',
              {
                type: 'button',
                className: 'btn btn-sm btn-ghost mono task-name-link',
                style: 'padding-inline:4px; height:auto; font-weight:600;',
                onClick: () => ctx.navigate({ view: 'tasks', kind: t.kind, name: t.name, mode: 'form' }),
              },
              t.name
            )
          ),
          h('td', null, h('span', { className: `pill ${t.kind === 'automation' ? 'pill-accent' : t.kind === 'signer' ? 'pill-ok' : 'pill-sleep'}` }, meta.short)),
          h('td', { className: 'muted col-summary', title: t.meta || '' }, h('div', { className: 'truncate' }, t.meta || '—')),
          h('td', { className: 'muted mono tabular col-updated', style: 'font-size:12px; white-space:nowrap;' }, t.updated_at || '—'),
          hasRunning
            ? h(
                'td',
                { className: 'col-status', style: 'text-align:right; white-space:nowrap;' },
                t.running_pid ? h('span', { className: 'pill pill-ok tabular' }, `PID ${t.running_pid}`) : null
              )
            : null
        )
      );
    });
    tasksCard.appendChild(
      h(
        'div',
        { style: 'overflow-x:auto;' },
        h(
          'table',
          { className: `data-table overview-table ${hasRunning ? '' : 'no-status-col'}` },
          h(
            'thead',
            null,
            h(
              'tr',
              null,
              h('th', { className: 'col-name' }, '名称'),
              h('th', { className: 'col-kind' }, '类型'),
              h('th', { className: 'col-summary' }, '摘要'),
              h('th', { className: 'col-updated' }, '更新时间'),
              hasRunning ? h('th', { className: 'col-status', style: 'text-align:right;' }, '状态') : null
            )
          ),
          tbody
        )
      )
    );
  }

  // Templates panel
  const tplCard = h(
    'section',
    { className: 'surface' },
    h(
      'div',
      { className: 'surface-head' },
      h('h2', { className: 'surface-title' }, '通用任务模板'),
      h('span', { className: 'field-hint' }, '点击套用草稿')
    )
  );
  const tplList = h('div', { className: 'tpl-list' });
  const tplEntries = Object.entries(state.templates || {});
  if (!tplEntries.length) {
    tplList.appendChild(h('div', { className: 'empty-state' }, '暂无模板'));
  } else {
    for (const [key, tpl] of tplEntries) {
      tplList.appendChild(
        h(
          'button',
          {
            type: 'button',
            className: 'tpl-item',
            onClick: () => ctx.applyTemplate(key),
          },
          h('span', { className: 'tpl-glyph' }, icon(tpl.kind || 'automation', { size: 15 })),
          h(
            'div',
            { className: 'min-w-0', style: 'flex:1;' },
            h(
              'div',
              { className: 'row-between', style: 'gap:6px;' },
              h('span', { className: 'tpl-title' }, tpl.title),
              h('span', { className: 'pill' }, (KIND_META[tpl.kind] || {}).short || tpl.kind)
            ),
            h('div', { className: 'tpl-desc' }, tpl.description || '')
          )
        )
      );
    }
  }
  tplCard.appendChild(tplList);

  wrap.appendChild(h('div', { className: 'overview-grid' }, tasksCard, tplCard));
  return wrap;
}
