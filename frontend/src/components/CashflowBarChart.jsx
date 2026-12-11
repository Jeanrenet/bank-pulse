import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatCurrency } from '../utils/format';

function CustomTooltip({ active, payload, label, currency }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs shadow-popover">
      <p className="font-semibold text-slate-900">{label}</p>
      <div className="mt-1.5 space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-5">
          <span className="flex items-center gap-1.5 text-slate-600">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Revenus
          </span>
          <span className="font-medium text-emerald-700">
            {formatCurrency(row.income, currency)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-5">
          <span className="flex items-center gap-1.5 text-slate-600">
            <span className="h-2 w-2 rounded-full bg-rose-500" />
            Dépenses
          </span>
          <span className="font-medium text-rose-600">
            {formatCurrency(row.expenses, currency)}
          </span>
        </div>
        <div className="mt-1 flex items-center justify-between gap-5 border-t border-slate-100 pt-1">
          <span className="text-slate-500">Solde net</span>
          <span
            className={`font-semibold ${
              row.net >= 0 ? 'text-emerald-700' : 'text-rose-600'
            }`}
          >
            {formatCurrency(row.net, currency, { signed: true })}
          </span>
        </div>
      </div>
    </div>
  );
}

export default function CashflowBarChart({ data = [], currency = 'EUR' }) {
  const hasValues = data.some((d) => d.income > 0 || d.expenses > 0);

  return (
    <div className="flex h-full flex-col rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Revenus vs Dépenses (6 derniers mois)
          </h2>
          <p className="text-xs text-slate-500">Évolution mensuelle des flux comptabilisés</p>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
            Revenus
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
            Dépenses
          </span>
        </div>
      </div>

      {!hasValues ? (
        <div className="flex flex-1 flex-col items-center justify-center py-12 text-center">
          <p className="text-sm font-medium text-slate-500">Aucune donnée sur les 6 derniers mois</p>
          <p className="mt-1 text-xs text-slate-400">
            Lancez une synchronisation pour visualiser votre historique.
          </p>
        </div>
      ) : (
        <div className="mt-4 h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} barGap={6} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
              <XAxis
                dataKey="label"
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748b', fontSize: 11 }}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748b', fontSize: 11 }}
                tickFormatter={(v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : `${v}`)}
              />
              <Tooltip
                cursor={{ fill: '#f8fafc' }}
                content={<CustomTooltip currency={currency} />}
              />
              <Bar
                dataKey="income"
                name="Revenus"
                fill="#10b981"
                radius={[6, 6, 0, 0]}
                maxBarSize={26}
              />
              <Bar
                dataKey="expenses"
                name="Dépenses"
                fill="#f43f5e"
                radius={[6, 6, 0, 0]}
                maxBarSize={26}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
