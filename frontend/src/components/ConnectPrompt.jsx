import React from 'react';
import { ArrowRight, KeyRound, Lock, ShieldCheck, PlugZap } from 'lucide-react';

export default function ConnectPrompt({ status, onConnect, onOpenWoob, connecting }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
      <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-2xl space-y-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">
            <ShieldCheck className="h-3.5 w-3.5" />
            Lecture seule · Enable Banking (DSP2) ou Woob local · Base SQLite
          </div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">
            Centralisez vos comptes bancaires et votre PEA
          </h2>
          <p className="text-sm leading-relaxed text-slate-600">
            Connectez vos banques via l&apos;API officielle <strong>Enable Banking</strong> (DSP2)
            ou directement en local via <strong>Woob</strong> (comptes courants, livrets, PEA, CTO
            et Assurance-Vie). Aucune initiation de paiement n&apos;est implémentée.
          </p>

          {status && !status.configured && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-900">
              <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <span>
                <strong>Enable Banking non configuré :</strong> vous pouvez utiliser{' '}
                <strong>Woob</strong> directement ci-contre, ou renseigner{' '}
                <code className="font-mono">ENABLE_BANKING_APP_ID</code> dans{' '}
                <code className="font-mono">.env</code> avec votre clé RSA{' '}
                <code className="font-mono">private.pem</code> (voir{' '}
                <code className="font-mono">README.md</code>).
              </span>
            </div>
          )}
        </div>

        <div className="flex shrink-0 flex-col items-stretch gap-2.5 sm:items-end">
          <div className="flex flex-wrap items-center gap-2">
            {onOpenWoob && (
              <button
                id="btn-connect-woob-hero"
                type="button"
                onClick={onOpenWoob}
                className="inline-flex items-center justify-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm font-medium text-indigo-800 shadow-xs transition hover:border-indigo-300 hover:bg-indigo-100"
              >
                <PlugZap className="h-4 w-4" />
                Connecter via Woob
              </button>
            )}
            <button
              id="btn-connect-bank-hero"
              type="button"
              onClick={onConnect}
              disabled={connecting}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-sm font-medium text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Lock className="h-4 w-4" />
              {connecting ? 'Redirection en cours…' : 'Enable Banking (DSP2)'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
          <span className="text-xs text-slate-500">
            100 % auto-hébergé · Données &amp; identifiants chiffrés sur votre machine
          </span>
        </div>
      </div>
    </div>
  );
}
