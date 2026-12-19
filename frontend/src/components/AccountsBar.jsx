import React from 'react';
import { Building2, Layers, Plus } from 'lucide-react';
import { formatCurrency } from '../utils/format';

export default function AccountsBar({
  accounts = [],
  selectedAccountUid,
  onSelectAccount,
  onAddAccount,
  connecting,
}) {
  if (!accounts.length) return null;

  const totalBalance = accounts.reduce((sum, a) => sum + Number(a.balance || 0), 0);
  const currency = accounts[0]?.currency || 'EUR';

  return (
    <section aria-label="Comptes bancaires synchronisés" className="space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Mes comptes synchronisés
          </h2>
          <span className="tabular-nums rounded-full bg-slate-200/70 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
            {accounts.length}
          </span>
        </div>

        <button
          id="btn-add-account"
          type="button"
          onClick={onAddAccount}
          disabled={connecting}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-xs transition hover:border-slate-300 hover:bg-slate-50 disabled:opacity-60"
        >
          <Plus className="h-3.5 w-3.5" />
          {connecting ? 'Redirection…' : 'Ajouter un compte'}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {/* All accounts summary card */}
        <button
          type="button"
          onClick={() => onSelectAccount('')}
          className={`flex flex-col justify-between rounded-2xl border p-4 text-left transition ${
            !selectedAccountUid
              ? 'border-slate-900 bg-slate-900 text-white shadow-sm'
              : 'border-slate-200/90 bg-white text-slate-900 shadow-card hover:border-slate-300'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span
              className={`text-xs font-medium ${
                !selectedAccountUid ? 'text-slate-300' : 'text-slate-500'
              }`}
            >
              Tous les comptes
            </span>
            <Layers
              className={`h-4 w-4 ${!selectedAccountUid ? 'text-slate-300' : 'text-slate-400'}`}
            />
          </div>
          <div className="mt-2.5">
            <p className="tabular-nums text-lg font-semibold tracking-tight">
              {formatCurrency(totalBalance, currency)}
            </p>
            <p
              className={`mt-0.5 text-[11px] ${
                !selectedAccountUid ? 'text-slate-300' : 'text-slate-400'
              }`}
            >
              {accounts.length} compte{accounts.length > 1 ? 's' : ''} cumulé
              {accounts.length > 1 ? 's' : ''}
            </p>
          </div>
        </button>

        {/* Individual account cards */}
        {accounts.map((acc) => {
          const isSelected = selectedAccountUid === acc.uid;
          return (
            <button
              key={acc.uid}
              type="button"
              onClick={() => onSelectAccount(isSelected ? '' : acc.uid)}
              className={`flex flex-col justify-between rounded-2xl border p-4 text-left transition ${
                isSelected
                  ? 'border-slate-900 bg-slate-900 text-white shadow-sm'
                  : 'border-slate-200/90 bg-white text-slate-900 shadow-card hover:border-slate-300'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span className="truncate text-xs font-semibold">{acc.name}</span>
                <Building2
                  className={`h-4 w-4 shrink-0 ${isSelected ? 'text-slate-300' : 'text-slate-400'}`}
                />
              </div>
              <div className="mt-2.5">
                <p
                  className={`tabular-nums text-lg font-semibold tracking-tight ${
                    !isSelected && acc.balance < 0 ? 'text-rose-600' : ''
                  }`}
                >
                  {formatCurrency(acc.balance, acc.currency)}
                </p>
                <p
                  className={`mt-0.5 truncate font-mono text-[11px] ${
                    isSelected ? 'text-slate-300' : 'text-slate-400'
                  }`}
                >
                  {acc.iban_masked || 'Compte épargne / livret'}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
