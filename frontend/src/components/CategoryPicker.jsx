import React, { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, Lock, Sparkles } from 'lucide-react';
import { getCategoryIcon, hexToRgba } from '../utils/format';

export default function CategoryPicker({ transaction, categories, onSelect, disabled }) {
  const [open, setOpen] = useState(false);
  const [applyToSimilar, setApplyToSimilar] = useState(false);
  const [pattern, setPattern] = useState(transaction.suggested_pattern || '');
  const containerRef = useRef(null);

  useEffect(() => {
    setPattern(transaction.suggested_pattern || '');
  }, [transaction.suggested_pattern]);

  useEffect(() => {
    if (!open) return undefined;
    const handleOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleEscape = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [open]);

  const currentCat = transaction.category || {
    id: null,
    name: 'Non catégorisé',
    color: '#94A3B8',
    icon: 'Tag',
  };
  const CurrentIcon = getCategoryIcon(currentCat.icon);

  const handleChoose = async (categoryId) => {
    setOpen(false);
    await onSelect(transaction.id, {
      categoryId,
      applyToSimilar,
      pattern: applyToSimilar ? pattern : null,
    });
    setApplyToSimilar(false);
  };

  return (
    <div ref={containerRef} className="relative inline-block">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((v) => !v)}
        style={{
          backgroundColor: hexToRgba(currentCat.color, 0.12),
          color: currentCat.color,
          borderColor: hexToRgba(currentCat.color, 0.25),
        }}
        title={
          transaction.is_manual_category
            ? 'Catégorie verrouillée manuellement (cliquer pour modifier)'
            : 'Cliquer pour changer la catégorie'
        }
        className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition hover:brightness-95 disabled:opacity-60"
      >
        <CurrentIcon className="h-3.5 w-3.5 shrink-0" />
        <span className="max-w-[155px] truncate">{currentCat.name}</span>
        {transaction.is_manual_category && (
          <Lock className="h-2.5 w-2.5 shrink-0 opacity-75" />
        )}
        <ChevronDown className="h-3 w-3 shrink-0 opacity-65" />
      </button>

      {open && (
        <div className="absolute right-0 z-40 mt-1.5 w-72 rounded-2xl border border-slate-200 bg-white p-2 shadow-popover">
          {/* Option: Apply to similar operations */}
          <div className="mb-1.5 rounded-xl border border-slate-100 bg-slate-50/90 p-2.5">
            <label className="flex cursor-pointer items-start gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={applyToSimilar}
                onChange={(e) => setApplyToSimilar(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-slate-900 focus:ring-slate-900"
              />
              <span className="leading-snug">
                <span className="inline-flex items-center gap-1 font-medium text-slate-900">
                  <Sparkles className="h-3 w-3 text-amber-500" />
                  Appliquer à toutes les opérations similaires
                </span>
                <span className="mt-0.5 block text-[11px] text-slate-500">
                  Crée une règle automatique en base
                </span>
              </span>
            </label>

            {applyToSimilar && (
              <div className="mt-2">
                <input
                  type="text"
                  value={pattern}
                  onChange={(e) => setPattern(e.target.value)}
                  placeholder="Mot-clé ou regex..."
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-400 focus:outline-none"
                />
              </div>
            )}
          </div>

          {/* Categories List */}
          <div className="max-h-64 space-y-0.5 overflow-y-auto">
            {categories.map((cat) => {
              const Icon = getCategoryIcon(cat.icon);
              const isSelected = cat.id === currentCat.id;
              return (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => handleChoose(cat.id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-xl px-2.5 py-2 text-left text-xs font-medium transition ${
                    isSelected
                      ? 'bg-slate-100 text-slate-900'
                      : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span
                      className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg"
                      style={{
                        backgroundColor: hexToRgba(cat.color, 0.14),
                        color: cat.color,
                      }}
                    >
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    <span className="truncate">{cat.name}</span>
                  </span>
                  {isSelected && <Check className="h-3.5 w-3.5 shrink-0 text-slate-900" />}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
