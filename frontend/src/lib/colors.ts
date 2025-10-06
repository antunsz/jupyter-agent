const PRESET_COLOR_MAP: Record<string, string> = {
  default: '#2563eb',
  blue: '#3b82f6',
  green: '#22c55e',
  purple: '#a855f7',
  orange: '#f97316',
  teal: '#14b8a6',
  pink: '#ec4899',
  indigo: '#6366f1',
  red: '#ef4444',
  yellow: '#facc15',
};

const HEX_SHORTHAND_REGEX = /^#([0-9a-fA-F]{3})$/;
const HEX_FULL_REGEX = /^#([0-9a-fA-F]{6})$/;

function expandShorthandHex(hex: string): string {
  const match = HEX_SHORTHAND_REGEX.exec(hex);
  if (!match) {
    return hex;
  }

  const [r, g, b] = match[1].split('');
  return `#${r}${r}${g}${g}${b}${b}`.toLowerCase();
}

function normalizeHex(hex: string): string {
  if (HEX_SHORTHAND_REGEX.test(hex)) {
    return expandShorthandHex(hex);
  }
  if (HEX_FULL_REGEX.test(hex)) {
    return hex.toLowerCase();
  }
  return hex;
}

export function resolveAccentColor(color?: string | null): string {
  if (!color) {
    return PRESET_COLOR_MAP.default;
  }

  const trimmed = color.trim();
  if (!trimmed) {
    return PRESET_COLOR_MAP.default;
  }

  const lower = trimmed.toLowerCase();
  if (PRESET_COLOR_MAP[lower]) {
    return PRESET_COLOR_MAP[lower];
  }

  const normalizedHex = normalizeHex(trimmed);
  if (HEX_FULL_REGEX.test(normalizedHex)) {
    return normalizedHex;
  }

  return PRESET_COLOR_MAP.default;
}

export function getReadableTextColor(hexColor: string): string {
  const color = resolveAccentColor(hexColor).replace('#', '');
  const r = parseInt(color.slice(0, 2), 16);
  const g = parseInt(color.slice(2, 4), 16);
  const b = parseInt(color.slice(4, 6), 16);

  const luminance = 0.299 * r + 0.587 * g + 0.114 * b;
  return luminance > 186 ? '#111827' : '#ffffff';
}

export function toRgba(hexColor: string, alpha: number): string {
  const color = resolveAccentColor(hexColor).replace('#', '');
  const r = parseInt(color.slice(0, 2), 16);
  const g = parseInt(color.slice(2, 4), 16);
  const b = parseInt(color.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function isDefaultAccent(color?: string | null): boolean {
  if (!color) {
    return true;
  }
  const trimmed = color.trim().toLowerCase();
  if (trimmed === 'default') {
    return true;
  }
  return resolveAccentColor(color) === PRESET_COLOR_MAP.default;
}

export const DEFAULT_ACCENT = PRESET_COLOR_MAP.default;
