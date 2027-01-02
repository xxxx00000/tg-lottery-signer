/** Single monochrome linear SVG icon registry using currentColor and aria-hidden. */

const SVG_NS = 'http://www.w3.org/2000/svg';

let defaultStrokeWidth = 1.65;

export function setDefaultIconStroke(width) {
  const num = Number(width);
  if (Number.isFinite(num) && num >= 1 && num <= 3) defaultStrokeWidth = num;
}

const PATHS = {
  brand: ['<path d="M22 2 11 13"/>', '<path d="M22 2 15 22l-4-9-9-4z"/>'],
  overview: [
    '<rect width="7" height="9" x="3" y="3" rx="1"/>',
    '<rect width="7" height="5" x="14" y="3" rx="1"/>',
    '<rect width="7" height="9" x="14" y="12" rx="1"/>',
    '<rect width="7" height="5" x="3" y="16" rx="1"/>',
  ],
  automation: ['<path d="M13 2 3 14h9l-1 8 10-12h-9z"/>'],
  signer: [
    '<rect width="18" height="18" x="3" y="4" rx="2"/>',
    '<path d="M16 2v4M8 2v4M3 10h18"/>',
    '<path d="m9 15 2 2 4-4"/>',
  ],
  monitor: [
    '<path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/>',
    '<path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/>',
    '<circle cx="12" cy="12" r="2"/>',
    '<path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/>',
    '<path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/>',
  ],
  dialogs: ['<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'],
  system: [
    '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3"/>',
    '<path d="M2 14h4M10 8h4M18 16h4"/>',
  ],
  logs: ['<path d="m4 17 6-6-6-6"/>', '<path d="M12 19h8"/>'],
  sun: [
    '<circle cx="12" cy="12" r="4"/>',
    '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
  ],
  moon: ['<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>'],
  laptop: [
    '<rect width="20" height="14" x="2" y="3" rx="2"/>',
    '<path d="M8 21h8M12 17v4"/>',
  ],
  refresh: [
    '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>',
    '<path d="M3 3v5h5"/>',
    '<path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/>',
    '<path d="M16 16h5v5"/>',
  ],
  plus: ['<path d="M5 12h14M12 5v14"/>'],
  trash: [
    '<path d="M3 6h18"/>',
    '<path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>',
    '<path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>',
  ],
  check: ['<path d="M20 6 9 17l-5-5"/>'],
  alert: [
    '<circle cx="12" cy="12" r="10"/>',
    '<path d="M12 8v4M12 16h.01"/>',
  ],
  copy: [
    '<rect width="14" height="14" x="8" y="8" rx="2"/>',
    '<path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  ],
  undo: [
    '<path d="M3 7v6h6"/>',
    '<path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/>',
  ],
  edit: ['<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>'],
  shield: ['<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/>'],
  play: ['<polygon points="6 3 20 12 6 21 6 3"/>'],
  stop: ['<rect width="14" height="14" x="5" y="5" rx="2"/>'],
  sidebar: [
    '<rect width="18" height="18" x="3" y="3" rx="2"/>',
    '<path d="M9 3v18"/>',
  ],
  close: ['<path d="M18 6 6 18M6 6l12 12"/>'],
  layers: [
    '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/>',
    '<path d="m22 12-8.6 3.9a2 2 0 0 1-1.66 0L2 12"/>',
    '<path d="m22 17-8.6 3.9a2 2 0 0 1-1.66 0L2 17"/>',
  ],
};

export function icon(name, { size = 16, strokeWidth = null } = {}) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('width', String(size));
  svg.setAttribute('height', String(size));
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', String(strokeWidth === null ? defaultStrokeWidth : strokeWidth));
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  const raw = PATHS[name] || PATHS.overview;
  // Safe static internal SVG path literals defined solely in PATHS above.
  svg.innerHTML = raw.join('');
  return svg;
}
