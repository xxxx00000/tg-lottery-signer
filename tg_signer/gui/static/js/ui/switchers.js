/** Shared UI Style switcher, Light/Dark/System theme switcher, and System Appearance cards. */

import { h } from '../dom.js';
import { icon } from '../icons.js';
import { STYLE_DEFS } from './style_registry.js';

export function renderStyleSwitcher(state, ctx, { compact = true } = {}) {
  const activeStyle = state.uiStyle || 'apple';
  return h(
    'div',
    {
      className: `seg style-seg ${compact ? 'is-compact' : ''}`,
      role: 'group',
      'aria-label': 'UI 风格切换',
    },
    ...STYLE_DEFS.map((def) =>
      h(
        'button',
        {
          type: 'button',
          className: 'seg-btn style-seg-btn',
          dataset: { styleBtn: def.id },
          'aria-pressed': activeStyle === def.id ? 'true' : 'false',
          title: `${def.label} — ${def.desc}`,
          onClick: () => ctx.setUiStyle(def.id),
        },
        def.id === 'material3' ? 'M3' : def.shortLabel
      )
    )
  );
}

export function renderThemeSwitcher(state, ctx) {
  const themePref = state.themePref || 'system';
  return h(
    'div',
    { className: 'seg theme-seg', role: 'group', 'aria-label': '浅色深色切换' },
    ...[
      { id: 'light', iconName: 'sun', label: '浅色主题' },
      { id: 'dark', iconName: 'moon', label: '深色主题' },
      { id: 'system', iconName: 'laptop', label: '跟随系统主题' },
    ].map((t) =>
      h(
        'button',
        {
          type: 'button',
          className: 'seg-btn icon-only',
          dataset: { themeBtn: t.id },
          'aria-label': t.label,
          'aria-pressed': themePref === t.id ? 'true' : 'false',
          title: t.label,
          onClick: () => ctx.setThemePref(t.id),
        },
        icon(t.iconName, { size: 14 })
      )
    )
  );
}

export function renderAppearanceCard(state, ctx) {
  const resolved = state.resolvedTheme === 'dark' ? 'dark' : 'light';
  const activeStyle = state.uiStyle || 'apple';
  const themePref = state.themePref || 'system';

  return h(
    'section',
    { className: 'surface', 'aria-label': '界面风格与主题设置' },
    h(
      'div',
      { className: 'surface-head', style: 'flex-wrap:wrap; gap:10px;' },
      h(
        'div',
        { className: 'row', style: 'gap:8px;' },
        icon('layers', { size: 15 }),
        h('h2', { className: 'surface-title' }, '外观风格与明暗主题')
      ),
      h(
        'span',
        { className: 'pill pill-accent' },
        `${(STYLE_DEFS.find((d) => d.id === activeStyle) || STYLE_DEFS[0]).label} · ${resolved === 'dark' ? '深色' : '浅色'}`
      )
    ),
    h(
      'div',
      { className: 'surface-body stack', style: 'gap:12px;' },
      h(
        'div',
        { className: 'appearance-grid', role: 'radiogroup', 'aria-label': '选择 UI 风格' },
        ...STYLE_DEFS.map((def) => {
          const active = activeStyle === def.id;
          const colors = def.swatches[resolved] || def.swatches.light;
          return h(
            'button',
            {
              type: 'button',
              role: 'radio',
              'aria-checked': active ? 'true' : 'false',
              className: `style-card ${active ? 'is-active' : ''}`,
              dataset: { styleCard: def.id },
              onClick: () => ctx.setUiStyle(def.id),
            },
            h(
              'div',
              { className: 'style-card-preview', style: `background:${colors[0]};` },
              h(
                'div',
                {
                  className: `mini-shell mini-${def.id}`,
                  'aria-hidden': 'true',
                },
                def.id === 'nothing'
                  ? h('div', { className: 'mini-topbar', style: `background:${colors[1]}; border-bottom:1px solid ${colors[2]};` })
                  : h('div', { className: 'mini-rail', style: `background:${colors[1]};` }),
                h(
                  'div',
                  { className: 'mini-body' },
                  h('span', { className: 'mini-pill', style: `background:${colors[2]};` }),
                  h('span', { className: 'mini-line', style: `background:${colors[1]};` })
                )
              )
            ),
            h(
              'div',
              { className: 'style-card-info' },
              h(
                'div',
                { className: 'row-between', style: 'gap:6px;' },
                h('span', { className: 'style-card-title' }, def.label),
                active ? h('span', { className: 'pill pill-accent' }, '当前') : null
              ),
              h('div', { className: 'style-card-desc' }, def.desc)
            )
          );
        })
      ),
      h(
        'div',
        { className: 'field-hint' },
        `当前偏好：${themePref === 'system' ? `跟随系统（解析为${resolved === 'dark' ? '深色' : '浅色'}）` : themePref === 'dark' ? '深色' : '浅色'} · 已持久化到浏览器本地存储（首屏无闪屏）。`
      )
    )
  );
}
