import React, { useEffect, useRef, useState } from 'react';

/**
 * The landing page's "what it changes" cards: a framed, gently looping picture, one big number and a
 * few words each. Pictures start when the card scrolls into view.
 */
const V = '#635bff';
const P = '#e5468f';
const T = '#00a99a';
const O = '#ff8a4c';
const GREY = 'rgba(10,37,64,0.2)';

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

function Frame({ id, from, to, children }) {
  return (
    <svg viewBox="0 0 240 130" className="w-full h-auto" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-bg`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={from} stopOpacity="0.14" />
          <stop offset="1" stopColor={to} stopOpacity="0.10" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="238" height="128" rx="18" fill={`url(#${id}-bg)`} stroke="rgba(255,255,255,0.95)" />
      {children}
    </svg>
  );
}

/** Loudness: one flat level in the voice model; the real soft → loud shape with ReCover. */
function SoftFigure() {
  const shape = (u) => 0.16 + 0.84 * Math.max(0, Math.sin(Math.PI * Math.max(0, u - 0.3) / 0.7)) ** 1.3;
  const xs = Array.from({ length: 53 }, (_, i) => 16 + i * 4);
  const area = `M${xs.map((x) => `${x},${(80 - 30 * shape((x - 16) / 208)).toFixed(1)}`).join(' L')} `
    + `L${xs.slice().reverse().map((x) => `${x},${(80 + 30 * shape((x - 16) / 208)).toFixed(1)}`).join(' L')} Z`;
  return (
    <Frame id="sf" from={V} to={P}>
      <defs><linearGradient id="sf-g" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="1" stopColor={P} /></linearGradient></defs>
      <path d={curve(16, 224, 30, 9, 16, () => 1)} fill="none" stroke={GREY} strokeWidth="1.4" />
      <text x="224" y="16" textAnchor="end" fontSize="8" fill="rgba(10,37,64,0.4)" fontFamily="JetBrains Mono">model alone</text>
      <path d={area} fill="url(#sf-g)" opacity="0.18" />
      <path d={curve(16, 224, 80, 30, 16, shape)} fill="none" stroke="url(#sf-g)" strokeWidth="2" strokeLinecap="round">
        <animate attributeName="opacity" values="0.55;1;0.55" dur="3s" repeatCount="indefinite" />
      </path>
      <rect x="16" y="46" width="4" height="68" rx="2" fill={T} opacity="0.85">
        <animate attributeName="x" values="16;220;16" dur="5s" repeatCount="indefinite" />
      </rect>
      <text x="16" y="124" fontSize="8" fill={V} fontFamily="JetBrains Mono">soft</text>
      <text x="224" y="124" textAnchor="end" fontSize="8" fill={P} fontFamily="JetBrains Mono">loud</text>
    </Frame>
  );
}

/** Tuning needle: an old tape 30 cents sharp, settled back to 3 cents. */
function TapeFigure() {
  const deg = (c) => (c / 50) * 80;
  return (
    <Frame id="tf" from={O} to={T}>
      <defs>
        <linearGradient id="tf-arc" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="0.5" stopColor={T} /><stop offset="1" stopColor={O} /></linearGradient>
      </defs>
      <path d="M 50 106 A 70 70 0 0 1 190 106" fill="none" stroke="url(#tf-arc)" strokeWidth="9" strokeLinecap="round" opacity="0.35" />
      <path d="M 113 36.5 A 70 70 0 0 1 127 36.5" fill="none" stroke={T} strokeWidth="9" strokeLinecap="round" />
      {[-40, -20, 0, 20, 40].map((c) => {
        const a = (deg(c) - 90) * Math.PI / 180;
        return <line key={c} x1={120 + Math.cos(a) * 56} y1={106 + Math.sin(a) * 56} x2={120 + Math.cos(a) * 62} y2={106 + Math.sin(a) * 62} stroke="rgba(10,37,64,0.3)" strokeWidth="1.4" />;
      })}
      <g transform="translate(120 106)">
        <line x1="0" y1="0" x2="0" y2="-64" stroke={O} strokeWidth="3" strokeLinecap="round">
          <animateTransform attributeName="transform" type="rotate" dur="5s" repeatCount="indefinite"
            values={`${deg(30)};${deg(30)};${deg(-6)};${deg(5)};${deg(3)};${deg(3)};${deg(30)}`} keyTimes="0;0.15;0.4;0.5;0.58;0.92;1" />
        </line>
        <circle r="7" fill="#ffffff" stroke={O} strokeWidth="3" />
      </g>
      <text x="50" y="122" textAnchor="middle" fontSize="8" fill="rgba(10,37,64,0.45)" fontFamily="JetBrains Mono">flat</text>
      <text x="190" y="122" textAnchor="middle" fontSize="8" fill="rgba(10,37,64,0.45)" fontFamily="JetBrains Mono">sharp</text>
      <text x="120" y="24" textAnchor="middle" fontSize="8" fill={T} fontFamily="JetBrains Mono">in tune</text>
    </Frame>
  );
}

/** A held note: straight after plain cleanup; with its vibrato in ReCover. */
function VibratoFigure() {
  let d = 'M16 72 L52 72 ';
  for (let x = 52; x <= 224; x += 2) d += `L${x},${(72 + Math.sin((x - 52) / 6.5) * 13 * Math.min(1, (x - 52) / 46)).toFixed(1)} `;
  return (
    <Frame id="vf" from={V} to={T}>
      <defs><linearGradient id="vf-g" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="1" stopColor={T} /></linearGradient></defs>
      <path d="M16 72 L224 72" stroke={GREY} strokeWidth="1.6" strokeDasharray="3 4" />
      <path d={d} fill="none" stroke="url(#vf-g)" strokeWidth="3" strokeLinecap="round" strokeDasharray="420" strokeDashoffset="420">
        <animate attributeName="stroke-dashoffset" values="420;0;0;420" keyTimes="0;0.55;0.9;1" dur="4.5s" repeatCount="indefinite" />
      </path>
      <circle r="4" fill={P}>
        <animateMotion dur="4.5s" repeatCount="indefinite" path={d} keyPoints="0;1;1;0" keyTimes="0;0.55;0.9;1" calcMode="linear" />
      </circle>
      <text x="16" y="24" fontSize="8" fill="rgba(10,37,64,0.45)" fontFamily="JetBrains Mono">- - cleaned only</text>
      <text x="224" y="120" textAnchor="end" fontSize="8" fill={V} fontFamily="JetBrains Mono">ReCover · vibrato back</text>
    </Frame>
  );
}

/** Two rings: RVC ~75 %, Seed-VC trained ~88 % of words clear (estimate). */
function WordsFigure() {
  const ring = (r, pct, stroke, begin) => {
    const c = 2 * Math.PI * r;
    return (
      <circle cx="96" cy="65" r={r} fill="none" stroke={stroke} strokeWidth="10" strokeLinecap="round"
        strokeDasharray={c} strokeDashoffset={c} transform="rotate(-90 96 65)">
        <animate attributeName="stroke-dashoffset" values={`${c};${c * (1 - pct)};${c * (1 - pct)};${c}`} keyTimes="0;0.4;0.88;1" dur="5s" begin={begin} repeatCount="indefinite" />
      </circle>
    );
  };
  return (
    <Frame id="wf" from={T} to={V}>
      <defs><linearGradient id="wf-g" x1="0" x2="1"><stop offset="0" stopColor={T} /><stop offset="1" stopColor={V} /></linearGradient></defs>
      <circle cx="96" cy="65" r="46" fill="none" stroke="rgba(10,37,64,0.07)" strokeWidth="10" />
      <circle cx="96" cy="65" r="31" fill="none" stroke="rgba(10,37,64,0.07)" strokeWidth="10" />
      {ring(46, 0.88, 'url(#wf-g)', '0s')}
      {ring(31, 0.75, '#b9c0cc', '0.25s')}
      <g fontFamily="JetBrains Mono" fontSize="9">
        <circle cx="160" cy="52" r="4" fill={T} /><text x="170" y="55" fill={T}>Seed-VC</text>
        <circle cx="160" cy="74" r="4" fill="#b9c0cc" /><text x="170" y="77" fill="rgba(10,37,64,0.5)">RVC</text>
      </g>
    </Frame>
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
    <div ref={ref} className={`panel !rounded-3xl p-4 flex flex-col gap-3 transition-all duration-700 hover:-translate-y-1 ${seen ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-6'}`}
      style={{ transitionDelay: `${index * 90}ms` }}>
      {seen ? <Figure /> : <div className="aspect-[24/13]" />}
      <div className="px-1 text-3xl font-bold text-white tracking-tight" style={{ fontFamily: 'var(--font-display)' }}>{s.value}</div>
      <div className="px-1 flex items-center justify-between gap-2">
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
