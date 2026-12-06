import { useState } from 'react';
import { Shield, RefreshCw, Database, Cpu, RotateCcw, PlusCircle, AlertTriangle, CheckCircle2, Lock } from 'lucide-react';
import { useApi } from '../hooks/useApi';

export default function AdminPage() {
  const { fetchAdminOverview, triggerAdminRefresh, addAdminSample, rollbackAdminModel } = useApi();
  const [adminKey, setAdminKey] = useState('');
  const [overview, setOverview] = useState(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [errMsg, setErrMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const [sampleTitle, setSampleTitle] = useState('');
  const [sampleText, setSampleText] = useState('');
  const [sampleLabel, setSampleLabel] = useState('0');
  const [sampleSource, setSampleSource] = useState('');

  const loadOverview = async (e) => {
    if (e) e.preventDefault();
    if (!adminKey.trim()) {
      setErrMsg('Please enter the Admin Key.');
      return;
    }
    setBusy(true);
    setErrMsg('');
    setStatusMsg('');
    const res = await fetchAdminOverview(adminKey.trim());
    if (res.data) {
      setOverview(res.data);
    } else {
      setErrMsg(res.error || 'Authentication failed.');
      setOverview(null);
    }
    setBusy(false);
  };

  const handleRefreshNews = async () => {
    setBusy(true);
    setErrMsg('');
    setStatusMsg('');
    const res = await triggerAdminRefresh(adminKey.trim());
    if (res.data) {
      setStatusMsg(`News refreshed: ${res.data.fetched} fetched, ${res.data.inserted} inserted, ${res.data.duplicates_skipped} duplicates skipped.`);
      await loadOverview();
    } else {
      setErrMsg(res.error || 'Refresh failed.');
    }
    setBusy(false);
  };

  const handleAddSample = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrMsg('');
    setStatusMsg('');
    const res = await addAdminSample(adminKey.trim(), {
      title: sampleTitle,
      text: sampleText,
      label: Number(sampleLabel),
      source_dataset: sampleSource,
    });
    if (res.data) {
      setStatusMsg(`Added verified sample #${res.data.id} (${res.data.label}) from ${res.data.source_dataset}.`);
      setSampleTitle('');
      setSampleText('');
      setSampleSource('');
      await loadOverview();
    } else {
      setErrMsg(res.error || 'Failed to add training sample.');
    }
    setBusy(false);
  };

  const handleRollback = async () => {
    setBusy(true);
    setErrMsg('');
    setStatusMsg('');
    const res = await rollbackAdminModel(adminKey.trim());
    if (res.data) {
      setStatusMsg(`Rolled back active model to previous snapshot (${res.data.model_name}).`);
      await loadOverview();
    } else {
      setErrMsg(res.error || 'Rollback failed.');
    }
    setBusy(false);
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-[#000000] text-slate-900 dark:text-white pt-28 md:pt-36 pb-20 px-4 sm:px-6 lg:px-8 transition-colors duration-300">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center gap-2.5">
          <Shield className="w-6 h-6 text-cyan-600 dark:text-cyan-400" />
          <h1 className="text-2xl sm:text-3xl font-black">TruthLens Data & Model Management</h1>
        </div>

        <form onSubmit={loadOverview} className="p-5 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-grow">
            <Lock className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="password"
              value={adminKey}
              onChange={(e) => setAdminKey(e.target.value)}
              placeholder="Enter ADMIN_RETRAIN_KEY..."
              className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-gray-50 dark:bg-black/60 border border-gray-300 dark:border-white/10 text-sm text-slate-900 dark:text-white outline-none focus:border-cyan-500"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-5 py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
          >
            {busy ? 'Loading...' : 'Unlock Console'}
          </button>
        </form>

        {errMsg && (
          <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-300 dark:border-rose-500/40 text-rose-700 dark:text-rose-300 text-xs font-bold flex items-center gap-2">
            <AlertTriangle className="w-4 h-4" />
            <span>{errMsg}</span>
          </div>
        )}
        {statusMsg && (
          <div className="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-500/40 text-emerald-700 dark:text-emerald-300 text-xs font-bold flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            <span>{statusMsg}</span>
          </div>
        )}

        {overview && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="p-4 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10">
                <div className="text-[11px] uppercase font-bold text-gray-500">Collected News</div>
                <div className="text-2xl font-black mt-1">{overview.total_news_articles}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10">
                <div className="text-[11px] uppercase font-bold text-gray-500">Verified Training Samples</div>
                <div className="text-2xl font-black mt-1">{overview.verified_training_samples}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10">
                <div className="text-[11px] uppercase font-bold text-gray-500">Dataset / Model Version</div>
                <div className="text-lg font-black mt-1">v{overview.model_version?.version || '1.0'}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10">
                <div className="text-[11px] uppercase font-bold text-gray-500">Latest Update</div>
                <div className="text-xs font-mono font-bold mt-2">{overview.latest_data_update ? new Date(overview.latest_data_update).toLocaleString() : 'Never'}</div>
              </div>
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                onClick={handleRefreshNews}
                disabled={busy}
                className="px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold uppercase tracking-wider flex items-center gap-2 cursor-pointer"
              >
                <RefreshCw className="w-4 h-4" />
                <span>Manual News Refresh</span>
              </button>
              {overview.rollback_available && (
                <button
                  onClick={handleRollback}
                  disabled={busy}
                  className="px-4 py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-bold uppercase tracking-wider flex items-center gap-2 cursor-pointer"
                >
                  <RotateCcw className="w-4 h-4" />
                  <span>Rollback Previous Model</span>
                </button>
              )}
            </div>

            <div className="p-5 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10 space-y-3">
              <div className="text-xs font-black uppercase tracking-wider flex items-center gap-2">
                <Cpu className="w-4 h-4 text-cyan-500" />
                <span>Model Evaluation Summary</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-gray-200 dark:border-white/10 text-gray-500 uppercase">
                      <th className="py-2 pr-4">Model</th>
                      <th className="py-2 pr-4">Accuracy</th>
                      <th className="py-2 pr-4">Precision</th>
                      <th className="py-2 pr-4">Recall</th>
                      <th className="py-2 pr-4">F1</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(overview.model_evaluation || {}).map(([name, m]) => (
                      <tr key={name} className="border-b border-gray-100 dark:border-white/5">
                        <td className="py-2 pr-4 font-bold">{name}</td>
                        <td className="py-2 pr-4 font-mono">{(m.accuracy * 100).toFixed(1)}%</td>
                        <td className="py-2 pr-4 font-mono">{(m.precision * 100).toFixed(1)}%</td>
                        <td className="py-2 pr-4 font-mono">{(m.recall * 100).toFixed(1)}%</td>
                        <td className="py-2 pr-4 font-mono">{(m.f1 * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <form onSubmit={handleAddSample} className="p-5 rounded-2xl bg-white dark:bg-[#05070f] border border-gray-200 dark:border-white/10 space-y-3">
              <div className="text-xs font-black uppercase tracking-wider flex items-center gap-2">
                <PlusCircle className="w-4 h-4 text-purple-500" />
                <span>Add Verified Labelled Training Sample</span>
              </div>
              <input
                type="text"
                required
                value={sampleTitle}
                onChange={(e) => setSampleTitle(e.target.value)}
                placeholder="Verified headline..."
                className="w-full px-3.5 py-2 rounded-xl bg-gray-50 dark:bg-black/60 border border-gray-300 dark:border-white/10 text-xs"
              />
              <textarea
                rows={3}
                required
                value={sampleText}
                onChange={(e) => setSampleText(e.target.value)}
                placeholder="Verified article text (min 20 chars)..."
                className="w-full px-3.5 py-2 rounded-xl bg-gray-50 dark:bg-black/60 border border-gray-300 dark:border-white/10 text-xs"
              />
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <select
                  value={sampleLabel}
                  onChange={(e) => setSampleLabel(e.target.value)}
                  className="px-3.5 py-2 rounded-xl bg-gray-50 dark:bg-black/60 border border-gray-300 dark:border-white/10 text-xs"
                >
                  <option value="0">0 — Verified REAL</option>
                  <option value="1">1 — Verified FAKE</option>
                </select>
                <input
                  type="text"
                  required
                  value={sampleSource}
                  onChange={(e) => setSampleSource(e.target.value)}
                  placeholder="Source provenance (e.g., Reuters FactCheck)"
                  className="px-3.5 py-2 rounded-xl bg-gray-50 dark:bg-black/60 border border-gray-300 dark:border-white/10 text-xs"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold uppercase tracking-wider cursor-pointer"
              >
                Add Verified Sample
              </button>
            </form>

            {overview.failed_update_logs?.length > 0 && (
              <div className="p-5 rounded-2xl bg-white dark:bg-[#05070f] border border-rose-300 dark:border-rose-500/30 space-y-2">
                <div className="text-xs font-black text-rose-600 dark:text-rose-400 uppercase tracking-wider flex items-center gap-2">
                  <Database className="w-4 h-4" />
                  <span>Failed Update Logs</span>
                </div>
                {overview.failed_update_logs.map((l) => (
                  <div key={l.id} className="text-xs text-gray-600 dark:text-gray-400">
                    [{l.created_at}] <strong>{l.source}</strong>: {l.error_message}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
