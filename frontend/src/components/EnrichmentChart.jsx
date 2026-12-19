import React from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TrendingDown, TrendingUp } from 'lucide-react';
import { formatCurrency } from '../utils/format';

function CustomTooltip({ active, payload, label, currency }) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0].payload;
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs shadow-popover">
      <p className="font-semibold text-slate-900">{label}</p>
      <div className="mt-1.5 space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-6">
          <span className="text-slate-600">Patrimoine total</span>
          <span className="font-semibold text-slate-900">{formatCurrency(pt.total, currency)}</span>
        </div>
        <div className="flex items-center justify-between gap-6">
          <span className="text-slate-500">Banques (liquidités)</span>
          <span className="font-medium text-slate-700">{formatCurrency(pt.liquid, currency)}</span>
        </div>
        {pt.invested > 0 && (
          <div className="flex items-center justify-between gap-6">
            <span className="text-slate-500">PEA & Placements</span>
            <span className="font-medium text-indigo-600">
              {formatCurrency(pt.invested, currency)}
            </span>
          </div>
        )}
        <div className="mt-1 flex items-center justify-between gap-6 border-t border-slate-100 pt-1">
          <span className="text-slate-500">Variation mensuelle</span>
          <span
            className={`font-semibold ${
              pt.change >= 0 ? 'text-emerald-700' : 'text-rose-600'
            }`}
          >
            {formatCurrency(pt.change, currency, { signed: true })}
          </span>
        </div>
      </div>
    </div>
  );
}

export default function EnrichmentChart({ data = [], currency = 'EUR' }) {
  const hasData = data.some((d) => d.total !== 0);
  const first = data[0]?.total ?? 0;
  const last = data[data.length - 1]?.total ?? 0;
  const delta6m = last - first;
  const delta6mPct = first > 0 ? (delta6m / first) * 100 : null;
  const isPositive = delta6m >= 0;

  return (
    <section
      aria-label="Courbe d'enrichissement"
      className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Évolution du patrimoine & Enrichissement (6 mois)
          </h2>
          <p className="text-xs text-slate-500">
            Cumul des liquidités bancaires et de vos placements (PEA, épargne, investissements)
          </p>
        </div>

        {hasData && (
          <div
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold tabular-nums ${
              isPositive
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : 'border-rose-200 bg-rose-50 text-rose-800'
            }`}
          >
            {isPositive ? (
              <TrendingUp className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <TrendingDown className="h-3.5 w-3.5 text-rose-600" />
            )}
            <span>{formatCurrency(delta6m, currency, { signed: true })}</span>
            {delta6mPct !== null && (
              <span className="opacity-80">
                ({delta6mPct >= 0 ? '+' : ''}
                {delta6mPct.toFixed(1)} %)
              </span>
            )}
          </div>
        )}
      </div>

      {!hasData ? (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <p className="text-sm font-medium text-slate-500">
            Connectez une banque ou ajoutez votre PEA pour suivre votre enrichissement
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Votre courbe patrimoniale se mettra à jour automatiquement à chaque synchronisation.
          </p>
        </div>
      ) : (
        <div className="mt-4 h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 10, right: 12, left: -4, bottom: 0 }}>
              <defs>
                <linearGradient id="wealthGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#0f172a" stopOpacity={0.18} />
                  <stop offset="95%" stopColor="#0f172a" stopOpacity={0.01} />
                </linearGradient>
              </defs>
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
                domain={['auto', 'auto']}
                tick={{ fill: '#64748b', fontSize: 11 }}
                tickFormatter={(v) =>
                  Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1)}k` : `${v}`
                }
              />
              <Tooltip content={<CustomTooltip currency={currency} />} />
              <Area
                type="monotone"
                dataKey="total"
                name="Patrimoine total"
                stroke="#0f172a"
                strokeWidth={2.5}
                fill="url(#wealthGradient)"
                activeDot={{ r: 5, fill: '#0f172a', stroke: '#ffffff', strokeWidth: 2 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
