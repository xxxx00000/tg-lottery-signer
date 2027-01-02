/** Proof Master-Detail Task Workspace — Inspector beside live Signal Pipeline Preview. */

import { h, replaceContent } from '../dom.js';
import { renderAutomationEditor } from '../editors/automation.js';
import { renderMonitorEditor } from '../editors/monitor.js';
import { renderPipelinePreview } from '../editors/pipeline_preview.js';
import { renderSignerEditor } from '../editors/signer.js';
import { icon } from '../icons.js';
import { KIND_META } from '../schemas.js';

export function renderTasksView(state, ctx) {
  const ed = state.editor;
  const meta = KIND_META[ed.kind] || KIND_META.automation;

  const shell = h('div', { className: 'tasks-shell' });

  // 1. Task Index List (Left rail inside view)
  const listPanel = h(
    'aside',
    { className: 'surface task-index-panel', 'aria-label': `${meta.label}列表` },
    h(
      'div',
      { className: 'surface-head', style: 'padding:10px 12px;' },
      h('span', { className: 'surface-title tabular', style: 'font-size:13px;' }, `${meta.short} (${state.tasks.length})`),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-sm btn-ghost has-leading-icon',
          onClick: () => ctx.startBlankTask(ed.kind),
        },
        icon('plus', { size: 13 }),
        '新建'
      )
    )
  );

  const scrollList = h('div', { className: 'task-index-scroll', role: 'listbox', 'aria-label': '任务列表' });
  if (!state.tasks.length) {
    scrollList.appendChild(h('div', { className: 'empty-state', style: 'padding:18px 8px;' }, `暂无${meta.short}任务`));
  } else {
    state.tasks.forEach((item) => {
      const selected = !ed.isNew && ed.originalName === item.name;
      scrollList.appendChild(
        h(
          'button',
          {
            type: 'button',
            role: 'option',
            className: 'task-row',
            'aria-selected': selected ? 'true' : 'false',
            onClick: () => ctx.selectTask(ed.kind, item.name),
          },
          h(
            'div',
            { className: 'task-row-name' },
            h('span', { className: 'truncate mono' }, item.name),
            item.running_pid ? h('span', { className: 'dot dot-ok', title: `运行中 PID ${item.running_pid}` }) : null
          ),
          h('div', { className: 'task-row-meta' }, item.meta || item.updated_at || '')
        )
      );
    });
  }
  listPanel.appendChild(scrollList);
  shell.appendChild(listPanel);

  // 2. Proof Workspace (Editor + Live Signal Pipeline Preview)
  const workspace = h('div', { className: `proof-workspace ${ed.mode === 'json' ? 'json-wide' : ''}` });

  const editorCard = h('section', { className: 'surface' });

  // Toolbar: Name + Draft pill + Mode switch
  const dirtyBadge = h(
    'span',
    {
      id: 'editorDirtyBadge',
      className: `pill ${ed.dirty ? 'pill-warn' : ed.isNew ? 'pill-accent' : 'pill-ok'}`,
    },
    ed.dirty ? '未保存草稿' : ed.isNew ? '新建草稿' : '已保存'
  );

  const nameInput = h('input', {
    id: 'taskNameInput',
    type: 'text',
    className: 'mono',
    style: 'max-width:240px;',
    value: ed.name,
    placeholder: '例如 task_1…',
    'aria-label': '任务名称',
    autocomplete: 'off',
    spellcheck: 'false',
    onInput: (e) => ctx.updateName(e.target.value),
  });

  const toolbar = h(
    'div',
    { className: 'surface-head', style: 'flex-wrap:wrap; gap:10px;' },
    h(
      'div',
      { className: 'row', style: 'gap:10px;' },
      h('label', { for: 'taskNameInput', className: 'field-hint', style: 'font-weight:600; white-space:nowrap;' }, '任务名'),
      nameInput,
      dirtyBadge
    ),
    h(
      'div',
      { className: 'row', style: 'gap:8px;' },
      h(
        'div',
        { className: 'seg', role: 'group', 'aria-label': '编辑模式' },
        h(
          'button',
          {
            type: 'button',
            className: 'seg-btn',
            'aria-pressed': ed.mode === 'form' ? 'true' : 'false',
            onClick: () => ctx.switchEditorMode('form'),
          },
          '结构表单'
        ),
        h(
          'button',
          {
            type: 'button',
            className: 'seg-btn',
            'aria-pressed': ed.mode === 'json' ? 'true' : 'false',
            onClick: () => ctx.switchEditorMode('json'),
          },
          '高级 JSON'
        )
      )
    )
  );
  editorCard.appendChild(toolbar);

  // Status feedback banner mount
  const statusMount = h('div', { id: 'editorStatusMount', style: 'padding:0 16px;' });
  updateStatusBanner(statusMount, ed.status);
  editorCard.appendChild(statusMount);

  // Body (Form or JSON)
  const previewMount = h('div', { id: 'pipelinePreviewMount' });
  const refreshPreview = () => {
    replaceContent(previewMount, renderPipelinePreview(ed.kind, ed.config));
  };

  const updateDirty = (mutator) => {
    ctx.store.updateEditorConfig(mutator, { rerender: false });
    syncDirtyControls(ctx.store.state.editor.dirty);
    refreshPreview();
  };

  const updateFull = (mutator) => {
    ctx.store.updateEditorConfig(mutator, { rerender: true });
  };

  if (ed.mode === 'json') {
    editorCard.appendChild(
      h(
        'div',
        { className: 'surface-body stack', style: 'gap:10px;' },
        h('div', { className: 'field-hint' }, '修改 JSON 后可点击“校验配置”确认 Pydantic 模型合法性，切换回“结构表单”前会自动解析同步。'),
        h(
          'textarea',
          {
            id: 'jsonEditorTextarea',
            className: 'code-area',
            'aria-label': '任务配置 JSON',
            autocomplete: 'off',
            spellcheck: 'false',
            onInput: (e) => {
              ctx.store.updateJsonDraft(e.target.value);
              syncDirtyControls(ctx.store.state.editor.dirty);
            },
          },
          ed.jsonDraft
        )
      )
    );
  } else {
    if (ed.kind === 'automation') {
      editorCard.appendChild(renderAutomationEditor(ed.config, { updateFull, updateDirty }));
    } else if (ed.kind === 'signer') {
      editorCard.appendChild(renderSignerEditor(ed.config, { updateFull, updateDirty }));
    } else {
      editorCard.appendChild(renderMonitorEditor(ed.config, { updateFull, updateDirty }));
    }
  }

  // Footer actions (single primary filled CTA per view)
  const footer = h(
    'div',
    { className: 'surface-head', style: 'border-top:1px solid var(--border-subtle); border-bottom:0; flex-wrap:wrap;' },
    h(
      'div',
      { className: 'row', style: 'gap:8px;' },
      h(
        'button',
        {
          type: 'button',
          className: 'btn has-leading-icon',
          disabled: ed.isNew || !ed.originalName || ed.busy,
          onClick: () => ctx.promptRenameTask(),
        },
        icon('edit', { size: 14 }),
        '重命名'
      ),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-danger has-leading-icon',
          disabled: ed.isNew || !ed.originalName || ed.busy,
          onClick: () => ctx.promptDeleteTask(),
        },
        icon('trash', { size: 14 }),
        '删除'
      )
    ),
    h(
      'div',
      { className: 'row', style: 'gap:8px;' },
      h(
        'button',
        {
          id: 'editorRevertBtn',
          type: 'button',
          className: 'btn has-leading-icon',
          disabled: !ed.dirty || ed.busy,
          onClick: () => ctx.revertTask(),
        },
        icon('undo', { size: 14 }),
        '还原草稿'
      ),
      h(
        'button',
        {
          type: 'button',
          className: 'btn has-leading-icon',
          disabled: ed.busy,
          onClick: () => ctx.validateCurrentTask(),
        },
        icon('check', { size: 14 }),
        '校验配置'
      ),
      h(
        'button',
        {
          type: 'button',
          className: 'btn btn-primary has-leading-icon',
          disabled: ed.busy,
          onClick: () => ctx.saveCurrentTask(),
        },
        icon('check', { size: 14, strokeWidth: 2 }),
        ed.busy ? '保存中…' : '保存任务'
      )
    )
  );
  editorCard.appendChild(footer);
  workspace.appendChild(editorCard);

  // Live Signal Pipeline Preview panel (shown beside inspector in form mode)
  if (ed.mode !== 'json') {
    refreshPreview();
    workspace.appendChild(
      h(
        'aside',
        { className: 'surface proof-preview-panel', 'aria-label': '实时执行流预览' },
        h(
          'div',
          { className: 'surface-head' },
          h('h2', { className: 'surface-title' }, '执行流预览'),
          h('span', { className: 'field-hint' }, '实时联动')
        ),
        h('div', { className: 'surface-body' }, previewMount)
      )
    );
  }

  shell.appendChild(workspace);
  return shell;
}

export function syncDirtyControls(dirty, busy = false) {
  const badge = document.getElementById('editorDirtyBadge');
  if (badge) {
    badge.className = `pill ${dirty ? 'pill-warn' : 'pill-ok'}`;
    badge.textContent = dirty ? '未保存草稿' : '已保存';
  }
  const revertBtn = document.getElementById('editorRevertBtn');
  if (revertBtn) {
    revertBtn.disabled = !dirty || busy;
  }
}

export function updateStatusBanner(mount, status) {
  if (!mount) return;
  if (!status || !status.message) {
    replaceContent(mount);
    mount.style.paddingTop = '0';
    mount.style.paddingBottom = '0';
    return;
  }
  mount.style.paddingTop = '10px';
  mount.style.paddingBottom = '4px';
  const cls = status.type === 'ok' ? 'feedback-ok' : status.type === 'err' ? 'feedback-err' : 'feedback-warn';
  replaceContent(
    mount,
    h(
      'div',
      { className: `feedback ${cls}`, role: 'status', 'aria-live': 'polite' },
      icon(status.type === 'ok' ? 'check' : 'alert', { size: 15 }),
      h('span', null, status.message)
    )
  );
}
