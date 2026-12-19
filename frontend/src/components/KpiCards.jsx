import React from 'react';
import { ArrowDownLeft, ArrowUpRight, Landmark, TrendingUp } from 'lucide-react';
import { formatCurrency } from '../utils/format';

export default function KpiCards({ summary, selectedAccountUid, loading }) {
  const currency = summary?.currency || 'EUR';
  const totalWealth = summary?.total_wealth ?? summary?.total_balance ?? 0;
  const liquidBalance = summary?.total_balance ?? 0;
  const investedBalance = summary?.invested_balance ?? 0;
  const enrichment = summary?.monthly_enrichment ?? summary?.monthly_net ?? 0;
  const enrichmentPct = summary?.monthly_enrichment_pct;

  const wealthSublabel = selectedAccountUid
    ? 'Solde du compte sélectionné'
    : investedBalance > 0
    ? `Banques ${formatCurrency(liquidBalance, currency)} · Placements ${formatCurrency(investedBalance, currency)}`
    : `${summary?.accounts?.length || 0} compte${(summary?.accounts?.length || 0) > 1 ? 's' : ''} bancaire${(summary?.accounts?.length || 0) > 1 ? 's' : ''}`;

  const enrichmentSublabel =
    enrichmentPct !== null && enrichmentPct !== undefined
      ? `${enrichmentPct >= 0 ? '+' : ''}${enrichmentPct.toFixed(2)} % sur le mois`
      : summary?.savings_rate !== null && summary?.savings_rate !== undefined
      ? `Taux d'épargne : ${summary.savings_rate > 0 ? '+' : ''}${summary.savings_rate.toFixed(1)} %`
      : 'Variation nette du patrimoine';

  const cards = [
    {
      id: 'kpi-total-wealth',
      label: selectedAccountUid ? 'Solde du compte' : 'Patrimoine total',
      value: formatCurrency(totalWealth, currency),
      sublabel: wealthSublabel,
      icon: Landmark,
      iconBg: 'bg-slate-100 text-slate-700',
      valueClass: 'text-slate-900',
    },
    {
      id: 'kpi-monthly-enrichment',
      label: 'Enrichissement du mois',
      value: formatCurrency(enrichment, currency, { signed: true }),
      sublabel: enrichmentSublabel,
      icon: TrendingUp,
      iconBg: enrichment >= 0 ? 'bg-emerald-50 text-emerald-600' : 'bg-rose-50 text-rose-600',
      valueClass: enrichment >= 0 ? 'text-emerald-700' : 'text-rose-600',
    },
    {
      id: 'kpi-monthly-income',
      label: 'Revenus du mois',
      value: formatCurrency(summary?.monthly_income ?? 0, currency, { signed: true }),
      sublabel: 'Crédits comptabilisés',
      icon: ArrowDownLeft,
      iconBg: 'bg-emerald-50 text-emerald-600',
      valueClass: 'text-emerald-600',
    },
    {
      id: 'kpi-monthly-expenses',
      label: 'Dépenses du mois',
      value:
        (summary?.monthly_expenses ?? 0) > 0
          ? `-${formatCurrency(summary.monthly_expenses, currency)}`
          : formatCurrency(0, currency),
      sublabel: 'Débits comptabilisés',
      icon: ArrowUpRight,
      iconBg: 'bg-rose-50 text-rose-600',
      valueClass: 'text-rose-600',
    },
  ];

  return (
    <section
      aria-label="Indicateurs financiers clés"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
    >
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.id}
            id={card.id}
            className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card transition hover:border-slate-300/90"
          >
            <div className="flex items-start justify-between gap-3">
              <span className="text-xs font-medium text-slate-500">{card.label}</span>
              <div className={`flex h-8 w-8 items-center justify-center rounded-xl ${card.iconBg}`}>
                <Icon className="h-4 w-4" />
              </div>
            </div>

            <div className="mt-3">
              {loading ? (
                <div className="h-8 w-32 animate-pulse rounded-lg bg-slate-100" />
              ) : (
                <p className={`tabular-nums text-2xl font-semibold tracking-tight ${card.valueClass}`}>
                  {card.value}
                </p>
              )}
              <p className="mt-1 truncate text-xs text-slate-500" title={card.sublabel}>
                {card.sublabel}
              </p>
            </div>
          </div>
        );
      })}
    </section>
  );
}
