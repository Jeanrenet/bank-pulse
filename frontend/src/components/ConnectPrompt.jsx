import React from 'react';
import { ArrowRight, KeyRound, Lock, ShieldCheck } from 'lucide-react';

export default function ConnectPrompt({ status, onConnect, connecting }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
      <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-2xl space-y-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">
            <ShieldCheck className="h-3.5 w-3.5" />
            Accès DSP2 strictement en lecture seule · Base locale SQLite
          </div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Connectez vos comptes Caisse d&apos;Épargne via Enable Banking
          </h2>
          <p className="text-sm leading-relaxed text-slate-600">
            Synchronisez automatiquement vos soldes et opérations comptabilisées (statut{' '}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700">
              BOOK
            </code>
            ) sans jamais partager vos identifiants bancaires. Aucune initiation de paiement
            n&apos;est implémentée.
          </p>

          {status && !status.configured && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-900">
              <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <span>
                <strong>Configuration requise :</strong> renseignez{' '}
                <code className="font-mono">ENABLE_BANKING_APP_ID</code> dans{' '}
                <code className="font-mono">.env</code> et placez votre clé RSA{' '}
                <code className="font-mono">private.pem</code> à la racine du projet (voir{' '}
                <code className="font-mono">README.md</code>).
              </span>
            </div>
          )}
        </div>

        <div className="flex shrink-0 flex-col items-stretch gap-2 sm:items-end">
          <button
            id="btn-connect-bank-hero"
            type="button"
            onClick={onConnect}
            disabled={connecting}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-sm font-medium text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Lock className="h-4 w-4" />
            {connecting ? 'Redirection en cours…' : "Connecter Caisse d'Épargne"}
            <ArrowRight className="h-4 w-4" />
          </button>
          <span className="text-xs text-slate-500">
            Consentement valable 89 jours · Révocable à tout moment
          </span>
        </div>
      </div>
    </div>
  );
}
