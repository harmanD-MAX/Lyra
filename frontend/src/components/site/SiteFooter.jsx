import React from 'react';
import LyraLogo from '../LyraLogo';

/**
 * Site-wide footer for the landing, pricing and legal pages. Every link goes somewhere real:
 * a landing section, a page (pricing / terms / privacy) or the studio.
 */
export default function SiteFooter({ onSection, onPage, onStudio }) {
  const cols = [
    {
      title: 'Product',
      links: [
        ['Open Studio', () => onStudio?.()],
        ['Pricing', () => onPage?.('pricing')],
        ['Vocal Take', () => onSection?.('myvoice')],
        ['Reel Studio', () => onSection?.('reels')],
        ['Singing engines', () => onSection?.('engines')],
      ],
    },
    {
      title: 'Learn',
      links: [
        ['How to use', () => onSection?.('guide')],
        ['Output quality', () => onSection?.('benchmarks')],
        ['Under the hood', () => onSection?.('features')],
        ['Voices', () => onSection?.('models')],
        ['FAQ', () => onSection?.('faq')],
      ],
    },
    {
      title: 'Legal',
      links: [
        ['Terms & Conditions', () => onPage?.('terms')],
        ['Privacy Policy', () => onPage?.('privacy')],
        ['Acceptable use', () => onPage?.('terms', 'use')],
        ['Artist voices', () => onPage?.('terms', 'voices')],
      ],
    },
  ];
  const year = new Date().getFullYear();

  return (
    <footer className="relative mt-auto overflow-hidden">
      <div className="h-px bg-gradient-to-r from-transparent via-[#635bff]/40 to-transparent" />
      <div className="absolute -top-40 left-1/2 -translate-x-1/2 w-[900px] h-[320px] rounded-full bg-gradient-to-r from-[#635bff]/10 via-[#e5468f]/10 to-[#ff8a4c]/10 blur-3xl pointer-events-none" />

      <div className="relative max-w-6xl mx-auto px-6 pt-16 pb-10">
        <div className="grid gap-12 lg:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div>
            <button type="button" onClick={() => onSection?.('hero')} className="flex items-center gap-3 cursor-pointer group">
              <LyraLogo />
              <span className="text-lg font-bold uppercase tracking-[0.22em] text-white group-hover:text-[#635bff] transition-colors" style={{ fontFamily: 'var(--font-display)' }}>Lyra</span>
            </button>
            <p className="mt-4 max-w-xs text-sm text-white/60 leading-relaxed">
              The AI vocal studio for Hindi songs. Tune your take, sing it as a legend or in your own trained voice, and share it as a reel.
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              {['RVC v2', 'Seed-VC', 'Runs on your GPU'].map((t) => (
                <span key={t} className="h-7 px-3 inline-flex items-center rounded-full bg-[#ffffff]/80 border border-[#0a2540]/[0.06] text-[11px] font-medium text-white/70">{t}</span>
              ))}
            </div>
          </div>

          {cols.map((c) => (
            <div key={c.title}>
              <h3 className="text-xs font-semibold uppercase tracking-[0.16em] text-white/45">{c.title}</h3>
              <ul className="mt-4 space-y-2.5">
                {c.links.map(([label, go]) => (
                  <li key={label}>
                    <button type="button" onClick={go} className="text-sm font-medium text-white/75 hover:text-[#635bff] transition-colors cursor-pointer">
                      {label}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-14 pt-6 border-t border-[#0a2540]/[0.08] flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between text-xs text-white/50">
          <span>© {year} Lyra. All rights reserved.</span>
          <span>Covers in real artists' voices are for personal, non-commercial use only.</span>
          <div className="flex gap-4">
            <button type="button" onClick={() => onPage?.('terms')} className="hover:text-[#635bff] cursor-pointer">Terms</button>
            <button type="button" onClick={() => onPage?.('privacy')} className="hover:text-[#635bff] cursor-pointer">Privacy</button>
            <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} className="hover:text-[#635bff] cursor-pointer">Back to top ↑</button>
          </div>
        </div>
      </div>
    </footer>
  );
}
