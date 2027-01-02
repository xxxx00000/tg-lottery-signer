/** Registry of the 4 complete UI design systems (shell, feedback, icon stroke, labels). */

export const STYLE_DEFS = Object.freeze([
  Object.freeze({
    id: 'apple',
    label: 'Apple 精致桌面',
    shortLabel: 'Apple',
    desc: 'macOS 可折叠 Vibrancy 侧栏、统一工具栏与 Liquid Glass 功能层',
    shell: 'macos-sidebar',
    feedback: 'toast',
    iconStroke: 1.65,
    swatches: Object.freeze({
      light: ['#f2f2f7', '#ffffff', '#0071ec'],
      dark: ['#000000', '#1c1c1e', '#0a84ff'],
    }),
  }),
  Object.freeze({
    id: 'material3',
    label: 'Material 3 动态',
    shortLabel: 'Material 3',
    desc: 'M3 自适应 Navigation Rail、色调容器层次、Extended FAB 与底部 Snackbar',
    shell: 'm3-rail',
    feedback: 'snackbar',
    iconStroke: 1.75,
    swatches: Object.freeze({
      light: ['#fdf7ff', '#e9ddff', '#65558f'],
      dark: ['#141218', '#4d3d75', '#cfbcff'],
    }),
  }),
  Object.freeze({
    id: 'nothing',
    label: 'Nothing 极客工业',
    shortLabel: 'Nothing',
    desc: '无侧栏顶置括号命令栏、等宽点阵排版、硬朗线框、分段进度与克制红点',
    shell: 'nothing-command',
    feedback: 'inline',
    iconStroke: 1.5,
    swatches: Object.freeze({
      light: ['#f5f5f5', '#ffffff', '#d71921'],
      dark: ['#000000', '#111111', '#d71921'],
    }),
  }),
  Object.freeze({
    id: 'spatial',
    label: 'Spatial 空间玻璃',
    shortLabel: 'Spatial',
    desc: 'visionOS 悬浮主玻璃窗、左侧与底部外挂胶囊 Ornament 及凝视悬停光晕',
    shell: 'spatial-ornament',
    feedback: 'glass-pill',
    iconStroke: 1.65,
    swatches: Object.freeze({
      light: ['#dde6f2', 'rgba(255,255,255,0.78)', '#0066cc'],
      dark: ['#141822', 'rgba(40,44,54,0.78)', '#64b5ff'],
    }),
  }),
]);

export const STYLE_MAP = Object.freeze(Object.fromEntries(STYLE_DEFS.map((d) => [d.id, d])));

export function getStyleDef(id) {
  return STYLE_MAP[id] || STYLE_MAP.apple;
}
