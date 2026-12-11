import React from 'react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { X } from 'lucide-react';
import { formatCurrency } from '../utils/format';

function CustomTooltip({ active, payload, currency }) {
  if (!active || !payload || !payload.length) return null;
  const item = payload[0].payload;
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs shadow-popover">
      <div className="flex items-center gap-2 font-semibold text-slate-900">
        <span
          className="h-2.5 w-2.5 rounded-full"
          style={{ backgroundColor: item.color }}
        />
        {item.name}
      </div>
      <div className="mt-1 flex items-baseline justify-between gap-4 tabular-nums text-slate-600">
        <span>{formatCurrency(item.amount, currency)}</span>
        <span className="font-medium text-slate-900">{item.percentage.toFixed(1)} %</span>
      </div>
      <p className="mt-0.5 text-[11px] text-slate-400">
        {item.count} opération{item.count > 1 ? 's' : ''} · Cliquer pour filtrer
      </p>
    </div>
  );
}

export default function CategoryDonutChart({
  breakdown = [],
  totalExpenses = 0,
  currency = 'EUR',
  selectedCategoryId,
  onSelectCategory,
}) {
  const handleToggle = (catId) => {
    if (selectedCategoryId === catId) {
      onSelectCategory(null);
    } else {
      onSelectCategory(catId);
    }
  };

  return (
    <div className="flex h-full flex-col rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Dépenses par catégorie</h2>
          <p className="text-xs text-slate-500">
            Cliquez sur une catégorie pour filtrer le journal
          </p>
        </div>
        {selectedCategoryId && (
          <button
            type="button"
            onClick={() => onSelectCategory(null)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
          >
            <X className="h-3 w-3" />
            Réinitialiser
          </button>
        )}
      </div>

      {breakdown.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center py-12 text-center">
          <p className="text-sm font-medium text-slate-500">Aucune dépense sur ce mois</p>
          <p className="mt-1 text-xs text-slate-400">
            Les opérations comptabilisées apparaîtront ici.
          </p>
        </div>
      ) : (
        <div className="mt-4 grid flex-1 grid-cols-1 items-center gap-4 sm:grid-cols-12">
          {/* Donut Chart */}
          <div className="relative h-56 sm:col-span-5">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={breakdown}
                  dataKey="amount"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius="62%"
                  outerRadius="88%"
                  paddingAngle={2}
                  stroke="#ffffff"
                  strokeWidth={2}
                  onClick={(entry) => handleToggle(entry.category_id)}
                  className="cursor-pointer focus:outline-none"
                >
                  {breakdown.map((entry) => {
                    const isActive =
                      !selectedCategoryId || selectedCategoryId === entry.category_id;
                    return (
                      <Cell
                        key={entry.category_id}
                        fill={entry.color}
                        fillOpacity={isActive ? 1 : 0.25}
                      />
                    );
                  })}
                </Pie>
                <Tooltip content={<CustomTooltip currency={currency} />} />
              </PieChart>
            </ResponsiveContainer>

            {/* Centered Total */}
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Total
              </span>
              <span className="tabular-nums text-base font-semibold text-slate-900">
                {formatCurrency(totalExpenses, currency)}
              </span>
            </div>
          </div>

          {/* Interactive Legend */}
          <div className="max-h-60 space-y-1.5 overflow-y-auto pr-1 sm:col-span-7">
            {breakdown.map((item) => {
              const isSelected = selectedCategoryId === item.category_id;
              const isDimmed = selectedCategoryId && !isSelected;
              return (
                <button
                  key={item.category_id}
                  type="button"
                  onClick={() => handleToggle(item.category_id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-xl px-2.5 py-2 text-left transition ${
                    isSelected
                      ? 'bg-slate-100 ring-1 ring-slate-300'
                      : 'hover:bg-slate-50'
                  } ${isDimmed ? 'opacity-50' : ''}`}
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: item.color }}
                    />
                    <span className="truncate text-xs font-medium text-slate-800">
                      {item.name}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-baseline gap-2.5 tabular-nums">
                    <span className="text-xs font-semibold text-slate-900">
                      {formatCurrency(item.amount, currency)}
                    </span>
                    <span className="w-11 text-right text-[11px] font-medium text-slate-500">
                      {item.percentage.toFixed(1)}%
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
