/** Chunked Log Console view with pauseable auto-scroll and clean timer disposal. */

import { formatNumber, h, replaceContent } from '../dom.js';
import { icon } from '../icons.js';

export function renderLogsView(state, ctx) {
  const logs = state.logs;
  const logFiles = state.overview?.log_files || ['autostart.log', 'tg-signer.log', 'warn.log', 'error.log'];

  const fileSelect = h(
    'select',
    {
      id: 'logFileSelect',
      style: 'width:160px; height:30px;',
      'aria-label': '选择日志文件',
      onChange: (e) => {
        logs.file = e.target.value;
        ctx.loadLogs();
      },
    },
    ...logFiles.map((f) => h('option', { value: f, selected: logs.file === f }, f))
  );

  const linesSelect = h(
    'select',
    {
      id: 'logLinesSelect',
      style: 'width:110px; height:30px;',
      'aria-label': '显示行数',
      onChange: (e) => {
        logs.lines = Number(e.target.value) || 150;
        ctx.loadLogs();
      },
    },
    ...[100, 150, 300, 500, 1000].map((n) => h('option', { value: String(n), selected: logs.lines === n }, `末尾 ${n} 行`))
  );

  const preBox = h('pre', { id: 'logContentBox', className: 'log-viewer', tabindex: '0', 'aria-label': '日志输出' });
  const pathDesc = h(
    'div',
    { id: 'logPathDesc', className: 'mono muted tabular', style: 'padding:8px 14px; font-size:12px; border-bottom:1px solid var(--border-subtle);' },
    logs.exists
      ? `${logs.path} · 显示末尾 ${formatNumber(logs.count)} / 共 ${formatNumber(logs.total)} 行`
      : logs.path
      ? `${logs.path} · 尚无日志文件`
      : '等待读取日志…'
  );

  const applyFilter = () => {
    const q = (logs.filter || '').trim().toLowerCase();
    const lines = (logs.content || '').split('\n');
    const filtered = q ? lines.filter((line) => line.toLowerCase().includes(q)) : lines;
    preBox.textContent = filtered.join('\n') || '(暂无匹配日志)';
    if (logs.autoScroll) {
      preBox.scrollTop = preBox.scrollHeight;
    }
  };

  const filterInput = h('input', {
    id: 'logFilterInput',
    type: 'text',
    style: 'width:210px; height:30px;',
    value: logs.filter || '',
    placeholder: '筛选关键词 / ERROR…',
    'aria-label': '筛选日志内容',
    autocomplete: 'off',
    spellcheck: 'false',
    onInput: (e) => {
      logs.filter = e.target.value;
      applyFilter();
    },
  });

  applyFilter();

  return h(
    'section',
    { className: 'surface' },
    h(
      'div',
      { className: 'surface-head', style: 'flex-wrap:wrap; gap:8px;' },
      h('div', { className: 'row', style: 'gap:8px;' }, fileSelect, linesSelect, filterInput),
      h(
        'div',
        { className: 'row', style: 'gap:12px;' },
        h(
          'label',
          { className: 'check-label' },
          h('input', {
            type: 'checkbox',
            checked: Boolean(logs.autoScroll),
            onChange: (e) => { logs.autoScroll = e.target.checked; },
          }),
          '自动滚底'
        ),
        h(
          'label',
          { className: 'check-label' },
          h('input', {
            type: 'checkbox',
            checked: Boolean(logs.autoRefresh),
            onChange: (e) => ctx.setLogAutoRefresh(e.target.checked),
          }),
          '每 3s 刷新'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'btn btn-sm has-leading-icon',
            onClick: () => ctx.loadLogs(),
          },
          icon('refresh', { size: 13 }),
          '立即刷新'
        )
      )
    ),
    pathDesc,
    preBox
  );
}

export function patchLogOutput(state) {
  const preBox = document.getElementById('logContentBox');
  const pathDesc = document.getElementById('logPathDesc');
  const logs = state.logs;
  if (pathDesc) {
    pathDesc.textContent = logs.exists
      ? `${logs.path} · 显示末尾 ${formatNumber(logs.count)} / 共 ${formatNumber(logs.total)} 行`
      : `${logs.path} · 尚无日志文件`;
  }
  if (preBox) {
    const q = (logs.filter || '').trim().toLowerCase();
    const lines = (logs.content || '').split('\n');
    const filtered = q ? lines.filter((line) => line.toLowerCase().includes(q)) : lines;
    preBox.textContent = filtered.join('\n') || '(暂无匹配日志)';
    if (logs.autoScroll) preBox.scrollTop = preBox.scrollHeight;
  }
}

export { replaceContent };
