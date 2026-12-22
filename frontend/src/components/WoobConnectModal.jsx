import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  Download,
  KeyRound,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Smartphone,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { formatLastSync } from '../utils/format';

export default function WoobConnectModal({ open, onClose, onSynced, onNotify }) {
  const [status, setStatus] = useState(null);
  const [modules, setModules] = useState([]);
  const [loading, setLoading] = useState(false);
  const [updatingModules, setUpdatingModules] = useState(false);

  // Wizard state: 'list' | 'pick_module' | 'credentials' | '2fa'
  const [view, setView] = useState('list');
  const [search, setSearch] = useState('');
  const [selectedModule, setSelectedModule] = useState(null);
  const [fields, setFields] = useState([]);
  const [loadingFields, setLoadingFields] = useState(false);
  const [fieldError, setFieldError] = useState('');

  const [displayName, setDisplayName] = useState('');
  const [syncScope, setSyncScope] = useState('wealth_only');
  const [credValues, setCredValues] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [syncingConnId, setSyncingConnId] = useState(null);

  // 2FA challenge state
  const [challenge, setChallenge] = useState(null); // { connId, type: '2fa_otp'|'2fa_app', message, fields, mediumLabel }
  const [otpAnswers, setOtpAnswers] = useState({});

  const loadStatusAndModules = useCallback(async () => {
    setLoading(true);
    try {
      const [st, mods] = await Promise.all([api.getWoobStatus(), api.getWoobModules()]);
      setStatus(st);
      setModules(mods || []);
      if (st?.installed && (st.connections || []).length === 0) {
        setView('pick_module');
      } else {
        setView('list');
      }
    } catch (err) {
      onNotify?.('error', err.message);
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    if (open) {
      setChallenge(null);
      setOtpAnswers({});
      setSearch('');
      setFieldError('');
      loadStatusAndModules();
    }
  }, [open, loadStatusAndModules]);

  const filteredModules = useMemo(() => {
    const q = search.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    if (!q) return modules.slice(0, 40);
    return modules
      .filter((m) => {
        const hay = `${m.name} ${m.label} ${m.description}`
          .toLowerCase()
          .normalize('NFD')
          .replace(/[\u0300-\u036f]/g, '');
        return hay.includes(q);
      })
      .slice(0, 40);
  }, [modules, search]);

  if (!open) return null;

  const handleSelectModule = async (mod) => {
    setSelectedModule(mod);
    setDisplayName(mod.label);
    setSyncScope('wealth_only');
    setFields([]);
    setCredValues({});
    setFieldError('');
    setView('credentials');
    setLoadingFields(true);

    try {
      const modFields = await api.getWoobModuleFields(mod.name);
      setFields(modFields || []);
      const defaults = {};
      for (const f of modFields || []) {
        if (f.default) {
          defaults[f.id] = f.default;
        } else if (f.choices && f.choices.length > 0) {
          defaults[f.id] = f.choices[0].value;
        } else {
          defaults[f.id] = '';
        }
      }
      setCredValues(defaults);
    } catch (err) {
      setFieldError(err.message);
    } finally {
      setLoadingFields(false);
    }
  };

  const handleSyncResult = async (res) => {
    if (res.status === '2fa_otp' || res.status === '2fa_app') {
      setChallenge({
        connId: res.connection.id,
        bankLabel: res.connection.display_name,
        type: res.status,
        message: res.message,
        fields: res.challenge_fields || [],
        mediumLabel: res.medium_label,
      });
      const initialAnswers = {};
      for (const f of res.challenge_fields || []) {
        initialAnswers[f.id] = '';
      }
      setOtpAnswers(initialAnswers);
      setView('2fa');
      return;
    }

    if (res.status === 'ok') {
      onNotify?.('success', res.message);
      setChallenge(null);
      await onSynced?.();
      const st = await api.getWoobStatus();
      setStatus(st);
      setView('list');
      return;
    }

    onNotify?.('error', res.message || 'Erreur de synchronisation Woob.');
    const st = await api.getWoobStatus();
    setStatus(st);
    setView('list');
  };

  const handleCreateConnection = async (e) => {
    e.preventDefault();
    if (!selectedModule) return;
    setSubmitting(true);
    try {
      const res = await api.createWoobConnection({
        module_name: selectedModule.name,
        display_name: displayName.trim() || selectedModule.label,
        sync_scope: syncScope,
        credentials: credValues,
      });
      await handleSyncResult(res);
    } catch (err) {
      onNotify?.('error', err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSyncExisting = async (connId) => {
    setSyncingConnId(connId);
    try {
      const res = await api.syncWoobConnection(connId, {});
      await handleSyncResult(res);
    } catch (err) {
      onNotify?.('error', err.message);
    } finally {
      setSyncingConnId(null);
    }
  };

  const handleSubmit2FA = async (e) => {
    if (e) e.preventDefault();
    if (!challenge) return;
    setSubmitting(true);
    try {
      const payload =
        challenge.type === '2fa_app'
          ? { resume: true }
          : { answers: otpAnswers, resume: false };
      const res = await api.syncWoobConnection(challenge.connId, payload);
      await handleSyncResult(res);
    } catch (err) {
      onNotify?.('error', err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteConn = async (connId) => {
    try {
      await api.deleteWoobConnection(connId);
      onNotify?.('success', 'Connexion Woob supprimée.');
      await onSynced?.();
      const st = await api.getWoobStatus();
      setStatus(st);
    } catch (err) {
      onNotify?.('error', err.message);
    }
  };

  const handleUpdateModules = async () => {
    setUpdatingModules(true);
    try {
      const res = await api.updateWoobModules();
      onNotify?.('success', `Modules Woob mis à jour (${res.modules_count} modules indexés).`);
      const mods = await api.getWoobModules();
      setModules(mods || []);
    } catch (err) {
      onNotify?.('error', err.message);
    } finally {
      setUpdatingModules(false);
    }
  };

  const connections = status?.connections || [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !submitting) onClose();
      }}
    >
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-popover">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-100 p-5">
          <div className="min-w-0 flex-1">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-medium text-indigo-700">
              <ShieldCheck className="h-3 w-3" />
              Woob local {status?.version ? `v${status.version}` : ''} · Chiffrement local Fernet
            </div>
            <h2 className="mt-1.5 text-base font-semibold text-slate-900">
              Synchronisation directe PEA &amp; Banques via Woob
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Récupère directement votre PEA, vos titres, Livrets et comptes depuis l&apos;espace
              client de votre banque (100 % local sur votre machine).
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Fermer"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5">
          {loading ? (
            <div className="flex flex-col items-center justify-center gap-2 py-12 text-slate-500">
              <Loader2 className="h-5 w-5 animate-spin" />
              <span className="text-xs">Chargement de Woob…</span>
            </div>
          ) : status && !status.installed ? (
            <div className="space-y-4 rounded-2xl border border-amber-200 bg-amber-50/70 p-5">
              <div className="flex items-start gap-3">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                <div className="space-y-2 text-xs text-amber-950">
                  <p className="text-sm font-semibold">
                    Woob n&apos;est pas encore installé dans votre environnement Python
                  </p>
                  <p>
                    Exécutez cette commande dans votre terminal, puis redémarrez le backend FastAPI :
                  </p>
                  <pre className="overflow-x-auto rounded-xl bg-slate-900 px-3.5 py-2.5 font-mono text-xs text-slate-100">
                    python3 -m pip install woob
                  </pre>
                </div>
              </div>
              <button
                type="button"
                onClick={loadStatusAndModules}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Revérifier l&apos;installation
              </button>
            </div>
          ) : view === 'list' ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Connexions Woob actives ({connections.length})
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleUpdateModules}
                    disabled={updatingModules}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
                  >
                    <Download className={`h-3.5 w-3.5 ${updatingModules ? 'animate-bounce' : ''}`} />
                    {updatingModules ? 'Mise à jour…' : 'MAJ modules Woob'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setView('pick_module')}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-800"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Ajouter une banque
                  </button>
                </div>
              </div>

              {connections.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center">
                  <p className="text-sm font-medium text-slate-600">
                    Aucune connexion Woob configurée
                  </p>
                  <button
                    type="button"
                    onClick={() => setView('pick_module')}
                    className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Connecter ma banque / mon PEA
                  </button>
                </div>
              ) : (
                <div className="space-y-2.5">
                  {connections.map((conn) => (
                    <div
                      key={conn.id}
                      className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-slate-50/50 p-4 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-slate-900">
                            {conn.display_name}
                          </span>
                          <span className="rounded-md bg-slate-200/70 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                            {conn.module_name}
                          </span>
                          <span className="rounded-md bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700">
                            {conn.sync_scope === 'wealth_only'
                              ? 'PEA & Placements'
                              : 'Tous les comptes + PEA'}
                          </span>
                          {conn.status === 'ok' && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600">
                              <CheckCircle2 className="h-3 w-3" /> OK
                            </span>
                          )}
                          {conn.status === '2fa_required' && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-600">
                              <Smartphone className="h-3 w-3" /> 2FA requise
                            </span>
                          )}
                          {conn.status === 'error' && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-600">
                              <AlertTriangle className="h-3 w-3" /> Erreur
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-slate-500">
                          Dernière synchro : {formatLastSync(conn.last_sync_at)}
                        </p>
                        {conn.last_error && (
                          <p className="mt-1 text-[11px] text-rose-600">{conn.last_error}</p>
                        )}
                      </div>

                      <div className="flex shrink-0 items-center gap-2">
                        <button
                          type="button"
                          disabled={syncingConnId === conn.id}
                          onClick={() => handleSyncExisting(conn.id)}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
                        >
                          <RefreshCw
                            className={`h-3.5 w-3.5 ${
                              syncingConnId === conn.id ? 'animate-spin' : ''
                            }`}
                          />
                          {syncingConnId === conn.id ? 'Synchro…' : 'Synchroniser'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteConn(conn.id)}
                          title="Supprimer cette connexion Woob"
                          className="rounded-xl border border-slate-200 bg-white p-1.5 text-slate-400 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : view === 'pick_module' ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                {connections.length > 0 ? (
                  <button
                    type="button"
                    onClick={() => setView('list')}
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Mes connexions ({connections.length})
                  </button>
                ) : (
                  <span className="text-xs font-semibold text-slate-700">
                    1. Choisissez votre banque ou courtier PEA
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleUpdateModules}
                  disabled={updatingModules}
                  className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800 disabled:opacity-60"
                >
                  <Download className="h-3 w-3" />
                  {updatingModules ? 'Mise à jour…' : 'MAJ modules Woob'}
                </button>
              </div>

              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  autoFocus
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Rechercher (Fortuneo, Caisse d'Épargne, BoursoBank, Bourse Direct…)"
                  className="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm text-slate-900 focus:border-slate-400 focus:outline-none"
                />
              </div>

              <div className="max-h-80 space-y-1 overflow-y-auto pr-1">
                {filteredModules.map((mod) => (
                  <button
                    key={mod.name}
                    type="button"
                    onClick={() => handleSelectModule(mod)}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-transparent px-3 py-2.5 text-left transition hover:border-slate-200 hover:bg-slate-50"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                        <Building2 className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-900">{mod.label}</p>
                        <p className="truncate text-[11px] text-slate-400">
                          {mod.description || mod.name}
                        </p>
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" />
                  </button>
                ))}
              </div>
            </div>
          ) : view === 'credentials' ? (
            <form onSubmit={handleCreateConnection} className="space-y-4">
              <div className="flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setView('pick_module')}
                  className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Changer de banque
                </button>
                <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-800">
                  {selectedModule?.label}
                </span>
              </div>

              {/* Scope picker */}
              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-slate-700">
                  Que souhaitez-vous synchroniser avec Woob ?
                </label>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={() => setSyncScope('wealth_only')}
                    className={`rounded-xl border p-3 text-left transition ${
                      syncScope === 'wealth_only'
                        ? 'border-slate-900 bg-slate-900 text-white'
                        : 'border-slate-200 bg-white text-slate-800 hover:bg-slate-50'
                    }`}
                  >
                    <p className="text-xs font-semibold">PEA &amp; Placements uniquement</p>
                    <p
                      className={`mt-0.5 text-[11px] ${
                        syncScope === 'wealth_only' ? 'text-slate-300' : 'text-slate-500'
                      }`}
                    >
                      Idéal si votre compte courant est déjà relié via Enable Banking (évite les
                      doublons)
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={() => setSyncScope('all')}
                    className={`rounded-xl border p-3 text-left transition ${
                      syncScope === 'all'
                        ? 'border-slate-900 bg-slate-900 text-white'
                        : 'border-slate-200 bg-white text-slate-800 hover:bg-slate-50'
                    }`}
                  >
                    <p className="text-xs font-semibold">Tous les comptes + PEA</p>
                    <p
                      className={`mt-0.5 text-[11px] ${
                        syncScope === 'all' ? 'text-slate-300' : 'text-slate-500'
                      }`}
                    >
                      Comptes courants, opérations, Livrets A/LDDS, PEA, CTO et Assurance-Vie
                    </p>
                  </button>
                </div>
              </div>

              {loadingFields ? (
                <div className="flex items-center justify-center gap-2 py-8 text-xs text-slate-500">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Installation / chargement du module Woob « {selectedModule?.name} »…
                </div>
              ) : fieldError ? (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800">
                  {fieldError}
                </div>
              ) : (
                <div className="space-y-3">
                  {fields.map((field) => (
                    <div key={field.id}>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        {field.label}
                        {field.required && <span className="text-rose-500"> *</span>}
                      </label>
                      {field.choices && field.choices.length > 0 ? (
                        <select
                          required={field.required}
                          value={credValues[field.id] ?? ''}
                          onChange={(e) =>
                            setCredValues((prev) => ({ ...prev, [field.id]: e.target.value }))
                          }
                          className="h-9 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-900 focus:border-slate-400 focus:outline-none"
                        >
                          {field.choices.map((c) => (
                            <option key={c.value} value={c.value}>
                              {c.label}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <input
                          type={field.masked ? 'password' : 'text'}
                          required={field.required}
                          autoComplete="off"
                          value={credValues[field.id] ?? ''}
                          onChange={(e) =>
                            setCredValues((prev) => ({ ...prev, [field.id]: e.target.value }))
                          }
                          placeholder={field.description || field.label}
                          className="h-9 w-full rounded-xl border border-slate-200 px-3 text-sm text-slate-900 focus:border-slate-400 focus:outline-none"
                        />
                      )}
                    </div>
                  ))}

                  <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
                    <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                    <span>
                      Vos identifiants restent <strong>100 % sur votre ordinateur</strong>, chiffrés
                      en local dans SQLite (clé Fernet dans <code>.woob_secret.key</code>).
                    </span>
                  </div>

                  <button
                    type="submit"
                    disabled={submitting}
                    className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
                  >
                    {submitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Connexion à {selectedModule?.label}…
                      </>
                    ) : (
                      <>
                        <KeyRound className="h-4 w-4" />
                        Connecter et synchroniser
                      </>
                    )}
                  </button>
                </div>
              )}
            </form>
          ) : view === '2fa' && challenge ? (
            <form onSubmit={handleSubmit2FA} className="space-y-4">
              <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4">
                <div className="flex items-start gap-3">
                  <Smartphone className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                  <div>
                    <p className="text-sm font-semibold text-amber-950">
                      Authentification forte (2FA) — {challenge.bankLabel}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-amber-900">
                      {challenge.message}
                    </p>
                    {challenge.mediumLabel && (
                      <p className="mt-1 text-[11px] text-amber-700">
                        Canal : {challenge.mediumLabel}
                      </p>
                    )}
                  </div>
                </div>
              </div>

              {challenge.type === '2fa_otp' ? (
                <div className="space-y-3">
                  {challenge.fields.map((f) => (
                    <div key={f.id}>
                      <label className="mb-1 block text-xs font-medium text-slate-700">
                        {f.label}
                      </label>
                      <input
                        type={f.masked ? 'password' : 'text'}
                        required
                        autoFocus
                        value={otpAnswers[f.id] ?? ''}
                        onChange={(e) =>
                          setOtpAnswers((prev) => ({ ...prev, [f.id]: e.target.value }))
                        }
                        placeholder="Saisissez le code reçu…"
                        className="h-10 w-full rounded-xl border border-slate-300 px-3 text-sm tracking-widest text-slate-900 focus:border-slate-500 focus:outline-none"
                      />
                    </div>
                  ))}
                  <button
                    type="submit"
                    disabled={submitting}
                    className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
                  >
                    {submitting ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4" />
                    )}
                    {submitting ? 'Vérification en cours…' : 'Valider le code'}
                  </button>
                </div>
              ) : (
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-60"
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4" />
                  )}
                  {submitting
                    ? 'Récupération des comptes et du PEA…'
                    : "J'ai validé dans mon application bancaire"}
                </button>
              )}
            </form>
          ) : null}
        </div>
      </div>
    </div>
  );
}
