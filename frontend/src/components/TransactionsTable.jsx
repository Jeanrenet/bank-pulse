import React from 'react';
import { Filter, Search, X } from 'lucide-react';
import { formatCurrency, formatShortDate } from '../utils/format';
import CategoryPicker from './CategoryPicker';

export default function TransactionsTable({
  transactions = [],
  categories = [],
  search,
  onSearchChange,
  selectedCategoryId,
  onSelectCategory,
  onUpdateCategory,
  updatingTxId,
  loading,
}) {
  const activeCategory = categories.find((c) => c.id === selectedCategoryId);

  return (
    <section
      aria-label="Journal des opérations catégorisées"
      className="rounded-2xl border border-slate-200/90 bg-white shadow-card"
    >
      {/* Toolbar */}
      <div className="flex flex-col gap-3 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">Journal des opérations</h2>
            <span className="tabular-nums rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
              {transactions.length}
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Opérations comptabilisées (statut BOOK) · Survolez un libellé pour le détail brut
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Instant Search */}
          <div className="relative flex-1 sm:w-64 sm:flex-initial">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="input-search-transactions"
              type="text"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Rechercher libellé, montant…"
              className="h-9 w-full rounded-xl border border-slate-200 bg-slate-50/60 pl-9 pr-8 text-sm text-slate-900 placeholder:text-slate-400 transition focus:border-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/5"
            />
            {search && (
              <button
                type="button"
                onClick={() => onSearchChange('')}
                aria-label="Effacer la recherche"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {/* Category filter dropdown */}
          <div className="relative">
            <Filter className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <select
              id="select-category-filter"
              value={selectedCategoryId || ''}
              onChange={(e) =>
                onSelectCategory(e.target.value ? Number(e.target.value) : null)
              }
              aria-label="Filtrer par catégorie"
              className="h-9 appearance-none rounded-xl border border-slate-200 bg-white pl-8 pr-8 text-xs font-medium text-slate-700 transition hover:border-slate-300 focus:border-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/5"
            >
              <option value="">Toutes les catégories</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Active Category Filter Banner */}
      {activeCategory && (
        <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/70 px-5 py-2 text-xs">
          <span className="flex items-center gap-2 text-slate-600">
            Filtré par catégorie :
            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-900">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: activeCategory.color }}
              />
              {activeCategory.name}
            </span>
          </span>
          <button
            type="button"
            onClick={() => onSelectCategory(null)}
            className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-slate-900"
          >
            <X className="h-3.5 w-3.5" />
            Retirer le filtre
          </button>
        </div>
      )}

      {/* Table */}
      <div className="overflow-x-auto">
        {loading ? (
          <div className="space-y-3 p-6">
            {[1, 2, 3, 4, 5].map((i) => (
              <div key={i} className="h-10 animate-pulse rounded-xl bg-slate-100/80" />
            ))}
          </div>
        ) : transactions.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <p className="text-sm font-medium text-slate-600">
              Aucune opération trouvée pour cette sélection.
            </p>
            <p className="mt-1 text-xs text-slate-400">
              Essayez un autre mois, modifiez vos filtres ou lancez une synchronisation.
            </p>
          </div>
        ) : (
          <table className="w-full min-w-[680px] border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <th className="py-3 pl-5 pr-3">Date</th>
                <th className="px-3 py-3">Libellé</th>
                <th className="px-3 py-3">Compte</th>
                <th className="px-3 py-3">Catégorie</th>
                <th className="py-3 pl-3 pr-5 text-right">Montant</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {transactions.map((tx) => {
                const isCredit = tx.amount > 0;
                const rawDetail = [tx.creditor_name, tx.remittance_information]
                  .filter(Boolean)
                  .join(' — ');

                return (
                  <tr
                    key={tx.id}
                    className="group transition hover:bg-slate-50/80"
                  >
                    <td className="whitespace-nowrap py-3.5 pl-5 pr-3 tabular-nums text-xs font-medium text-slate-500">
                      {formatShortDate(tx.booking_date)}
                    </td>

                    <td className="max-w-xs px-3 py-3.5 sm:max-w-md">
                      <div className="relative inline-block max-w-full">
                        <p
                          title={rawDetail || tx.cleaned_label}
                          className="truncate font-medium text-slate-900"
                        >
                          {tx.cleaned_label}
                        </p>
                        {rawDetail && rawDetail !== tx.cleaned_label && (
                          <p
                            title={rawDetail}
                            className="mt-0.5 truncate text-xs text-slate-400"
                          >
                            {tx.remittance_information || tx.creditor_name}
                          </p>
                        )}
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-3.5">
                      <span className="inline-flex items-center rounded-lg bg-slate-100/80 px-2 py-0.5 text-xs font-medium text-slate-600">
                        {tx.account_name}
                      </span>
                    </td>

                    <td className="whitespace-nowrap px-3 py-3.5">
                      <CategoryPicker
                        transaction={tx}
                        categories={categories}
                        onSelect={onUpdateCategory}
                        disabled={updatingTxId === tx.id}
                      />
                    </td>

                    <td
                      className={`whitespace-nowrap py-3.5 pl-3 pr-5 text-right tabular-nums text-sm font-semibold ${
                        isCredit ? 'text-emerald-600' : 'text-slate-900'
                      }`}
                    >
                      {formatCurrency(tx.amount, tx.currency, { signed: true })}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
