import { motion } from 'framer-motion';

export default function StatusCard({ title, status, subtitle }) {
  const getStatusColor = () => {
    switch (status) {
      case 'online': return 'bg-green-500';
      case 'offline': return 'bg-red-500';
      case 'loading': return 'bg-yellow-500';
      default: return 'bg-gray-500';
    }
  };

  const getStatusText = () => {
    switch (status) {
      case 'online':
      case 'operational': return 'text-emerald-600 dark:text-green-400';
      case 'degraded': return 'text-amber-600 dark:text-amber-400';
      case 'offline': return 'text-rose-600 dark:text-red-400';
      case 'loading': return 'text-yellow-600 dark:text-yellow-400';
      default: return 'text-gray-500 dark:text-gray-400';
    }
  };

  return (
    <motion.div 
      whileHover={{ scale: 1.02 }}
      className="bg-white dark:bg-[#0a0e1a]/80 p-4 rounded-xl border border-gray-200 dark:border-gray-800 hover:border-cyan-500/40 dark:hover:border-electric-blue/30 transition-all flex items-center justify-between shadow-sm dark:shadow-none"
    >
      <div>
        <h3 className="text-slate-800 dark:text-gray-300 font-medium text-sm">{title}</h3>
        {subtitle && <p className="text-gray-500 text-xs mt-1">{subtitle}</p>}
      </div>
      <div className="flex items-center gap-2">
        <span className={`text-xs font-bold uppercase tracking-wider ${getStatusText()}`}>
          {status}
        </span>
        <div className={`w-2.5 h-2.5 rounded-full ${getStatusColor()} ${status === 'online' || status === 'loading' ? 'animate-pulse' : ''}`} />
      </div>
    </motion.div>
  );
}
