import {
  ArrowDownLeft,
  Car,
  HeartPulse,
  Home,
  Landmark,
  ShoppingBag,
  ShoppingCart,
  Tag,
  Utensils,
  Wifi,
} from 'lucide-react';

export const CATEGORY_ICONS = {
  ShoppingCart,
  Home,
  Car,
  Utensils,
  HeartPulse,
  ShoppingBag,
  Wifi,
  Landmark,
  ArrowDownLeft,
  Tag,
};

export function getCategoryIcon(iconName) {
  return CATEGORY_ICONS[iconName] || Tag;
}

export function formatCurrency(amount, currency = 'EUR', { signed = false } = {}) {
  const num = Number(amount || 0);
  const formatted = new Intl.NumberFormat('fr-FR', {
    style: 'currency',
    currency: currency || 'EUR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(num));

  if (signed) {
    if (num > 0) return `+${formatted}`;
    if (num < 0) return `-${formatted}`;
    return formatted;
  }
  return num < 0 ? `-${formatted}` : formatted;
}

export function formatShortDate(isoDate) {
  if (!isoDate) return '—';
  const [y, m, d] = isoDate.split('-').map(Number);
  if (!y || !m || !d) return isoDate;
  const dt = new Date(y, m - 1, d);
  return new Intl.DateTimeFormat('fr-FR', {
    day: '2-digit',
    month: 'short',
  }).format(dt);
}

export function formatMonthLabel(monthKey) {
  if (!monthKey) return '';
  const [y, m] = monthKey.split('-').map(Number);
  const dt = new Date(y, m - 1, 1);
  const str = new Intl.DateTimeFormat('fr-FR', {
    month: 'long',
    year: 'numeric',
  }).format(dt);
  return str.charAt(0).toUpperCase() + str.slice(1);
}

export function shiftMonth(monthKey, delta) {
  const [y, m] = monthKey.split('-').map(Number);
  const dt = new Date(y, m - 1 + delta, 1);
  const ny = dt.getFullYear();
  const nm = String(dt.getMonth() + 1).padStart(2, '0');
  return `${ny}-${nm}`;
}

export function getCurrentMonthKey() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
}

export function formatLastSync(isoTimestamp) {
  if (!isoTimestamp) return 'Jamais synchronisé';
  const dt = new Date(isoTimestamp);
  if (Number.isNaN(dt.getTime())) return 'Date inconnue';

  const diffMs = Date.now() - dt.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return "À l'instant";
  if (diffMin < 60) return `Il y a ${diffMin} min`;

  return new Intl.DateTimeFormat('fr-FR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  }).format(dt);
}

/** Convert a hex color (#RRGGBB) to an rgba string for subtle category badge tints. */
export function hexToRgba(hex, alpha = 0.12) {
  if (!hex || !hex.startsWith('#') || hex.length !== 7) {
    return `rgba(148, 163, 184, ${alpha})`;
  }
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
