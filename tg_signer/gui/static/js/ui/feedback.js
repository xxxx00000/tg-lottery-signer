/** Polymorphic notice feedback presenter: Toast (Apple) / Snackbar (M3) / Inline (Nothing) / Glass Pill (Spatial). */

import { h, replaceContent } from '../dom.js';
import { icon } from '../icons.js';
import { getStyleDef } from './style_registry.js';

export function formatInlineBracketStatus(status) {
  if (!status || !status.message) return '[READY]';
  const type = status.type;
  if (type === 'ok') return `[SAVED] ${status.message}`;
  if (type === 'err') return `[ERROR] ${status.message}`;
  if (type === 'loading') return `[LOADING…] ${status.message}`;
  return `[INFO] ${status.message}`;
}

export function renderFeedbackRegion(state, ctx) {
  const root = document.getElementById('toastRoot');
  if (!root) return;
  const styleDef = getStyleDef(state.uiStyle);
  const mode = styleDef.feedback;

  root.dataset.feedbackMode = mode;

  // Nothing strictly forbids floating toast popups — inline status lives inside the command bar.
  if (mode === 'inline') {
    replaceContent(root);
    const inlineEl = document.getElementById('nothingInlineStatus');
    if (inlineEl) {
      const st = state.lastStatus;
      inlineEl.textContent = formatInlineBracketStatus(st);
      inlineEl.dataset.statusType = st?.type || 'idle';
    }
    return;
  }

  const notices = state.notices || [];
  if (!notices.length) {
    replaceContent(root);
    return;
  }

  const items = notices.map((n) => {
    if (mode === 'snackbar') {
      return h(
        'div',
        { className: `toast snackbar toast-${n.type}`, role: 'status' },
        icon(n.type === 'ok' ? 'check' : n.type === 'err' ? 'alert' : 'overview', { size: 15 }),
        h('span', { className: 'toast-text' }, n.message),
        h(
          'button',
          {
            type: 'button',
            className: 'snackbar-dismiss',
            'aria-label': '关闭提示',
            onClick: () => ctx.dismissNotice(n.id),
          },
          icon('close', { size: 13 })
        )
      );
    }

    return h(
      'div',
      { className: `toast ${mode === 'glass-pill' ? 'toast-glass' : ''} toast-${n.type}`, role: 'status' },
      icon(n.type === 'ok' ? 'check' : n.type === 'err' ? 'alert' : 'overview', { size: 15 }),
      h('span', { className: 'toast-text' }, n.message)
    );
  });

  replaceContent(root, ...items);
}
