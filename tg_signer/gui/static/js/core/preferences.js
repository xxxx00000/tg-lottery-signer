/** Pure appearance preference helpers and theme-color mapping (zero DOM dependency). */

export const THEME_KEY = 'app-theme';
export const STYLE_KEY = 'app-ui-style';
export const SIDEBAR_KEY = 'app-sidebar-collapsed';

export const VALID_THEMES = Object.freeze(['light', 'dark', 'system']);
export const VALID_STYLES = Object.freeze(['apple', 'material3', 'nothing', 'spatial']);
export const DEFAULT_STYLE = 'apple';
export const DEFAULT_THEME = 'system';

export const THEME_COLOR_MAP = Object.freeze({
  apple: Object.freeze({ light: '#f2f2f7', dark: '#000000' }),
  material3: Object.freeze({ light: '#fdf7ff', dark: '#141218' }),
  nothing: Object.freeze({ light: '#f5f5f5', dark: '#000000' }),
  spatial: Object.freeze({ light: '#dde6f2', dark: '#141822' }),
});

export function normalizeThemePref(raw) {
  return VALID_THEMES.includes(raw) ? raw : DEFAULT_THEME;
}

export function normalizeUiStyle(raw) {
  return VALID_STYLES.includes(raw) ? raw : DEFAULT_STYLE;
}

export function resolveEffectiveTheme(pref, systemDark = false) {
  const safe = normalizeThemePref(pref);
  if (safe === 'system') return systemDark ? 'dark' : 'light';
  return safe;
}

export function getThemeColor(style, resolvedTheme) {
  const safeStyle = normalizeUiStyle(style);
  const mode = resolvedTheme === 'dark' ? 'dark' : 'light';
  return THEME_COLOR_MAP[safeStyle][mode];
}

export function createMemoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial).map(([k, v]) => [k, String(v)]));
  return {
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, val) {
      map.set(key, String(val));
    },
    removeItem(key) {
      map.delete(key);
    },
  };
}

function safeGet(storage, key) {
  if (!storage || typeof storage.getItem !== 'function') return null;
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
}

function safeSet(storage, key, val) {
  if (!storage || typeof storage.setItem !== 'function') return;
  try {
    storage.setItem(key, String(val));
  } catch {
    // Storage may be blocked in restricted contexts.
  }
}

export function loadPreferences(storage) {
  return {
    themePref: normalizeThemePref(safeGet(storage, THEME_KEY)),
    uiStyle: normalizeUiStyle(safeGet(storage, STYLE_KEY)),
    sidebarCollapsed: safeGet(storage, SIDEBAR_KEY) === '1',
  };
}

export function saveThemePref(storage, pref) {
  const safe = normalizeThemePref(pref);
  safeSet(storage, THEME_KEY, safe);
  return safe;
}

export function saveUiStyle(storage, style) {
  const safe = normalizeUiStyle(style);
  safeSet(storage, STYLE_KEY, safe);
  return safe;
}

export function saveSidebarCollapsed(storage, collapsed) {
  const next = Boolean(collapsed);
  safeSet(storage, SIDEBAR_KEY, next ? '1' : '0');
  return next;
}
