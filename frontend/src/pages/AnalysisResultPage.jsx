import { useEffect, useState } from 'react';
import { useLocation, Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ShieldCheck, AlertTriangle, FileText, RotateCcw, Search,
  ExternalLink, Globe, CheckCircle2, Info, Sparkles, BarChart3
} from 'lucide-react';
import {
  PieChart, Pie, Cell, BarChart, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer
} from 'recharts';
import { useTheme } from '../context/ThemeContext';

export default function AnalysisResultPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { isDark } = useTheme();

  const [predictionData, setPredictionData] = useState(() => {
    if (location.state?.latestPrediction) return location.state.latestPrediction;
    try {
      const saved =
        localStorage.getItem('truthlens_latest_prediction') ||
        sessionStorage.getItem('truthlens_latest_prediction');
      if (saved) return JSON.parse(saved);
    } catch (e) {
      // Ignore JSON parse errors
    }
    return null;
  });

  useEffect(() => {
    let data = location.state?.latestPrediction;
    if (!data) {
      try {
        const saved =
          localStorage.getItem('truthlens_latest_prediction') ||
          sessionStorage.getItem('truthlens_latest_prediction');
        if (saved) data = JSON.parse(saved);
      } catch (e) {
        data = null;
      }
    }
    if (data) {
      setPredictionData(data);
    }
  }, [location.state]);

  if (!predictionData) {
    return (
      <div className="bg-slate-50 dark:bg-[#000000] text-slate-900 dark:text-white pt-40 pb-24 min-h-screen flex items-center justify-center p-6">
        <div className="max-w-md w-full text-center space-y-6 p-8 rounded-3xl bg-white dark:bg-black/80 border border-gray-200 dark:border-white/10 shadow-xl">
          <div className="w-16 h-16 rounded-2xl bg-cyan-500/10 text-cyan-500 flex items-center justify-center mx-auto">
            <Search className="w-8 h-8" />
          </div>
          <div className="space-y-2">
            <h2 className="text-2xl font-black font-serif text-slate-900 dark:text-white">
              No Analysis Result Found
            </h2>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Please enter a news headline or article to check.
            </p>
          </div>
          <button
            onClick={() => navigate('/analyzer')}
            className="w-full py-3.5 rounded-xl bg-gradient-to-r from-cyan-500 via-purple-600 to-pink-500 text-white font-black text-xs uppercase tracking-wider shadow-lg flex items-center justify-center gap-2 cursor-pointer hover:scale-105 active:scale-95 transition-all"
          >
            <Search className="w-4 h-4" />
            <span>Go to News Analyzer</span>
          </button>
        </div>
      </div>
    );
  }

  const evidence = predictionData.evidence_verification || null;
  const he = evidence?.human_explanation || null;
  const rawVerdict =
    predictionData.final_verdict ||
    evidence?.final_verdict ||
    (predictionData.prediction === 'FAKE' ? 'MISLEADING NEWS' : 'UNVERIFIED');

  const finalVerdict =
    rawVerdict === 'CONTRADICTED CLAIM' || rawVerdict === 'FAKE NEWS'
      ? 'FAKE NEWS'
      : rawVerdict === 'POTENTIALLY MISLEADING' || rawVerdict === 'MISLEADING NEWS'
      ? 'MISLEADING NEWS'
      : rawVerdict === 'LIKELY CREDIBLE' || rawVerdict === 'REAL NEWS'
      ? 'REAL NEWS'
      : 'UNVERIFIED';

  const isFakeVerdict = finalVerdict === 'FAKE NEWS';
  const isMisleadingVerdict = finalVerdict === 'MISLEADING NEWS';
  const isRealVerdict = finalVerdict === 'REAL NEWS';

  const submittedHeadline = (predictionData.headline || '').trim();
  const submittedContent = (predictionData.content || '').trim();

  const handleAnalyzeAnother = () => {
    localStorage.removeItem('truthlens_latest_prediction');
    sessionStorage.removeItem('truthlens_latest_prediction');
    navigate('/analyzer');
  };

  // Fallback human-friendly texts if backend human_explanation isn't present
  const aiExplanationText =
    he?.summary ||
    (isFakeVerdict
      ? 'This claim is false. Available reliable news sources and public records contradict this statement.'
      : isMisleadingVerdict
      ? 'This claim looks misleading or unsubstantiated. No reliable news outlets confirm it.'
      : isRealVerdict
      ? 'This story appears to be genuine and is supported by independent news reporting.'
      : 'We could not verify this claim because no matching reports were found in reliable news sources.');

  const whatWeFoundText =
    he?.what_we_found ||
    'We checked recent news reports and public reference records for independent confirmation or contradiction.';

  const whatSourcesSayText = he?.what_sources_say || '';

  const finalAdviceText =
    he?.our_conclusion ||
    (isFakeVerdict || isMisleadingVerdict
      ? 'The claim appears to be misleading or false, so you should not share it as genuine news.'
      : isRealVerdict
      ? 'This news appears credible based on independent reporting, though reading the full original reports is always recommended.'
      : 'Wait for confirmation from trusted news organizations before treating this claim as fact.');

  const conflictingSources = evidence?.conflicting_sources || [];
  const matchingSources = evidence?.matching_sources || [];
  const relatedNews = evidence?.related_news || [];
  const cov = evidence?.evidence_coverage || null;

  const sourceBreakdownData = [
    { name: 'Supporting Sources', value: matchingSources.length, color: '#10b981' },
    { name: 'Contradicting Sources', value: conflictingSources.length, color: '#f43f5e' },
    { name: 'Related Coverage', value: relatedNews.length, color: '#06b6d4' },
  ].filter((d) => d.value > 0);

  const independenceChartData = cov
    ? [
        { category: 'Independent Supporting', count: cov.independent_supporting_count || 0 },
        { category: 'Independent Contradicting', count: cov.independent_conflicting_count || 0 },
        { category: 'Syndicated Copies', count: cov.syndicated_copies_count || 0 },
      ]
    : [];

  const chartTooltipStyle = {
    contentStyle: {
      backgroundColor: isDark ? '#090d16' : '#ffffff',
      borderColor: isDark ? 'rgba(255,255,255,0.15)' : '#e2e8f0',
      color: isDark ? '#ffffff' : '#0f172a',
      borderRadius: '12px',
      fontSize: '12px',
    },
    itemStyle: { color: isDark ? '#ffffff' : '#0f172a' },
  };

  return (
    <div className="bg-slate-50 dark:bg-[#000000] text-slate-900 dark:text-white pt-24 sm:pt-28 md:pt-36 pb-16 sm:pb-24 min-h-screen relative overflow-hidden transition-colors duration-300">
      {/* Ambient Background Glows */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute top-28 left-10 w-[260px] sm:w-[450px] h-[260px] sm:h-[450px] bg-cyan-500/10 rounded-full blur-[100px] sm:blur-[140px]" />
        <div className="absolute top-1/2 right-10 w-[260px] sm:w-[450px] h-[260px] sm:h-[450px] bg-purple-500/10 rounded-full blur-[100px] sm:blur-[140px]" />
      </div>

      <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10 space-y-6 sm:space-y-8">
        {/* Top Action Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-cyan-700 dark:text-cyan-300 text-[11px] font-black uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5" />
              <span>TruthLens Fact-Check Report</span>
            </div>
            <h1 className="text-2xl sm:text-4xl font-black tracking-tight text-slate-900 dark:text-white font-serif">
              Verification Result
            </h1>
          </div>

          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 sm:gap-3">
            <Link
              to="/"
              className="w-full sm:w-auto text-center px-5 py-2.5 rounded-xl bg-gray-100 hover:bg-gray-200 dark:bg-black/60 dark:hover:bg-white/10 border border-gray-300 dark:border-white/15 text-gray-700 dark:text-gray-300 hover:text-slate-900 dark:hover:text-white font-bold text-xs uppercase tracking-wider transition-all shadow-sm"
            >
              Home
            </Link>
            <button
              onClick={handleAnalyzeAnother}
              className="w-full sm:w-auto justify-center px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 via-purple-600 to-pink-500 hover:opacity-95 text-white font-black text-xs uppercase tracking-wider shadow-[0_0_20px_rgba(6,182,212,0.4)] flex items-center gap-2 transition-all cursor-pointer hover:scale-105 active:scale-95"
            >
              <RotateCcw className="w-4 h-4" />
              <span>Check Another Story</span>
            </button>
          </div>
        </div>

        {/* ================= 1. FINAL VERDICT & 2. AI EXPLANATION ================= */}
        <motion.div
          initial={{ opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.35 }}
          className={`p-5 sm:p-8 rounded-2xl sm:rounded-3xl border backdrop-blur-xl shadow-xl space-y-5 ${
            isFakeVerdict
              ? 'bg-gradient-to-br from-rose-50 via-white to-red-50 dark:from-[#1a050f]/95 dark:via-[#0c0207]/95 dark:to-black border-rose-300 dark:border-rose-500/40'
              : isMisleadingVerdict
              ? 'bg-gradient-to-br from-amber-50 via-white to-rose-50 dark:from-[#1a0f05]/95 dark:via-[#0c0702]/95 dark:to-black border-amber-300 dark:border-amber-500/40'
              : isRealVerdict
              ? 'bg-gradient-to-br from-cyan-50 via-white to-emerald-50 dark:from-[#02181d]/95 dark:via-[#010e11]/95 dark:to-black border-emerald-300 dark:border-emerald-500/40'
              : 'bg-gradient-to-br from-slate-100 via-white to-amber-50/40 dark:from-[#0a0f1a]/95 dark:via-[#060911]/95 dark:to-black border-slate-300 dark:border-slate-500/40'
          }`}
        >
          <div className="space-y-1.5">
            <div className="text-[11px] font-black uppercase tracking-widest text-gray-500 dark:text-gray-400">
              Final Verdict
            </div>
            {isFakeVerdict ? (
              <div className="inline-flex items-center gap-3 px-5 py-2.5 rounded-2xl bg-rose-500/10 dark:bg-rose-500/20 border-2 border-rose-500/50 shadow-sm">
                <AlertTriangle className="w-7 h-7 text-rose-600 dark:text-rose-400 stroke-[2.5]" />
                <span className="text-2xl sm:text-4xl font-black text-rose-600 dark:text-rose-300 tracking-wider font-serif">
                  FAKE NEWS
                </span>
              </div>
            ) : isMisleadingVerdict ? (
              <div className="inline-flex items-center gap-3 px-5 py-2.5 rounded-2xl bg-amber-500/10 dark:bg-amber-500/20 border-2 border-amber-500/50 shadow-sm">
                <AlertTriangle className="w-7 h-7 text-amber-600 dark:text-amber-400 stroke-[2.5]" />
                <span className="text-2xl sm:text-4xl font-black text-amber-600 dark:text-amber-300 tracking-wider font-serif">
                  MISLEADING NEWS
                </span>
              </div>
            ) : isRealVerdict ? (
              <div className="inline-flex items-center gap-3 px-5 py-2.5 rounded-2xl bg-emerald-500/10 dark:bg-emerald-500/20 border-2 border-emerald-500/50 shadow-sm">
                <ShieldCheck className="w-7 h-7 text-emerald-600 dark:text-emerald-400 stroke-[2.5]" />
                <span className="text-2xl sm:text-4xl font-black text-emerald-600 dark:text-emerald-300 tracking-wider font-serif">
                  REAL NEWS
                </span>
              </div>
            ) : (
              <div className="inline-flex items-center gap-3 px-5 py-2.5 rounded-2xl bg-slate-500/10 dark:bg-slate-500/20 border-2 border-slate-500/50 shadow-sm">
                <Search className="w-7 h-7 text-slate-600 dark:text-slate-300 stroke-[2.5]" />
                <span className="text-2xl sm:text-4xl font-black text-slate-700 dark:text-slate-200 tracking-wider font-serif">
                  UNVERIFIED
                </span>
              </div>
            )}
          </div>

          <div className="space-y-2 pt-1">
            <div className="text-xs font-black uppercase tracking-wider text-gray-600 dark:text-gray-400">
              AI Explanation
            </div>
            <p className="text-slate-800 dark:text-gray-100 text-sm sm:text-base lg:text-lg leading-relaxed font-medium">
              {aiExplanationText}
            </p>
            {he?.why_suspicious && !isRealVerdict && (
              <p className="text-slate-700 dark:text-gray-300 text-xs sm:text-sm leading-relaxed">
                {he.why_suspicious}
              </p>
            )}
          </div>
        </motion.div>

        {/* Submitted Headline / Story */}
        {(submittedHeadline || submittedContent) && (
          <div className="p-4 sm:p-6 rounded-2xl bg-white dark:bg-[#030611]/90 border border-gray-200 dark:border-white/10 shadow-sm space-y-3">
            <div className="flex items-center gap-2 text-xs font-black text-cyan-700 dark:text-cyan-300 uppercase tracking-wider">
              <FileText className="w-4 h-4" />
              <span>Claim Checked</span>
            </div>
            {submittedHeadline && (
              <h2 className="text-base sm:text-lg font-black text-slate-900 dark:text-white">
                {submittedHeadline}
              </h2>
            )}
            {submittedContent && (
              <p className="text-xs sm:text-sm text-slate-700 dark:text-gray-300 leading-relaxed whitespace-pre-wrap">
                {submittedContent}
              </p>
            )}
          </div>
        )}

        {/* ================= 3. WHAT WE FOUND ================= */}
        <div className="p-5 sm:p-7 rounded-2xl sm:rounded-3xl bg-white dark:bg-[#030611]/90 border border-gray-200 dark:border-white/10 shadow-sm space-y-3">
          <div className="flex items-center gap-2 text-xs font-black text-cyan-700 dark:text-cyan-300 uppercase tracking-wider">
            <Info className="w-4 h-4" />
            <span>What We Found</span>
          </div>
          <p className="text-sm text-slate-800 dark:text-gray-200 leading-relaxed">
            {whatWeFoundText}
          </p>
          {whatSourcesSayText && (
            <p className="text-xs sm:text-sm text-gray-600 dark:text-gray-400 leading-relaxed">
              {whatSourcesSayText}
            </p>
          )}
        </div>

        {/* ================= 4. EVIDENCE & SOURCES ================= */}
        <div className="p-5 sm:p-8 rounded-2xl sm:rounded-3xl bg-white dark:bg-[#030611]/90 border border-gray-200 dark:border-white/10 shadow-sm space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-black text-purple-700 dark:text-purple-300 uppercase tracking-wider">
              <Globe className="w-4 h-4" />
              <span>Evidence &amp; Sources</span>
            </div>
            {cov && (
              <div className="flex flex-wrap gap-3 text-[11px] font-semibold text-gray-600 dark:text-gray-400">
                <span>Sources Checked: <strong className="text-slate-900 dark:text-white">{evidence?.sources_checked_count || 0}</strong></span>
                <span>Independent Supporting: <strong className="text-emerald-600 dark:text-emerald-400">{cov.independent_supporting_count}</strong></span>
                <span>Independent Contradicting: <strong className="text-rose-600 dark:text-rose-400">{cov.independent_conflicting_count}</strong></span>
                {cov.syndicated_copies_count > 0 && (
                  <span>Syndicated Copies: <strong className="text-amber-600 dark:text-amber-400">{cov.syndicated_copies_count}</strong></span>
                )}
              </div>
            )}
          </div>

          {conflictingSources.length > 0 && (
            <div className="space-y-3">
              <div className="text-xs font-black text-rose-600 dark:text-rose-400 uppercase tracking-wider">
                Sources That Contradict This Claim ({conflictingSources.length})
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {conflictingSources.map((src, i) => (
                  <div
                    key={i}
                    className="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/25 border border-rose-200 dark:border-rose-500/30 flex flex-col justify-between gap-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-black uppercase bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30">
                        Contradicts Claim
                      </span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                        src.is_syndicated
                          ? 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30'
                          : 'bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border-cyan-500/30'
                      }`}>
                        {src.is_syndicated ? `Syndicated (${src.syndicated_from || 'Wire'})` : 'Independent Source'}
                      </span>
                    </div>
                    <div className="text-xs font-bold text-slate-900 dark:text-white leading-snug">
                      {src.title}
                    </div>
                    <div className="text-[11px] text-rose-800 dark:text-rose-200/90 leading-relaxed">
                      {src.evidence_summary || src.reason}
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-gray-500 dark:text-gray-400 pt-1 border-t border-rose-200/60 dark:border-rose-500/20">
                      <span className="font-semibold truncate max-w-[190px]">
                        {src.source_name}{src.published_at ? ` • ${new Date(src.published_at).toLocaleDateString()}` : ''}
                      </span>
                      {src.url && (
                        <a
                          href={src.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400 font-bold hover:underline flex-shrink-0"
                        >
                          Read Article <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {matchingSources.length > 0 && (
            <div className="space-y-3">
              <div className="text-xs font-black text-emerald-600 dark:text-emerald-400 uppercase tracking-wider">
                Sources That Support This Claim ({matchingSources.length})
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {matchingSources.map((src, i) => (
                  <div
                    key={i}
                    className="p-4 rounded-xl bg-emerald-50/60 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-500/30 flex flex-col justify-between gap-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-black uppercase bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                        Supports Claim
                      </span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                        src.is_syndicated
                          ? 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/30'
                          : 'bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border-cyan-500/30'
                      }`}>
                        {src.is_syndicated ? `Syndicated (${src.syndicated_from || 'Wire'})` : 'Independent Source'}
                      </span>
                    </div>
                    <div className="text-xs font-bold text-slate-900 dark:text-white leading-snug">
                      {src.title}
                    </div>
                    {src.evidence_summary && (
                      <div className="text-[11px] text-emerald-800 dark:text-emerald-200/90 leading-relaxed">
                        {src.evidence_summary}
                      </div>
                    )}
                    <div className="flex items-center justify-between text-[11px] text-gray-500 dark:text-gray-400 pt-1 border-t border-emerald-200/60 dark:border-emerald-500/20">
                      <span className="font-semibold truncate max-w-[190px]">
                        {src.source_name}{src.published_at ? ` • ${new Date(src.published_at).toLocaleDateString()}` : ''}
                      </span>
                      {src.url && (
                        <a
                          href={src.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-bold hover:underline flex-shrink-0"
                        >
                          Read Article <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {conflictingSources.length === 0 && matchingSources.length === 0 && (
            <div className="p-4 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs sm:text-sm text-slate-700 dark:text-slate-300">
              No reliable news articles were found that directly confirm or contradict this claim.
            </div>
          )}

          {relatedNews.length > 0 && (
            <div className="space-y-2.5 pt-1">
              <div className="text-xs font-black text-cyan-700 dark:text-cyan-400 uppercase tracking-wider">
                Related Recent Coverage
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {relatedNews.slice(0, 4).map((src, i) => (
                  <a
                    key={i}
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="p-3 rounded-xl bg-gray-50 dark:bg-black/60 border border-gray-200 dark:border-white/10 hover:border-cyan-500/40 transition-all flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-900 dark:text-white truncate">{src.title}</div>
                      <div className="text-[10px] text-gray-500 dark:text-gray-400">
                        {src.source_name}{src.published_at ? ` • ${new Date(src.published_at).toLocaleDateString()}` : ''}
                      </div>
                    </div>
                    <ExternalLink className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400 flex-shrink-0" />
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* ================= 4B. EVIDENCE VISUAL GRAPHS ================= */}
        {(sourceBreakdownData.length > 0 || independenceChartData.length > 0) && (
          <div className="p-5 sm:p-8 rounded-2xl sm:rounded-3xl bg-white dark:bg-[#030611]/90 border border-gray-200 dark:border-white/10 shadow-sm space-y-5">
            <div className="flex items-center gap-2 text-xs font-black text-cyan-700 dark:text-cyan-300 uppercase tracking-wider">
              <BarChart3 className="w-4 h-4" />
              <span>Evidence &amp; Source Overview</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="p-4 rounded-2xl bg-gray-50 dark:bg-black/60 border border-gray-200 dark:border-white/10 space-y-2">
                <div className="text-xs font-bold text-slate-800 dark:text-gray-200">
                  Source Findings Breakdown
                </div>
                <div style={{ width: '100%', height: 230 }}>
                  {sourceBreakdownData.length > 0 ? (
                    <ResponsiveContainer width="100%" height={230}>
                      <PieChart>
                        <Pie
                          data={sourceBreakdownData}
                          cx="50%"
                          cy="50%"
                          innerRadius={50}
                          outerRadius={78}
                          paddingAngle={4}
                          dataKey="value"
                        >
                          {sourceBreakdownData.map((entry, idx) => (
                            <Cell key={`ev-cell-${idx}`} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip {...chartTooltipStyle} />
                        <Legend />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="w-full h-full flex items-center justify-center text-xs text-gray-500">
                      No matching or contradicting sources found
                    </div>
                  )}
                </div>
              </div>

              <div className="p-4 rounded-2xl bg-gray-50 dark:bg-black/60 border border-gray-200 dark:border-white/10 space-y-2">
                <div className="text-xs font-bold text-slate-800 dark:text-gray-200">
                  Independent vs. Syndicated Reports
                </div>
                <div style={{ width: '100%', height: 230 }}>
                  <ResponsiveContainer width="100%" height={230}>
                    <BarChart data={independenceChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#222' : '#e2e8f0'} />
                      <XAxis dataKey="category" stroke={isDark ? '#9ca3af' : '#64748b'} fontSize={10} interval={0} />
                      <YAxis stroke={isDark ? '#9ca3af' : '#64748b'} fontSize={10} allowDecimals={false} />
                      <Tooltip {...chartTooltipStyle} />
                      <Bar dataKey="count" name="Articles" fill="#8b5cf6" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ================= 5. FINAL ADVICE ================= */}
        <div className={`p-5 sm:p-7 rounded-2xl sm:rounded-3xl border shadow-sm space-y-2 ${
          isFakeVerdict
            ? 'bg-rose-50/70 dark:bg-rose-950/20 border-rose-200 dark:border-rose-500/30'
            : isMisleadingVerdict
            ? 'bg-amber-50/70 dark:bg-amber-950/20 border-amber-200 dark:border-amber-500/30'
            : isRealVerdict
            ? 'bg-emerald-50/70 dark:bg-emerald-950/20 border-emerald-200 dark:border-emerald-500/30'
            : 'bg-white dark:bg-[#030611]/90 border-gray-200 dark:border-white/10'
        }`}>
          <div className="flex items-center gap-2 text-xs font-black text-slate-800 dark:text-white uppercase tracking-wider">
            <CheckCircle2 className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <span>Final Advice</span>
          </div>
          <p className="text-sm sm:text-base text-slate-800 dark:text-gray-100 leading-relaxed font-medium">
            {finalAdviceText}
          </p>
        </div>
      </div>
    </div>
  );
}
