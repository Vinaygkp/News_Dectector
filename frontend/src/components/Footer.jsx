import { useState, useEffect } from 'react';
import { NavLink, Link } from 'react-router-dom';
import { Clock, Sparkles } from 'lucide-react';

export default function Footer() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const formattedTime = now.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
  const formattedDate = now.toLocaleDateString([], {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });

  return (
    <footer className="bg-white dark:bg-[#000000] border-t border-gray-200 dark:border-white/10 py-6 mt-auto relative z-20 transition-colors duration-300">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-4">
        
        {/* Logo */}
        <div className="flex flex-col md:flex-row items-center justify-between gap-6">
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

        {/* Footer Credit & Live Time */}
        <div className="pt-4 border-t border-gray-100 dark:border-white/5 flex flex-col sm:flex-row items-center justify-between gap-3">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-gray-100/80 dark:bg-white/[0.04] border border-gray-200 dark:border-white/10 shadow-sm">
            <Sparkles className="w-3.5 h-3.5 text-red-600 dark:text-red-400" />
            <span className="text-[11px] font-medium tracking-wide text-gray-600 dark:text-gray-400">
              Crafted &amp; Engineered by
            </span>
            <a
              href="https://portfolio-hazel-five-31.vercel.app/"
              target="_blank"
              rel="noopener noreferrer"
              title="Visit Vinay's Portfolio"
              className="font-serif font-black text-sm tracking-wider bg-clip-text text-transparent bg-gradient-to-r from-red-600 via-rose-500 to-amber-500 dark:from-cyan-400 dark:via-purple-400 dark:to-pink-400 hover:underline decoration-red-500 dark:decoration-cyan-400 underline-offset-4 transition-transform hover:scale-105 cursor-pointer"
            >
              Vinay
            </a>
          </div>

          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-gray-50 dark:bg-white/[0.03] border border-gray-200/80 dark:border-white/10 font-mono text-[11px] font-semibold text-gray-600 dark:text-gray-400">
            <Clock className="w-3.5 h-3.5 text-red-600 dark:text-red-400" />
            <span>{formattedDate} &bull; {formattedTime}</span>
          </span>
        </div>

      </div>
    </footer>
  );
}
