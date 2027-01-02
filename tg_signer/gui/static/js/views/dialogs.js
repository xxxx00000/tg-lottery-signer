/** Read-only Telegram Dialogs & Forum Topics query view. */

import { h, replaceContent } from '../dom.js';
import { icon } from '../icons.js';

export function renderDialogsView(state, ctx) {
  const wrap = h('div', { className: 'stack', style: 'gap:14px;' });

  const filterInput = h('input', {
    id: 'dialogsFilterInput',
    type: 'text',
    style: 'max-width:260px;',
    placeholder: '筛选群组名称、@username 或 ID…',
    'aria-label': '筛选对话列表',
    autocomplete: 'off',
    spellcheck: 'false',
  });

  const bodyMount = h('div');

  const renderRows = () => {
    const q = (filterInput.value || '').trim().toLowerCase();
    const list = (state.dialogs || []).filter((d) => {
      if (!q) return true;
      return `${d.title} ${d.username} ${d.id}`.toLowerCase().includes(q);
    });

    if (!state.dialogsLoaded) {
      replaceContent(
        bodyMount,
        h(
          'div',
          { className: 'empty-state' },
          icon('dialogs', { size: 22 }),
          h('span', null, '点击右上角“拉取对话列表”，只读查询最近对话与论坛话题 ID（优先使用 session_string 不抢锁）。')
        )
      );
      return;
    }

    if (!list.length) {
      replaceContent(bodyMount, h('div', { className: 'empty-state' }, '无匹配对话'));
      return;
    }

    const tbody = h('tbody');
    list.forEach((d) => {
      const topics = Array.isArray(d.topics) ? d.topics : [];
      tbody.appendChild(
        h(
          'tr',
          null,
          h(
            'td',
            null,
            h('div', { style: 'font-weight:600;' }, d.title || String(d.id)),
            d.username ? h('div', { className: 'muted mono', style: 'font-size:12px;' }, d.username) : null,
            topics.length
              ? h(
                  'div',
                  { className: 'topic-grid' },
                  ...topics.map((tp) =>
                    h(
                      'button',
                      {
                        type: 'button',
                        className: 'chip mono tabular',
                        title: '点击复制话题 message_thread_id',
                        onClick: () => ctx.copyValue(String(tp.id), `已复制话题 ID：${tp.id}`),
                      },
                      `${tp.title} · ${tp.id}`
                    )
                  )
                )
              : null
          ),
          h('td', null, h('span', { className: 'pill' }, d.type || 'CHAT')),
          h(
            'td',
            { className: 'mono tabular', style: 'white-space:nowrap;' },
            h(
              'button',
              {
                type: 'button',
                className: 'btn btn-sm btn-ghost mono has-trailing-icon',
                title: '点击复制 chat_id',
                onClick: () => ctx.copyValue(String(d.id), `已复制 chat_id：${d.id}`),
              },
              String(d.id),
              icon('copy', { size: 13 })
            )
          )
        )
      );
    });

    replaceContent(
      bodyMount,
      h(
        'div',
        { style: 'overflow-x:auto;' },
        h(
          'table',
          { className: 'data-table' },
          h('thead', null, h('tr', null, h('th', null, '对话与论坛话题'), h('th', null, '类型'), h('th', null, 'chat_id'))),
          tbody
        )
      )
    );
  };

  filterInput.addEventListener('input', renderRows);
  renderRows();

  wrap.appendChild(
    h(
      'section',
      { className: 'surface' },
      h(
        'div',
        { className: 'surface-head' },
        h('div', { className: 'row', style: 'gap:10px; flex:1;' }, filterInput),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-primary has-leading-icon',
            onClick: () => ctx.fetchDialogs(),
          },
          icon('refresh', { size: 14 }),
          '拉取对话列表'
        )
      ),
      bodyMount
    )
  );
  return wrap;
}
