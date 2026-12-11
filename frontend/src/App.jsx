import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api/client';
import { getCurrentMonthKey, shiftMonth } from './utils/format';
import Header from './components/Header';
import KpiCards from './components/KpiCards';
import CategoryDonutChart from './components/CategoryDonutChart';
import CashflowBarChart from './components/CashflowBarChart';
import TransactionsTable from './components/TransactionsTable';
import ConnectPrompt from './components/ConnectPrompt';
import Toast from './components/Toast';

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
  const [loadingTransactions, setLoadingTransactions] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [updatingTxId, setUpdatingTxId] = useState(null);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((type, message) => {
    setToast({ type, message });
  }, []);

  // Auto-dismiss toast after 5s
  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  // Handle OAuth / DSP2 redirect query params (?connected=1, ?auth_error=..., ?sync_warning=...)
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const connected = params.get('connected');
    const authError = params.get('auth_error');
    const syncWarning = params.get('sync_warning');

    if (authError) {
      showToast('error', `Connexion bancaire échouée : ${authError}`);
    } else if (connected === '1' && syncWarning) {
      showToast(
        'warning',
        `Compte connecté, mais la première synchronisation a échoué : ${syncWarning}`
      );
    } else if (connected === '1') {
      showToast('success', "Connexion Caisse d'Épargne établie et comptes synchronisés.");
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
  }, [month, selectedAccountUid, selectedCategoryId, search, showToast]);

  useEffect(() => {
    fetchStaticData();
  }, [fetchStaticData]);

  useEffect(() => {
    fetchSummary();
  }, [fetchSummary]);

  useEffect(() => {
    const debounce = setTimeout(() => {
      fetchTransactions();
    }, search ? 150 : 0);
    return () => clearTimeout(debounce);
  }, [fetchTransactions, search]);

  const handleConnect = async () => {
    setConnecting(true);
    try {
      const { url } = await api.connectBank();
      window.location.href = url;
    } catch (err) {
      showToast('error', err.message);
      setConnecting(false);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      const result = await api.syncBank();
      showToast('success', result.message);
      await Promise.all([fetchStaticData(), fetchSummary(), fetchTransactions()]);
    } catch (err) {
      showToast('error', err.message);
      await fetchStaticData();
    } finally {
      setSyncing(false);
    }
  };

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

  const accounts = summary?.accounts || [];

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
            connecting={connecting}
          />
        )}

        <KpiCards
          summary={summary}
          selectedAccountUid={selectedAccountUid}
          loading={loadingSummary}
        />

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
      </main>

      <footer className="mx-auto max-w-7xl px-4 pb-8 pt-2 text-center text-xs text-slate-400 sm:px-6 lg:px-8">
        BankPulse · Auto-hébergé en lecture seule · Intégration Enable Banking (DSP2) · Données stockées localement dans SQLite
      </footer>

      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
