import React from 'react';
import { ArrowDownLeft, ArrowUpRight, Landmark, PiggyBank } from 'lucide-react';
import { formatCurrency } from '../utils/format';

export default function KpiCards({ summary, selectedAccountUid, loading }) {
  const currency = summary?.currency || 'EUR';
  const accountsCount = selectedAccountUid ? 1 : summary?.accounts?.length || 0;
  const net = summary?.monthly_net ?? 0;
  const savingsRate = summary?.savings_rate;

  const cards = [
    {
      id: 'kpi-total-balance',
      label: 'Patrimoine liquide total',
      value: formatCurrency(summary?.total_balance ?? 0, currency),
      sublabel:
        accountsCount > 0
          ? `${accountsCount} compte${accountsCount > 1 ? 's' : ''} sélectionné${accountsCount > 1 ? 's' : ''}`
          : 'Aucun compte connecté',
      icon: Landmark,
      iconBg: 'bg-slate-100 text-slate-700',
      valueClass: 'text-slate-900',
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
    {
      id: 'kpi-monthly-net',
      label: 'Balance mensuelle / Épargne',
      value: formatCurrency(net, currency, { signed: true }),
      sublabel:
        savingsRate !== null && savingsRate !== undefined
          ? `Taux d'épargne : ${savingsRate > 0 ? '+' : ''}${savingsRate.toFixed(1)} %`
          : 'Revenus − Dépenses',
      icon: PiggyBank,
      iconBg: net >= 0 ? 'bg-emerald-50 text-emerald-600' : 'bg-rose-50 text-rose-600',
      valueClass: net >= 0 ? 'text-emerald-700' : 'text-rose-600',
    },
  ];

  return (
    <section aria-label="Indicateurs financiers clés" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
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
              <p className="mt-1 text-xs text-slate-500">{card.sublabel}</p>
            </div>
          </div>
        );
      })}
    </section>
  );
}
