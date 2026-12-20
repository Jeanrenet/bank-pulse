import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { formatCurrency } from '../utils/format';

export default function PeaPortfolioModal({
  asset,
  open,
  onClose,
  onAddPosition,
  onUpdatePosition,
  onDeletePosition,
  onUpdateAsset,
  onImportCsv,
  onRefreshQuotes,
  refreshing,
}) {
  const [query, setQuery] = useState('');
  const [suggestions, setSuggestions] = useState([]);
  const [searching, setSearching] = useState(false);
  const [selectedSec, setSelectedSec] = useState(null);
  const [quantity, setQuantity] = useState('');
  const [pru, setPru] = useState('');
  const [adding, setAdding] = useState(false);

  const [cashInput, setCashInput] = useState('0');
  const [savingCash, setSavingCash] = useState(false);
  const [importing, setImporting] = useState(false);

  const [editingPosId, setEditingPosId] = useState(null);
  const [editQty, setEditQty] = useState('');
  const [editPru, setEditPru] = useState('');

  const fileInputRef = useRef(null);

  useEffect(() => {
    if (open && asset) {
      setCashInput(String(asset.cash_balance ?? 0));
    }
  }, [open, asset]);

  useEffect(() => {
    if (!open) return undefined;
    let cancelled = false;
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await api.searchSecurities(query);
        if (!cancelled) setSuggestions(res || []);
      } catch {
        if (!cancelled) setSuggestions([]);
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, query ? 220 : 0);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [open, query]);

  if (!open || !asset) return null;

  const positions = asset.positions || [];

  const handleSelectSuggestion = (sec) => {
    setSelectedSec(sec);
    setQuery(`${sec.symbol} — ${sec.name}`);
  };

  const handleAdd = async (e) => {
    e.preventDefault();
    const qty = parseFloat(String(quantity).replace(',', '.'));
    if (Number.isNaN(qty) || qty <= 0) return;

    const avgPrice =
      pru.trim() !== '' ? parseFloat(String(pru).replace(',', '.')) : null;

    const rawQ = query.trim();
    const payload = selectedSec
      ? {
          isin: selectedSec.isin || '',
          symbol: selectedSec.symbol || '',
          name: selectedSec.name || '',
          quantity: qty,
          avg_buy_price: avgPrice !== null && !Number.isNaN(avgPrice) ? avgPrice : null,
        }
      : {
          isin: /^[A-Z]{2}[A-Z0-9]{9}[0-9]$/i.test(rawQ) ? rawQ.toUpperCase() : '',
          symbol: /^[A-Z]{2}[A-Z0-9]{9}[0-9]$/i.test(rawQ) ? '' : rawQ.toUpperCase(),
          name: '',
          quantity: qty,
          avg_buy_price: avgPrice !== null && !Number.isNaN(avgPrice) ? avgPrice : null,
        };

    setAdding(true);
    try {
      await onAddPosition(asset.id, payload);
      setQuery('');
      setSelectedSec(null);
      setQuantity('');
      setPru('');
    } finally {
      setAdding(false);
    }
  };

  const handleSaveCash = async () => {
    const val = parseFloat(String(cashInput).replace(',', '.'));
    if (Number.isNaN(val) || val < 0) return;
    setSavingCash(true);
    try {
      await onUpdateAsset(asset.id, { cash_balance: val });
    } finally {
      setSavingCash(false);
    }
  };

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImporting(true);
    try {
      const base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          const res = String(reader.result || '');
          const commaIdx = res.indexOf(',');
          resolve(commaIdx >= 0 ? res.slice(commaIdx + 1) : res);
        };
        reader.onerror = () => reject(new Error('Impossible de lire le fichier CSV.'));
        reader.readAsDataURL(file);
      });
      await onImportCsv(asset.id, { csvBase64: base64, replaceExisting: true });
    } finally {
      setImporting(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const startEditPos = (pos) => {
    setEditingPosId(pos.id);
    setEditQty(String(pos.quantity));
    setEditPru(pos.avg_buy_price !== null && pos.avg_buy_price !== undefined ? String(pos.avg_buy_price) : '');
  };

  const saveEditPos = async (posId) => {
    const qty = parseFloat(String(editQty).replace(',', '.'));
    if (Number.isNaN(qty) || qty <= 0) return;
    const avg =
      editPru.trim() !== '' ? parseFloat(String(editPru).replace(',', '.')) : null;
    await onUpdatePosition(posId, {
      quantity: qty,
      ...(avg !== null && !Number.isNaN(avg) ? { avg_buy_price: avg } : {}),
    });
    setEditingPosId(null);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-popover">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 p-5 sm:flex-nowrap">
          <div className="min-w-0 flex-1">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
              <Sparkles className="h-3 w-3" />
              Valorisation boursière automatique (cours quotidiens + historique 6 mois)
            </div>
            <h2 className="mt-1.5 text-base font-semibold text-slate-900">
              {asset.name} — {formatCurrency(asset.current_value, asset.currency)}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Importez l&apos;export CSV de votre courtier (Fortuneo, BoursoBank, Bourse Direct…) ou
              ajoutez vos ETF/actions : les cours se mettent ensuite à jour tout seuls.
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {positions.length > 0 && (
              <button
                type="button"
                onClick={onRefreshQuotes}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
                Actualiser les cours
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Fermer"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* Quick Actions Bar: CSV Import + Cash Balance */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {/* Broker CSV Import */}
            <div className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="min-w-0">
                <p className="text-xs font-semibold text-slate-900">
                  Import CSV portefeuille (1 clic)
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Fortuneo (Portefeuille → Exporter CSV), BoursoBank, Bourse Direct…
                </p>
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,text/csv"
                onChange={handleFileChange}
                className="hidden"
              />
              <button
                type="button"
                disabled={importing}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
              >
                {importing ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Upload className="h-3.5 w-3.5" />
                )}
                {importing ? 'Import…' : 'Importer CSV'}
              </button>
            </div>

            {/* Cash balance inside PEA */}
            <div className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="min-w-0">
                <p className="text-xs font-semibold text-slate-900">Solde espèces du PEA</p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Liquidités non encore investies sur le PEA
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={cashInput}
                  onChange={(e) => setCashInput(e.target.value)}
                  className="h-8 w-24 rounded-lg border border-slate-200 bg-white px-2.5 text-right text-xs tabular-nums text-slate-900 focus:border-slate-400 focus:outline-none"
                />
                <button
                  type="button"
                  disabled={savingCash}
                  onClick={handleSaveCash}
                  className="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-60"
                >
                  OK
                </button>
              </div>
            </div>
          </div>

          {/* Add Position Form with ISIN/Ticker Autocomplete */}
          <form
            onSubmit={handleAdd}
            className="rounded-xl border border-slate-200 bg-white p-4"
          >
            <p className="mb-2.5 text-xs font-semibold text-slate-900">
              Ajouter un ETF ou une action
            </p>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12">
              <div className="relative sm:col-span-6">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  required
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setSelectedSec(null);
                  }}
                  placeholder="ISIN, ticker ou nom (ex: CW8, WPEA, ESE, Air Liquide…)"
                  className="h-9 w-full rounded-xl border border-slate-200 pl-8 pr-3 text-xs text-slate-900 focus:border-slate-400 focus:outline-none"
                />
              </div>

              <div className="sm:col-span-2">
                <input
                  type="number"
                  step="any"
                  min="0.0001"
                  required
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  placeholder="Quantité *"
                  className="h-9 w-full rounded-xl border border-slate-200 px-3 text-xs tabular-nums text-slate-900 focus:border-slate-400 focus:outline-none"
                />
              </div>

              <div className="sm:col-span-2">
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={pru}
                  onChange={(e) => setPru(e.target.value)}
                  placeholder="PRU (€, opt.)"
                  className="h-9 w-full rounded-xl border border-slate-200 px-3 text-xs tabular-nums text-slate-900 focus:border-slate-400 focus:outline-none"
                />
              </div>

              <div className="sm:col-span-2">
                <button
                  type="submit"
                  disabled={adding}
                  className="inline-flex h-9 w-full items-center justify-center gap-1 rounded-xl bg-slate-900 px-3 text-xs font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
                >
                  {adding ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Plus className="h-3.5 w-3.5" />
                  )}
                  Ajouter
                </button>
              </div>
            </div>

            {/* Quick suggestions list */}
            {!selectedSec && suggestions.length > 0 && (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {searching && (
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                    <Loader2 className="h-3 w-3 animate-spin" /> Recherche…
                  </span>
                )}
                {suggestions.slice(0, 6).map((sec) => (
                  <button
                    key={`${sec.symbol}-${sec.isin}`}
                    type="button"
                    onClick={() => handleSelectSuggestion(sec)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-700 transition hover:border-slate-300 hover:bg-slate-100"
                  >
                    <span className="font-mono font-semibold text-slate-900">{sec.symbol}</span>
                    <span className="max-w-[180px] truncate text-slate-500">{sec.name}</span>
                  </button>
                ))}
              </div>
            )}
          </form>

          {/* Positions Table */}
          {positions.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center">
              <p className="text-sm font-medium text-slate-600">
                Aucun titre dans ce portefeuille pour le moment
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Ajoutez vos lignes ci-dessus ou importez votre CSV pour activer la valorisation
                boursière automatique.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    <th className="py-2.5 pl-4 pr-3">Titre</th>
                    <th className="px-3 py-2.5 text-right">Qté</th>
                    <th className="px-3 py-2.5 text-right">PRU</th>
                    <th className="px-3 py-2.5 text-right">Cours</th>
                    <th className="px-3 py-2.5 text-right">Valorisation</th>
                    <th className="px-3 py-2.5 text-right">+/- Value</th>
                    <th className="py-2.5 pl-2 pr-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {positions.map((pos) => {
                    const isEditing = editingPosId === pos.id;
                    return (
                      <tr key={pos.id} className="hover:bg-slate-50/70">
                        <td className="py-3 pl-4 pr-3">
                          <p className="font-medium text-slate-900">{pos.name}</p>
                          <p className="font-mono text-[11px] text-slate-400">
                            {[pos.symbol, pos.isin].filter(Boolean).join(' · ') || '—'}
                          </p>
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-slate-800">
                          {isEditing ? (
                            <input
                              type="number"
                              step="any"
                              min="0.0001"
                              value={editQty}
                              onChange={(e) => setEditQty(e.target.value)}
                              className="h-7 w-20 rounded border border-slate-300 px-1.5 text-right text-xs"
                            />
                          ) : (
                            pos.quantity
                          )}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-slate-500">
                          {isEditing ? (
                            <input
                              type="number"
                              step="any"
                              min="0"
                              value={editPru}
                              onChange={(e) => setEditPru(e.target.value)}
                              className="h-7 w-20 rounded border border-slate-300 px-1.5 text-right text-xs"
                            />
                          ) : pos.avg_buy_price !== null ? (
                            formatCurrency(pos.avg_buy_price, pos.currency)
                          ) : (
                            '—'
                          )}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums font-medium text-slate-700">
                          {pos.last_price !== null
                            ? formatCurrency(pos.last_price, pos.currency)
                            : '—'}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums font-semibold text-slate-900">
                          {formatCurrency(pos.market_value, pos.currency)}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums">
                          {pos.gain !== null && pos.gain !== undefined ? (
                            <span
                              className={`font-medium ${
                                pos.gain >= 0 ? 'text-emerald-600' : 'text-rose-600'
                              }`}
                            >
                              {formatCurrency(pos.gain, pos.currency, { signed: true })}
                              {pos.gain_pct !== null ? ` (${pos.gain_pct >= 0 ? '+' : ''}${pos.gain_pct}%)` : ''}
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="whitespace-nowrap py-3 pl-2 pr-4 text-right">
                          {isEditing ? (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => saveEditPos(pos.id)}
                                className="rounded bg-slate-900 p-1 text-white hover:bg-slate-800"
                              >
                                <Check className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingPosId(null)}
                                className="rounded border border-slate-200 p-1 text-slate-500 hover:bg-slate-100"
                              >
                                <X className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          ) : (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => startEditPos(pos)}
                                title="Modifier la quantité / PRU"
                                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                              >
                                <Pencil className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => onDeletePosition(pos.id)}
                                title="Supprimer cette ligne"
                                className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
