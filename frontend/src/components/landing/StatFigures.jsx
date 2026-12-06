import React, { useEffect, useRef, useState } from 'react';

/**
 * The landing page's "what it changes" figures: one big number, a few words and one picture each.
 * Every figure animates once when it scrolls into view.
 */
const V = '#635bff';
const P = '#e5468f';
const T = '#00a99a';
const O = '#ff8a4c';
const GREY = 'rgba(10,37,64,0.18)';

function useSeen() {
  const ref = useRef(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { setSeen(true); return undefined; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } }, { threshold: 0.35 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, seen];
}

const curve = (x0, x1, y, amp, freq, envFn, step = 3) => {
  let d = '';
  for (let x = x0; x <= x1; x += step) {
    const u = (x - x0) / (x1 - x0);
    d += `${x === x0 ? 'M' : 'L'}${x},${(y + Math.sin(u * Math.PI * 2 * freq) * amp * envFn(u)).toFixed(1)} `;
  }
  return d;
};

/** Loudness: flat in the voice model, shaped (soft → loud) with Lyra. */
function SoftFigure({ seen }) {
  const shape = (u) => 0.18 + 0.82 * Math.max(0, Math.sin(Math.PI * Math.max(0, u - 0.35) / 0.65)) ** 1.2;
  return (
    <svg viewBox="0 0 220 110" className="w-full h-auto">
      <path d={curve(10, 210, 32, 12, 14, () => 0.9)} fill="none" stroke={GREY} strokeWidth="1.6" />
      <path d={curve(10, 210, 78, 22, 14, shape)} fill="none" stroke="url(#sf-g)" strokeWidth="2"
        strokeDasharray="900" strokeDashoffset={seen ? 0 : 900} style={{ transition: 'stroke-dashoffset 1.6s cubic-bezier(.2,.7,.2,1)' }} />
      <defs><linearGradient id="sf-g" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="1" stopColor={P} /></linearGradient></defs>
      <text x="10" y="12" fontSize="9" fill="rgba(10,37,64,0.4)" fontFamily="JetBrains Mono">model alone</text>
      <text x="10" y="106" fontSize="9" fill={V} fontFamily="JetBrains Mono">Lyra · soft → loud</text>
    </svg>
  );
}

/** Tuning needle: 30 cents off → 3 cents. */
function TapeFigure({ seen }) {
  const angle = (c) => (c / 50) * 80;          // ±50 cents → ±80°
  return (
    <svg viewBox="0 0 220 110" className="w-full h-auto">
      <path d="M 40 96 A 70 70 0 0 1 180 96" fill="none" stroke={GREY} strokeWidth="8" strokeLinecap="round" />
      <path d="M 104 27 A 70 70 0 0 1 116 27" fill="none" stroke={T} strokeWidth="8" strokeLinecap="round" />
      <g transform="translate(110 96)">
        <line x1="0" y1="0" x2="0" y2="-62" stroke={O} strokeWidth="3" strokeLinecap="round"
          style={{ transform: `rotate(${angle(seen ? 3 : 30)}deg)`, transition: 'transform 1.8s cubic-bezier(.3,1.4,.4,1) .2s' }} />
        <circle r="6" fill={O} />
      </g>
      <text x="40" y="108" fontSize="9" fill="rgba(10,37,64,0.4)" fontFamily="JetBrains Mono" textAnchor="middle">flat</text>
      <text x="180" y="108" fontSize="9" fill="rgba(10,37,64,0.4)" fontFamily="JetBrains Mono" textAnchor="middle">sharp</text>
    </svg>
  );
}

/** A held note: straight after plain cleanup, with its vibrato in Lyra. */
function VibratoFigure({ seen }) {
  const note = (amp) => {
    let d = 'M10 60 L40 60 ';
    for (let x = 40; x <= 210; x += 2) d += `L${x},${(60 + Math.sin((x - 40) / 7) * amp * Math.min(1, (x - 40) / 40)).toFixed(1)} `;
    return d;
  };
  return (
    <svg viewBox="0 0 220 110" className="w-full h-auto">
      <path d="M10 60 L210 60" fill="none" stroke={GREY} strokeWidth="1.6" strokeDasharray="3 4" />
      <path d={note(10)} fill="none" stroke={V} strokeWidth="2.6" strokeLinecap="round"
        strokeDasharray="700" strokeDashoffset={seen ? 0 : 700} style={{ transition: 'stroke-dashoffset 1.8s ease-out' }} />
      <text x="10" y="24" fontSize="9" fill="rgba(10,37,64,0.4)" fontFamily="JetBrains Mono">- - cleaned only</text>
      <text x="10" y="102" fontSize="9" fill={V} fontFamily="JetBrains Mono">Lyra · vibrato back</text>
    </svg>
  );
}

/** Two rings: RVC ~75 %, Seed-VC trained ~88 % of words clear (estimate). */
function WordsFigure({ seen }) {
  const ring = (r, pct, color, delay) => {
    const c = 2 * Math.PI * r;
    return (
      <circle cx="110" cy="58" r={r} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round"
        strokeDasharray={c} strokeDashoffset={seen ? c * (1 - pct) : c} transform="rotate(-90 110 58)"
        style={{ transition: `stroke-dashoffset 1.6s cubic-bezier(.2,.7,.2,1) ${delay}s` }} />
    );
  };
  return (
    <svg viewBox="0 0 220 110" className="w-full h-auto">
      <circle cx="110" cy="58" r="44" fill="none" stroke="rgba(10,37,64,0.06)" strokeWidth="9" />
      <circle cx="110" cy="58" r="30" fill="none" stroke="rgba(10,37,64,0.06)" strokeWidth="9" />
      {ring(44, 0.88, 'url(#wf-g)', 0)}
      {ring(30, 0.75, '#b9c0cc', 0.2)}
      <defs><linearGradient id="wf-g" x1="0" x2="1"><stop offset="0" stopColor={T} /><stop offset="1" stopColor={V} /></linearGradient></defs>
      <text x="172" y="46" fontSize="9" fill={T} fontFamily="JetBrains Mono">Seed-VC</text>
      <text x="172" y="62" fontSize="9" fill="rgba(10,37,64,0.45)" fontFamily="JetBrains Mono">RVC</text>
    </svg>
  );
}

const STATS = [
  { id: 'soft', value: '13 dB', label: 'Soft lines stay soft', Figure: SoftFigure, tag: 'measured' },
  { id: 'tape', value: '30¢ → 3¢', label: 'Old songs back in tune', Figure: TapeFigure, tag: 'measured' },
  { id: 'vibrato', value: '100%', label: 'Vibrato kept on held notes', Figure: VibratoFigure, tag: 'measured' },
  { id: 'words', value: '+13 pts', label: 'Clearer Hindi words', Figure: WordsFigure, tag: 'estimate' },
];

function StatCard({ s, index }) {
  const [ref, seen] = useSeen();
  const { Figure } = s;
  return (
    <div ref={ref} className={`panel !rounded-3xl p-5 flex flex-col gap-3 transition-all duration-700 ${seen ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-6'}`}
      style={{ transitionDelay: `${index * 90}ms` }}>
      <div className="h-[110px] flex items-center"><Figure seen={seen} /></div>
      <div className="text-3xl font-bold text-white tracking-tight" style={{ fontFamily: 'var(--font-display)' }}>{s.value}</div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm text-white/65">{s.label}</span>
        <span className={`text-[10px] font-mono uppercase tracking-wider ${s.tag === 'estimate' ? 'text-[#e5468f]' : 'text-[#00a99a]'}`}>{s.tag}</span>
      </div>
    </div>
  );
}

export default function StatFigures() {
  return (
    <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {STATS.map((s, i) => <StatCard key={s.id} s={s} index={i} />)}
    </div>
  );
}
