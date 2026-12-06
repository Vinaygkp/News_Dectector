import { useState, useEffect, useCallback } from 'react';
import { NavLink, Link } from 'react-router-dom';
import { Activity, RefreshCw } from 'lucide-react';
import { useApi } from '../hooks/useApi';

export default function Footer() {
  const { fetchHealth } = useApi();
  const [apiStatus, setApiStatus] = useState({
    status: 'Checking',
    responseTimeMs: null,
    lastChecked: null,
    details: null,
  });
  const [checking, setChecking] = useState(false);

  const checkApiHealth = useCallback(async () => {
    setChecking(true);
    const start = performance.now();
    const res = await fetchHealth();
    const elapsed = Math.round(performance.now() - start);
    const now = new Date();

    if (res?.data) {
      const isOk = res.data.status === 'ok';
      setApiStatus({
        status: isOk ? 'Operational' : 'Degraded',
        responseTimeMs: elapsed,
        lastChecked: now,
        details: {
          model: res.data.model === 'ok',
          database: res.data.database === 'ok',
        },
      });
    } else {
      setApiStatus({
        status: 'Offline',
        responseTimeMs: null,
        lastChecked: now,
        details: null,
      });
    }
    setChecking(false);
  }, [fetchHealth]);

  useEffect(() => {
    checkApiHealth();
    const interval = setInterval(checkApiHealth, 60000);
    return () => clearInterval(interval);
  }, [checkApiHealth]);

  const statusBadgeStyle =
    apiStatus.status === 'Operational'
      ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
      : apiStatus.status === 'Degraded'
      ? 'bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/30'
      : apiStatus.status === 'Offline'
      ? 'bg-rose-500/10 text-rose-700 dark:text-rose-400 border-rose-500/30'
      : 'bg-gray-500/10 text-gray-600 dark:text-gray-400 border-gray-500/30';

  const statusDotColor =
    apiStatus.status === 'Operational'
      ? 'bg-emerald-500'
      : apiStatus.status === 'Degraded'
      ? 'bg-amber-500'
      : apiStatus.status === 'Offline'
      ? 'bg-rose-500'
      : 'bg-gray-400';

  return (
    <footer className="bg-white dark:bg-[#000000] border-t border-gray-200 dark:border-white/10 py-6 mt-auto relative z-20 transition-colors duration-300">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-4">
        
        {/* Logo + Publication Tagline + Links */}
        <div className="flex flex-col md:flex-row items-center justify-between gap-6">
          {/* Logo & Description */}
          <div className="flex flex-col md:flex-row items-center gap-4 text-center md:text-left">
            <Link to="/" className="flex items-center gap-3 group">
              <div className="w-8 h-8 rounded-lg bg-red-600 flex items-center justify-center text-white font-serif font-black text-xl shadow-sm group-hover:scale-105 transition-transform">
                T
              </div>
              <div className="flex flex-col text-left">
                <span className="font-serif font-black text-lg tracking-wider text-gray-900 dark:text-white leading-none">
                  TRUTHLENS
                </span>
                <span className="text-[9px] font-bold text-gray-500 dark:text-gray-400 tracking-[0.2em] uppercase">
                  NEWSPAPER & AI DESK
                </span>
              </div>
            </Link>
            <span className="hidden md:inline text-gray-300 dark:text-gray-700">|</span>
            <p className="text-xs text-gray-600 dark:text-gray-400 max-w-md">
              Independent news intelligence, real-time reporting, and ML credibility verification.
            </p>
          </div>

          {/* Navigation Links */}
          <div className="flex flex-wrap justify-center items-center gap-6 text-xs font-semibold text-gray-600 dark:text-gray-400">
            <NavLink to="/" end className="hover:text-red-600 dark:hover:text-red-400 transition-colors">
              Home
            </NavLink>
            <NavLink to="/analyzer" className="hover:text-red-600 dark:hover:text-red-400 transition-colors font-bold text-gray-900 dark:text-gray-200">
              News Analysis
            </NavLink>
          </div>
        </div>

        {/* Live API Health Status Strip */}
        <div className="pt-3 border-t border-gray-100 dark:border-white/5 flex flex-wrap items-center justify-between gap-3 text-[11px] text-gray-600 dark:text-gray-400">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex items-center gap-1.5 font-semibold text-gray-700 dark:text-gray-300">
              <Activity className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" />
              TruthLens Backend API
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border font-bold ${statusBadgeStyle}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${statusDotColor} ${apiStatus.status === 'Operational' ? 'animate-pulse' : ''}`} />
              {apiStatus.status}
            </span>
            {apiStatus.responseTimeMs !== null && (
              <span className="font-mono text-gray-500 dark:text-gray-400">
                Response: {apiStatus.responseTimeMs} ms
              </span>
            )}
            {apiStatus.details && (
              <span className="hidden sm:inline text-gray-500 dark:text-gray-500">
                (ML: {apiStatus.details.model ? 'OK' : 'Missing'} &bull; DB: {apiStatus.details.database ? 'OK' : 'Degraded'})
              </span>
            )}
          </div>

          <div className="flex items-center gap-3">
            <span>
              Last Checked: {apiStatus.lastChecked ? apiStatus.lastChecked.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '--'}
            </span>
            <button
              type="button"
              onClick={checkApiHealth}
              disabled={checking}
              aria-label="Recheck API status"
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-gray-100 dark:bg-white/5 hover:bg-gray-200 dark:hover:bg-white/10 border border-gray-200 dark:border-white/10 text-gray-700 dark:text-gray-300 font-semibold transition-colors cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3 h-3 ${checking ? 'animate-spin' : ''}`} />
              <span>Recheck</span>
            </button>
          </div>
        </div>

      </div>
    </footer>
  );
}

