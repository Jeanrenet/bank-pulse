import React from 'react';
import {
  AlertTriangle,
  Building2,
  ChevronLeft,
  ChevronRight,
  Lock,
  RefreshCw,
  ShieldCheck,
  Wallet,
} from 'lucide-react';
import { formatLastSync, formatMonthLabel } from '../utils/format';

export default function Header({
  month,
  onPrevMonth,
  onNextMonth,
  accounts,
  selectedAccountUid,
  onSelectAccount,
  bankStatus,
  syncing,
  connecting,
  onSync,
  onConnect,
}) {
  const isConnected = bankStatus?.connected;
  const isExpiringSoon = bankStatus?.consent_expiring_soon;
  const isExpired = bankStatus?.consent_expired;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto max-w-7xl px-4 py-3.5 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-3.5 lg:flex-row lg:items-center lg:justify-between">
          {/* Brand + Read-only badge */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-white shadow-sm">
                <Wallet className="h-4.5 w-4.5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-base font-semibold tracking-tight text-slate-900 sm:text-lg">
                    BankPulse
                  </h1>
                  <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                    <Lock className="h-2.5 w-2.5" />
                    Lecture seule
                  </span>
                </div>
                <p className="text-xs text-slate-500">Finances personnelles · Multi-banques</p>
              </div>
            </div>
          </div>

          {/* Center Controls: Month Selector + Account Filter */}
          <div className="flex flex-wrap items-center gap-2.5">
            {/* Month selector (< Mois Année >) */}
            <div className="inline-flex items-center rounded-xl border border-slate-200 bg-slate-50/70 p-0.5">
              <button
                id="btn-prev-month"
                type="button"
                onClick={onPrevMonth}
                aria-label="Mois précédent"
                className="rounded-lg p-1.5 text-slate-600 transition hover:bg-white hover:text-slate-900 hover:shadow-xs"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span
                id="label-selected-month"
                className="min-w-[136px] px-2.5 text-center text-sm font-medium text-slate-900"
              >
                {formatMonthLabel(month)}
              </span>
              <button
                id="btn-next-month"
                type="button"
                onClick={onNextMonth}
                aria-label="Mois suivant"
                className="rounded-lg p-1.5 text-slate-600 transition hover:bg-white hover:text-slate-900 hover:shadow-xs"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>

            {/* Account filter */}
            <div className="relative">
              <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <select
                id="select-account-filter"
                value={selectedAccountUid}
                onChange={(e) => onSelectAccount(e.target.value)}
                aria-label="Filtrer par compte"
                className="h-[38px] appearance-none rounded-xl border border-slate-200 bg-white pl-9 pr-8 text-sm font-medium text-slate-800 transition hover:border-slate-300 focus:border-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/5"
              >
                <option value="">Tous les comptes</option>
                {accounts.map((acc) => (
                  <option key={acc.uid} value={acc.uid}>
                    {acc.name}
                    {acc.iban_masked ? ` (${acc.iban_masked.slice(-4)})` : ''}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Right Controls: Bank Connection Status Badge + Sync Button */}
          <div className="flex flex-wrap items-center gap-2.5">
            {isConnected ? (
              isExpired || isExpiringSoon ? (
                <div
                  className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-medium ${
                    isExpired
                      ? 'border-rose-200 bg-rose-50 text-rose-800'
                      : 'border-amber-200 bg-amber-50 text-amber-900'
                  }`}
                >
                  <AlertTriangle
                    className={`h-3.5 w-3.5 shrink-0 ${
                      isExpired ? 'text-rose-600' : 'text-amber-600'
                    }`}
                  />
                  <span>
                    {isExpired
                      ? 'Consentement DSP2 expiré'
                      : `Consentement expire dans ${bankStatus.days_remaining} j`}
                  </span>
                  <button
                    id="btn-renew-consent"
                    type="button"
                    onClick={onConnect}
                    disabled={connecting}
                    className={`ml-1 rounded-lg px-2 py-0.5 text-xs font-semibold transition ${
                      isExpired
                        ? 'bg-rose-600 text-white hover:bg-rose-700'
                        : 'bg-amber-600 text-white hover:bg-amber-700'
                    }`}
                  >
                    Renouveler
                  </button>
                </div>
              ) : (
                <div
                  title={`Consentement bancaire valide encore ${bankStatus.days_remaining} jours`}
                  className="inline-flex items-center gap-2 rounded-xl border border-emerald-200/80 bg-emerald-50/70 px-3 py-1.5 text-xs text-emerald-900"
                >
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                  <div className="flex flex-col leading-tight">
                    <span className="font-medium">
                      {bankStatus.accounts_count} compte{bankStatus.accounts_count > 1 ? 's' : ''} connecté{bankStatus.accounts_count > 1 ? 's' : ''}
                    </span>
                    <span className="text-[11px] text-emerald-700/90">
                      Synchro : {formatLastSync(bankStatus.last_sync_at)}
                    </span>
                  </div>
                </div>
              )
            ) : (
              <button
                id="btn-connect-bank-header"
                type="button"
                onClick={onConnect}
                disabled={connecting}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 transition hover:bg-slate-50 disabled:opacity-60"
              >
                <Lock className="h-3.5 w-3.5 text-slate-600" />
                {connecting ? 'Connexion…' : 'Connecter une banque'}
              </button>
            )}

            <button
              id="btn-sync-bank"
              type="button"
              onClick={onSync}
              disabled={syncing || !isConnected || isExpired}
              title={
                !isConnected
                  ? "Connectez d'abord votre banque"
                  : isExpired
                  ? 'Renouvelez votre consentement DSP2 pour synchroniser'
                  : 'Synchroniser les soldes et opérations (DSP2)'
              }
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
              <span>{syncing ? 'Synchro…' : 'Synchroniser'}</span>
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
