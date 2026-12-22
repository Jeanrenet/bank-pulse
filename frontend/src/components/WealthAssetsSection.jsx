import React, { useState } from 'react';
import {
  Check,
  LineChart,
  Link2,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  TrendingUp,
  X,
} from 'lucide-react';
import { formatCurrency } from '../utils/format';

const ASSET_TYPES = ['PEA', 'CTO', 'Assurance-Vie', 'Livret', 'Crypto', 'Autre'];
const MARKET_TYPES = new Set(['PEA', 'CTO']);

export default function WealthAssetsSection({
  assets = [],
  onCreateAsset,
  onUpdateAsset,
  onDeleteAsset,
  onOpenPortfolio,
  onOpenWoob,
  onRefreshQuotes,
  refreshingQuotes,
}) {
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('PEA');
  const [assetType, setAssetType] = useState('PEA');
  const [currentValue, setCurrentValue] = useState('');
  const [investedAmount, setInvestedAmount] = useState('');
  const [saving, setSaving] = useState(false);

  const [editingId, setEditingId] = useState(null);
  const [editValue, setEditValue] = useState('');
  const [editInvested, setEditInvested] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    const isMarketType = MARKET_TYPES.has(assetType);
    const val =
      currentValue.trim() !== ''
        ? parseFloat(String(currentValue).replace(',', '.'))
        : 0;
    if (Number.isNaN(val) || val < 0) return;

    const inv =
      investedAmount.trim() !== ''
        ? parseFloat(String(investedAmount).replace(',', '.'))
        : null;

    setSaving(true);
    try {
      const created = await onCreateAsset({
        name: name.trim() || assetType,
        asset_type: assetType,
        current_value: val,
        invested_amount: inv !== null && !Number.isNaN(inv) ? inv : null,
      });
      setName('PEA');
      setAssetType('PEA');
      setCurrentValue('');
      setInvestedAmount('');
      setShowForm(false);

      // If user created a PEA/CTO without manual total, immediately open the live positions / CSV importer
      if (created && isMarketType && val === 0 && onOpenPortfolio) {
        onOpenPortfolio(created.id);
      }
    } finally {
      setSaving(false);
    }
  };

  const startEdit = (asset) => {
    setEditingId(asset.id);
    setEditValue(String(asset.current_value));
    setEditInvested(
      asset.invested_amount !== null && asset.invested_amount !== undefined
        ? String(asset.invested_amount)
        : ''
    );
  };

  const saveEdit = async (assetId) => {
    const val = parseFloat(String(editValue).replace(',', '.'));
    if (Number.isNaN(val) || val < 0) return;
    const inv =
      editInvested.trim() !== ''
        ? parseFloat(String(editInvested).replace(',', '.'))
        : null;
    await onUpdateAsset(assetId, {
      current_value: val,
      ...(inv !== null && !Number.isNaN(inv) ? { invested_amount: inv } : {}),
    });
    setEditingId(null);
  };

  const totalInvested = assets.reduce((sum, a) => sum + Number(a.current_value || 0), 0);
  const hasLivePositions = assets.some((a) => a.is_live_tracked);

  return (
    <section aria-label="Placements et PEA" className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Placements &amp; PEA
          </h2>
          {assets.length > 0 && (
            <span className="tabular-nums rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
              {formatCurrency(totalInvested)}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onOpenWoob && (
            <button
              id="btn-connect-woob"
              type="button"
              onClick={onOpenWoob}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white shadow-xs transition hover:bg-indigo-700"
            >
              <Link2 className="h-3.5 w-3.5" />
              Synchroniser via Woob
            </button>
          )}
          {hasLivePositions && (
            <button
              id="btn-refresh-pea-quotes"
              type="button"
              onClick={onRefreshQuotes}
              disabled={refreshingQuotes}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-1.5 text-xs font-medium text-emerald-800 transition hover:bg-emerald-100/70 disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshingQuotes ? 'animate-spin' : ''}`} />
              {refreshingQuotes ? 'Mise à jour…' : 'Actualiser les cours'}
            </button>
          )}
          <button
            id="btn-add-pea"
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-xs transition hover:border-slate-300 hover:bg-slate-50"
          >
            {showForm ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
            {showForm ? 'Annuler' : 'Ajouter manuellement / CSV'}
          </button>
        </div>
      </div>

      {/* Add PEA / Asset Form */}
      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card"
        >
          <p className="mb-3 text-xs text-slate-500">
            Pour un <strong>PEA ou CTO</strong>, laissez la valorisation vide pour{' '}
            <strong>importer votre CSV courtier</strong> ou choisir vos ETF/actions : les cours
            seront ensuite mis à jour <strong>automatiquement chaque jour</strong>.
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Type</label>
              <select
                value={assetType}
                onChange={(e) => {
                  setAssetType(e.target.value);
                  if (ASSET_TYPES.includes(name)) setName(e.target.value);
                }}
                className="h-9 w-full rounded-xl border border-slate-200 bg-white px-2.5 text-sm text-slate-900 focus:border-slate-400 focus:outline-none"
              >
                {ASSET_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Nom</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Ex: PEA"
                className="h-9 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900 focus:border-slate-400 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">
                Valorisation (€, vide = suivi auto)
              </label>
              <input
                type="number"
                step="0.01"
                min="0"
                required={!MARKET_TYPES.has(assetType)}
                value={currentValue}
                onChange={(e) => setCurrentValue(e.target.value)}
                placeholder={MARKET_TYPES.has(assetType) ? 'Automatique par titres' : '15000'}
                className="h-9 w-full rounded-xl border border-slate-200 px-3 text-sm tabular-nums text-slate-900 focus:border-slate-400 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">
                Total versé (€, optionnel)
              </label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={investedAmount}
                onChange={(e) => setInvestedAmount(e.target.value)}
                placeholder="12000"
                className="h-9 w-full rounded-xl border border-slate-200 px-3 text-sm tabular-nums text-slate-900 focus:border-slate-400 focus:outline-none"
              />
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                disabled={saving}
                className="h-9 w-full rounded-xl bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
              >
                {saving
                  ? 'Création…'
                  : MARKET_TYPES.has(assetType) && !currentValue
                  ? 'Configurer les titres →'
                  : 'Enregistrer'}
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Assets Grid */}
      {assets.length === 0 && !showForm ? (
        <div className="flex flex-col items-start justify-between gap-3 rounded-2xl border border-dashed border-slate-300 bg-white/70 p-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <TrendingUp className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-medium text-slate-800">
                Synchronisez automatiquement votre PEA via Woob (ou import CSV)
              </p>
              <p className="text-xs text-slate-500">
                Connectez votre banque via Woob en local pour remonter directement votre PEA, vos
                titres et votre valorisation exacte.
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {onOpenWoob && (
              <button
                type="button"
                onClick={onOpenWoob}
                className="rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white transition hover:bg-indigo-700"
              >
                Connecter via Woob
              </button>
            )}
            <button
              type="button"
              onClick={() => setShowForm(true)}
              className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
            >
              + Manuel / CSV
            </button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {assets.map((asset) => {
            const isEditing = editingId === asset.id;
            const supportsLive = MARKET_TYPES.has(asset.asset_type) || asset.is_live_tracked;

            return (
              <div
                key={asset.id}
                className="flex flex-col justify-between rounded-2xl border border-slate-200/90 bg-white p-4 shadow-card"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-block rounded-md bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-indigo-700">
                        {asset.asset_type}
                      </span>
                      {asset.source === 'woob' && (
                        <span className="inline-flex items-center gap-0.5 rounded-md bg-slate-900 px-1.5 py-0.5 text-[10px] font-medium text-white">
                          Woob
                        </span>
                      )}
                      {asset.is_live_tracked && (
                        <span className="inline-flex items-center gap-0.5 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
                          <Sparkles className="h-2.5 w-2.5" />
                          {asset.positions.length} titre{asset.positions.length > 1 ? 's' : ''}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 truncate text-xs font-semibold text-slate-900">
                      {asset.name}
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    {!isEditing && (
                      <>
                        {!asset.is_live_tracked && (
                          <button
                            type="button"
                            onClick={() => startEdit(asset)}
                            title="Mettre à jour la valorisation"
                            className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => onDeleteAsset(asset.id)}
                          title="Supprimer"
                          className="rounded-lg p-1 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {isEditing ? (
                  <div className="mt-2.5 space-y-2">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={editValue}
                      onChange={(e) => setEditValue(e.target.value)}
                      placeholder="Valeur actuelle (€)"
                      className="h-8 w-full rounded-lg border border-slate-300 px-2 text-xs tabular-nums text-slate-900 focus:outline-none"
                    />
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={editInvested}
                      onChange={(e) => setEditInvested(e.target.value)}
                      placeholder="Total versé (€, opt.)"
                      className="h-8 w-full rounded-lg border border-slate-200 px-2 text-xs tabular-nums text-slate-700 focus:outline-none"
                    />
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => saveEdit(asset.id)}
                        className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-slate-900 py-1 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        <Check className="h-3 w-3" /> OK
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded-lg border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50"
                      >
                        Annuler
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="mt-2.5">
                    <p className="tabular-nums text-lg font-semibold tracking-tight text-slate-900">
                      {formatCurrency(asset.current_value, asset.currency)}
                    </p>
                    {asset.gain !== null && asset.gain !== undefined ? (
                      <p
                        className={`mt-0.5 tabular-nums text-[11px] font-medium ${
                          asset.gain >= 0 ? 'text-emerald-600' : 'text-rose-600'
                        }`}
                      >
                        {formatCurrency(asset.gain, asset.currency, { signed: true })}
                        {asset.gain_pct !== null
                          ? ` (${asset.gain_pct >= 0 ? '+' : ''}${asset.gain_pct}%)`
                          : ''}
                      </p>
                    ) : (
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        {asset.is_live_tracked ? 'Suivi boursier automatique' : 'Valorisation suivie'}
                      </p>
                    )}

                    {supportsLive && (
                      <button
                        type="button"
                        onClick={() => onOpenPortfolio(asset.id)}
                        className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-100"
                      >
                        <LineChart className="h-3.5 w-3.5" />
                        {asset.is_live_tracked ? 'Gérer les titres / CSV' : 'Activer suivi auto (titres / CSV)'}
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
