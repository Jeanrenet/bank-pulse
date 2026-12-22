import React, { useCallback, useEffect, useRef, useState } from 'react';
import { SlidersHorizontal, X } from 'lucide-react';
import { api } from './api/client';
import { getCurrentMonthKey, shiftMonth } from './utils/format';
import Header from './components/Header';
import KpiCards from './components/KpiCards';
import EnrichmentChart from './components/EnrichmentChart';
import AccountsBar from './components/AccountsBar';
import WealthAssetsSection from './components/WealthAssetsSection';
import PeaPortfolioModal from './components/PeaPortfolioModal';
import CategoryDonutChart from './components/CategoryDonutChart';
import CashflowBarChart from './components/CashflowBarChart';
import TransactionsTable from './components/TransactionsTable';
import ConnectPrompt from './components/ConnectPrompt';
import BankSelectorModal from './components/BankSelectorModal';
import WoobConnectModal from './components/WoobConnectModal';
import Toast from './components/Toast';

const AUTO_CONNECT_SESSION_KEY = 'bankpulse_autoconnect_tried';
const AUTO_SYNC_SESSION_KEY = 'bankpulse_autosync_done';

export default function App() {
  const [month, setMonth] = useState(getCurrentMonthKey);
  const [selectedAccountUid, setSelectedAccountUid] = useState('');
  const [selectedCategoryId, setSelectedCategoryId] = useState(null);
  const [search, setSearch] = useState('');

  const [bankStatus, setBankStatus] = useState(null);
  const [summary, setSummary] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [categories, setCategories] = useState([]);

  const [loadingSummary, setLoadingSummary] = useState(true);
  const [loadingTransactions, setLoadingTransactions] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [refreshingQuotes, setRefreshingQuotes] = useState(false);
  const [bankModalOpen, setBankModalOpen] = useState(false);
  const [woobModalOpen, setWoobModalOpen] = useState(false);
  const [activePortfolioAssetId, setActivePortfolioAssetId] = useState(null);
  const [categorizeModalOpen, setCategorizeModalOpen] = useState(false);
  const [updatingTxId, setUpdatingTxId] = useState(null);
  const [toast, setToast] = useState(null);

  const hadAuthErrorRef = useRef(false);

  const showToast = useCallback((type, message) => {
    setToast({ type, message });
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  // Handle OAuth / DSP2 redirect query params
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const connected = params.get('connected');
    const authError = params.get('auth_error');
    const syncWarning = params.get('sync_warning');

    if (authError) {
      hadAuthErrorRef.current = true;
      showToast('error', `Connexion bancaire échouée : ${authError}`);
    } else if (connected === '1' && syncWarning) {
      sessionStorage.removeItem(AUTO_CONNECT_SESSION_KEY);
      showToast(
        'warning',
        `Compte connecté, mais la première synchronisation a échoué : ${syncWarning}`
      );
    } else if (connected === '1') {
      sessionStorage.removeItem(AUTO_CONNECT_SESSION_KEY);
      showToast('success', 'Banque connectée et tous vos comptes ont été synchronisés.');
    }

    if (connected || authError || syncWarning) {
      window.history.replaceState({}, '', window.location.pathname);
    }
  }, [showToast]);

  const fetchStaticData = useCallback(async () => {
    try {
      const [statusData, categoriesData] = await Promise.all([
        api.getBankStatus(),
        api.getCategories(),
      ]);
      setBankStatus(statusData);
      setCategories(categoriesData);
    } catch (err) {
      showToast('error', err.message);
    }
  }, [showToast]);

  const fetchSummary = useCallback(async () => {
    setLoadingSummary(true);
    try {
      const data = await api.getDashboardSummary({
        month,
        accountUid: selectedAccountUid,
      });
      setSummary(data);
    } catch (err) {
      showToast('error', err.message);
    } finally {
      setLoadingSummary(false);
    }
  }, [month, selectedAccountUid, showToast]);

  const fetchTransactions = useCallback(async () => {
    if (!categorizeModalOpen) return;
    setLoadingTransactions(true);
    try {
      const data = await api.getTransactions({
        month,
        accountUid: selectedAccountUid,
        categoryId: selectedCategoryId,
        search,
      });
      setTransactions(data);
    } catch (err) {
      showToast('error', err.message);
    } finally {
      setLoadingTransactions(false);
    }
  }, [categorizeModalOpen, month, selectedAccountUid, selectedCategoryId, search, showToast]);

  useEffect(() => {
    fetchStaticData();
  }, [fetchStaticData]);

  useEffect(() => {
    fetchSummary();
  }, [fetchSummary]);

  useEffect(() => {
    if (!categorizeModalOpen) return undefined;
    const debounce = setTimeout(() => {
      fetchTransactions();
    }, search ? 150 : 0);
    return () => clearTimeout(debounce);
  }, [categorizeModalOpen, fetchTransactions, search]);

  const handleConnect = useCallback(
    async (aspspName = '', aspspCountry = '') => {
      const safeName = typeof aspspName === 'string' ? aspspName : '';
      const safeCountry = typeof aspspCountry === 'string' ? aspspCountry : '';
      if (!safeName) {
        setBankModalOpen(true);
        return;
      }
      setConnecting(true);
      try {
        const { url } = await api.connectBank({
          aspspName: safeName,
          aspspCountry: safeCountry,
        });
        window.location.href = url;
      } catch (err) {
        if (err.code === 'SELECT_BANK') {
          setBankModalOpen(true);
        } else {
          showToast('error', err.message);
        }
        setConnecting(false);
      }
    },
    [showToast]
  );

  const handleSync = useCallback(async () => {
    setSyncing(true);
    try {
      const result = await api.syncBank();
      showToast('success', result.message);
      await Promise.all([fetchStaticData(), fetchSummary()]);
    } catch (err) {
      showToast('error', err.message);
      await fetchStaticData();
    } finally {
      setSyncing(false);
    }
  }, [fetchStaticData, fetchSummary, showToast]);

  // Auto-chain pending_banks from AUTO_CONNECT_BANKS, or open bank selector if none configured
  useEffect(() => {
    if (!bankStatus || hadAuthErrorRef.current) return undefined;

    const pending = bankStatus.pending_banks || [];
    if (bankStatus.configured && pending.length > 0) {
      let attempted = [];
      try {
        attempted = JSON.parse(sessionStorage.getItem('bankpulse_attempted_banks') || '[]');
      } catch {
        attempted = [];
      }

      const nextBank = pending.find(
        (b) => !attempted.includes(`${b.country}:${b.name}`.toLowerCase())
      );
      if (nextBank) {
        const key = `${nextBank.country}:${nextBank.name}`.toLowerCase();
        sessionStorage.setItem('bankpulse_attempted_banks', JSON.stringify([...attempted, key]));
        showToast('info', `Connexion automatique à ${nextBank.name}…`);
        const timer = setTimeout(() => {
          handleConnect(nextBank.name, nextBank.country);
        }, 800);
        return () => clearTimeout(timer);
      }
      return undefined;
    }

    if (
      bankStatus.configured &&
      !bankStatus.connected &&
      !sessionStorage.getItem(AUTO_CONNECT_SESSION_KEY)
    ) {
      sessionStorage.setItem(AUTO_CONNECT_SESSION_KEY, '1');
      setBankModalOpen(true);
      return undefined;
    }

    if (
      bankStatus.connected &&
      !bankStatus.consent_expired &&
      !syncing &&
      !sessionStorage.getItem(AUTO_SYNC_SESSION_KEY)
    ) {
      const lastSyncMs = bankStatus.last_sync_at ? new Date(bankStatus.last_sync_at).getTime() : 0;
      const twoHoursMs = 2 * 60 * 60 * 1000;
      if (!lastSyncMs || Date.now() - lastSyncMs > twoHoursMs) {
        sessionStorage.setItem(AUTO_SYNC_SESSION_KEY, '1');
        handleSync();
      }
    }

    return undefined;
  }, [bankStatus, handleConnect, handleSync, showToast, syncing]);

  const handleUpdateCategory = async (txId, { categoryId, applyToSimilar, pattern }) => {
    setUpdatingTxId(txId);
    try {
      const res = await api.updateTransactionCategory(txId, {
        categoryId,
        applyToSimilar,
        pattern,
      });
      if (applyToSimilar && res.updated_similar_count > 0) {
        showToast(
          'success',
          `Catégorie enregistrée et appliquée à ${res.updated_similar_count} opération(s) similaire(s).`
        );
      } else if (applyToSimilar) {
        showToast('success', 'Catégorie enregistrée et règle automatique créée.');
      } else {
        showToast('success', 'Catégorie mise à jour et verrouillée.');
      }
      await Promise.all([fetchSummary(), fetchTransactions()]);
    } catch (err) {
      showToast('error', err.message);
    } finally {
      setUpdatingTxId(null);
    }
  };

  const handleCreateAsset = async (payload) => {
    try {
      const created = await api.createWealthAsset(payload);
      showToast('success', `${payload.name} ajouté à votre patrimoine.`);
      await fetchSummary();
      return created;
    } catch (err) {
      showToast('error', err.message);
      return null;
    }
  };

  const handleUpdateAsset = async (assetId, payload) => {
    try {
      await api.updateWealthAsset(assetId, payload);
      showToast('success', 'Placement mis à jour.');
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleDeleteAsset = async (assetId) => {
    try {
      await api.deleteWealthAsset(assetId);
      if (activePortfolioAssetId === assetId) setActivePortfolioAssetId(null);
      showToast('success', 'Placement supprimé.');
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleAddPosition = async (assetId, payload) => {
    try {
      await api.addWealthPosition(assetId, payload);
      showToast('success', 'Titre ajouté et cours récupéré en direct.');
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleUpdatePosition = async (positionId, payload) => {
    try {
      await api.updateWealthPosition(positionId, payload);
      showToast('success', 'Ligne mise à jour.');
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleDeletePosition = async (positionId) => {
    try {
      await api.deleteWealthPosition(positionId);
      showToast('success', 'Ligne supprimée.');
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleImportCsv = async (assetId, { csvBase64, replaceExisting }) => {
    try {
      const res = await api.importWealthCsv(assetId, { csvBase64, replaceExisting });
      showToast(
        'success',
        `Import CSV réussi : ${res.imported_count} titre(s) importé(s), ${res.prices_updated} cours actualisé(s).`
      );
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleRefreshQuotes = async () => {
    setRefreshingQuotes(true);
    try {
      const res = await api.refreshWealthQuotes();
      showToast('success', res.message);
      await fetchSummary();
    } catch (err) {
      showToast('error', err.message);
    } finally {
      setRefreshingQuotes(false);
    }
  };

  const accounts = summary?.accounts || [];
  const wealthAssets = summary?.wealth_assets || [];
  const activePortfolioAsset =
    wealthAssets.find((a) => a.id === activePortfolioAssetId) || null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Header
        month={month}
        onPrevMonth={() => {
          setMonth((m) => shiftMonth(m, -1));
          setSelectedCategoryId(null);
        }}
        onNextMonth={() => {
          setMonth((m) => shiftMonth(m, 1));
          setSelectedCategoryId(null);
        }}
        accounts={accounts}
        selectedAccountUid={selectedAccountUid}
        onSelectAccount={(uid) => {
          setSelectedAccountUid(uid);
          setSelectedCategoryId(null);
        }}
        bankStatus={bankStatus}
        syncing={syncing}
        connecting={connecting}
        onSync={handleSync}
        onConnect={handleConnect}
      />

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        {bankStatus && !bankStatus.connected && (
          <ConnectPrompt
            status={bankStatus}
            onConnect={handleConnect}
            onOpenWoob={() => setWoobModalOpen(true)}
            connecting={connecting}
          />
        )}

        {/* 1. Patrimoine total, Enrichissement, Revenus & Dépenses */}
        <KpiCards
          summary={summary}
          selectedAccountUid={selectedAccountUid}
          loading={loadingSummary}
        />

        {/* 2. Courbe d'enrichissement (6 mois) */}
        <EnrichmentChart
          data={summary?.wealth_history || []}
          currency={summary?.currency || 'EUR'}
        />

        {/* 3. Dépenses par catégorie & Revenus vs Dépenses */}
        <section
          aria-label="Analyses graphiques"
          className="grid grid-cols-1 gap-6 lg:grid-cols-2"
        >
          <CategoryDonutChart
            breakdown={summary?.category_breakdown || []}
            totalExpenses={summary?.monthly_expenses || 0}
            currency={summary?.currency || 'EUR'}
            selectedCategoryId={selectedCategoryId}
            onSelectCategory={setSelectedCategoryId}
          />
          <CashflowBarChart
            data={summary?.monthly_cashflow || []}
            currency={summary?.currency || 'EUR'}
          />
        </section>

        {/* 4. Comptes bancaires synchronisés */}
        <AccountsBar
          accounts={accounts}
          selectedAccountUid={selectedAccountUid}
          onSelectAccount={(uid) => {
            setSelectedAccountUid(uid);
            setSelectedCategoryId(null);
          }}
          onAddAccount={() => setBankModalOpen(true)}
          connecting={connecting}
        />

        {/* 5. Placements & PEA (Woob ou Valorisation boursière automatique) */}
        {!selectedAccountUid && (
          <WealthAssetsSection
            assets={wealthAssets}
            onCreateAsset={handleCreateAsset}
            onUpdateAsset={handleUpdateAsset}
            onDeleteAsset={handleDeleteAsset}
            onOpenPortfolio={(assetId) => setActivePortfolioAssetId(assetId)}
            onOpenWoob={() => setWoobModalOpen(true)}
            onRefreshQuotes={handleRefreshQuotes}
            refreshingQuotes={refreshingQuotes}
          />
        )}

        {/* Discreet links to Woob manager & category adjustments */}
        <div className="flex flex-wrap justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={() => setWoobModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 shadow-xs transition hover:border-indigo-300 hover:bg-indigo-50/50"
          >
            Gérer Woob (Banques &amp; PEA)
          </button>
          <button
            type="button"
            onClick={() => setCategorizeModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 shadow-xs transition hover:border-slate-300 hover:text-slate-900"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            Ajuster les catégories
          </button>
        </div>
      </main>

      <footer className="mx-auto max-w-7xl px-4 pb-8 pt-2 text-center text-xs text-slate-400 sm:px-6 lg:px-8">
        BankPulse · Auto-hébergé · Enable Banking (DSP2) &amp; Woob · Données stockées localement dans SQLite
      </footer>

      <BankSelectorModal
        open={bankModalOpen}
        onClose={() => setBankModalOpen(false)}
        onSelectBank={(name, country) => handleConnect(name, country)}
        connecting={connecting}
      />

      <WoobConnectModal
        open={woobModalOpen}
        onClose={() => setWoobModalOpen(false)}
        onSynced={async () => {
          await Promise.all([fetchStaticData(), fetchSummary()]);
        }}
        onNotify={showToast}
      />

      <PeaPortfolioModal
        asset={activePortfolioAsset}
        open={Boolean(activePortfolioAsset)}
        onClose={() => setActivePortfolioAssetId(null)}
        onAddPosition={handleAddPosition}
        onUpdatePosition={handleUpdatePosition}
        onDeletePosition={handleDeletePosition}
        onUpdateAsset={handleUpdateAsset}
        onImportCsv={handleImportCsv}
        onRefreshQuotes={handleRefreshQuotes}
        refreshing={refreshingQuotes}
      />

      {/* Optional categorization drawer/modal (hidden by default) */}
      {categorizeModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-xs"
          onClick={(e) => {
            if (e.target === e.currentTarget) setCategorizeModalOpen(false);
          }}
        >
          <div className="flex max-h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 shadow-popover">
            <div className="flex items-center justify-between border-b border-slate-200 bg-white px-5 py-3.5">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Ajuster la catégorisation
                </h2>
                <p className="text-xs text-slate-500">
                  Corrigez une catégorie en 1 clic pour affiner votre graphique « Dépenses par catégorie ».
                </p>
              </div>
              <button
                type="button"
                onClick={() => setCategorizeModalOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4">
              <TransactionsTable
                transactions={transactions}
                categories={categories}
                search={search}
                onSearchChange={setSearch}
                selectedCategoryId={selectedCategoryId}
                onSelectCategory={setSelectedCategoryId}
                onUpdateCategory={handleUpdateCategory}
                updatingTxId={updatingTxId}
                loading={loadingTransactions}
              />
            </div>
          </div>
        </div>
      )}

      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
