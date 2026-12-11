import React from 'react';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

const STYLES = {
  success: {
    container: 'bg-emerald-50 border-emerald-200 text-emerald-900',
    icon: CheckCircle2,
    iconColor: 'text-emerald-600',
  },
  error: {
    container: 'bg-rose-50 border-rose-200 text-rose-900',
    icon: AlertTriangle,
    iconColor: 'text-rose-600',
  },
  warning: {
    container: 'bg-amber-50 border-amber-200 text-amber-900',
    icon: AlertTriangle,
    iconColor: 'text-amber-600',
  },
  info: {
    container: 'bg-slate-900 border-slate-800 text-white',
    icon: Info,
    iconColor: 'text-slate-300',
  },
};

export default function Toast({ toast, onClose }) {
  if (!toast) return null;
  const cfg = STYLES[toast.type] || STYLES.info;
  const Icon = cfg.icon;

  return (
    <div className="fixed bottom-5 right-5 z-50 max-w-md animate-in fade-in slide-in-from-bottom-2">
      <div
        role="status"
        className={`flex items-start gap-3 rounded-xl border px-4 py-3 shadow-popover ${cfg.container}`}
      >
        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${cfg.iconColor}`} />
        <p className="text-sm font-medium leading-snug">{toast.message}</p>
        <button
          type="button"
          onClick={onClose}
          aria-label="Fermer la notification"
          className="ml-2 rounded-md p-0.5 opacity-70 transition hover:opacity-100"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
