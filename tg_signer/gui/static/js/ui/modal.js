/** Accessible confirm / input modal adapted per active UI style (Esc, focus return, overscroll contain). */

import { h, replaceContent } from '../dom.js';
import { getStyleDef } from './style_registry.js';

export function showConfirmModal({ title, description, confirmLabel = '确认', danger = false, inputConfig = null }, uiStyle = 'apple') {
  return new Promise((resolve) => {
    const root = document.getElementById('modalRoot');
    if (!root) {
      resolve(null);
      return;
    }
    const appEl = document.getElementById('app');
    const prevFocus = document.activeElement;
    const isNothing = getStyleDef(uiStyle).id === 'nothing';
    let inputEl = null;

    if (appEl) appEl.inert = true;

    const close = (result) => {
      document.removeEventListener('keydown', onKey);
      if (appEl) appEl.inert = false;
      replaceContent(root);
      if (prevFocus && typeof prevFocus.focus === 'function') prevFocus.focus();
      resolve(result);
    };

    const onKey = (e) => {
      if (e.key === 'Escape') close(null);
    };
    document.addEventListener('keydown', onKey);

    if (inputConfig) {
      inputEl = h('input', {
        type: 'text',
        className: 'mono',
        value: inputConfig.value || '',
        placeholder: inputConfig.placeholder || '',
        'aria-label': inputConfig.label || title,
        autocomplete: 'off',
        spellcheck: 'false',
      });
    }

    const confirmBtn = h(
      'button',
      {
        type: 'button',
        className: `btn ${danger ? 'btn-danger' : 'btn-primary'}`,
        onClick: () => close(inputEl ? inputEl.value.trim() : true),
      },
      confirmLabel
    );

    const header = h(
      'div',
      { className: 'row-between', style: 'gap:10px; align-items:flex-start;' },
      h('h2', { id: 'modalTitle', className: 'modal-title' }, title),
      isNothing
        ? h(
            'button',
            {
              type: 'button',
              className: 'btn btn-ghost btn-sm mono',
              'aria-label': '关闭弹窗',
              onClick: () => close(null),
            },
            '[ X ]'
          )
        : null
    );

    const panel = h(
      'div',
      { className: 'modal-panel', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'modalTitle' },
      header,
      description ? h('p', { className: 'modal-desc' }, description) : null,
      inputEl,
      h(
        'div',
        { className: 'row', style: 'justify-content:flex-end; gap:8px;' },
        h('button', { type: 'button', className: 'btn', onClick: () => close(null) }, '取消'),
        confirmBtn
      )
    );

    const backdrop = h(
      'div',
      {
        className: 'modal-backdrop',
        onClick: (e) => { if (e.target === backdrop) close(null); },
      },
      panel
    );
    replaceContent(root, backdrop);
    if (inputEl) inputEl.focus();
    else confirmBtn.focus();
  });
}
