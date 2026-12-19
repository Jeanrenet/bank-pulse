import React, { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Building2, Loader2, Search, ShieldCheck, X } from 'lucide-react';
import { api } from '../api/client';

export default function BankSelectorModal({ open, onClose, onSelectBank, connecting }) {
  const [aspsps, setAspsps] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState("Caisse d'Epargne");

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true);
    setError('');

    api
      .getAspsps({ country: 'FR' })
      .then((list) => {
        if (cancelled) return;
        setAspsps(list || []);
        // If no Caisse d'Epargne in list (e.g. Sandbox Mock ASPSP), clear search so user sees available banks
        const hasCE = (list || []).some((b) =>
          (b.name || '').toLowerCase().replace('é', 'e').includes('epargne')
        );
        setSearch(hasCE ? "Caisse" : '');
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    if (!q) return aspsps.slice(0, 60);
    return aspsps
      .filter((b) => {
        const name = (b.name || '')
          .toLowerCase()
          .normalize('NFD')
          .replace(/[\u0300-\u036f]/g, '');
        return name.includes(q);
      })
      .slice(0, 60);
  }, [aspsps, search]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !connecting) onClose();
      }}
    >
      <div className="flex max-h-[85vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-popover">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-100 p-5">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
              <ShieldCheck className="h-3 w-3" />
              Connexion DSP2 lecture seule
            </div>
            <h2 className="mt-1.5 text-base font-semibold text-slate-900">
              Choisissez votre banque ou caisse régionale
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Sélectionnez votre établissement exact dans la liste Enable Banking.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={connecting}
            aria-label="Fermer"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Search */}
        <div className="border-b border-slate-100 bg-slate-50/70 px-5 py-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              autoFocus
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher (ex: Caisse d'Epargne, BoursoBank, Crédit Agricole…)"
              className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/5"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch('')}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Banks List */}
        <div className="flex-1 overflow-y-auto p-3">
          {loading ? (
            <div className="flex flex-col items-center justify-center gap-2 py-12 text-slate-500">
              <Loader2 className="h-5 w-5 animate-spin" />
              <span className="text-xs">Chargement des banques disponibles…</span>
            </div>
          ) : error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
              {error}
            </div>
          ) : filtered.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-500">
              Aucune banque trouvée pour « {search} ». Effacez la recherche pour voir toutes les
              banques disponibles ({aspsps.length}).
            </div>
          ) : (
            <div className="space-y-1">
              {filtered.map((bank) => (
                <button
                  key={`${bank.country}-${bank.name}`}
                  type="button"
                  disabled={connecting}
                  onClick={() => onSelectBank(bank.name, bank.country)}
                  className="flex w-full items-center justify-between gap-3 rounded-xl border border-transparent px-3 py-2.5 text-left transition hover:border-slate-200 hover:bg-slate-50 disabled:opacity-60"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    {bank.logo ? (
                      <img
                        src={bank.logo}
                        alt=""
                        className="h-8 w-8 shrink-0 rounded-lg border border-slate-100 bg-white object-contain p-1"
                      />
                    ) : (
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                        <Building2 className="h-4 w-4" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900">{bank.name}</p>
                      <p className="text-[11px] text-slate-400">{bank.country}</p>
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" />
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
