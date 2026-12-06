import React, { useRef } from 'react';
import { Mic, Sparkles, Play, Check, Music2 } from 'lucide-react';

/**
 * Landing hero illustration in the spirit of Stripe's product diagrams: three floating cards
 * (your take -> Lyra engine -> finished master) joined by lines that carry glowing dots, with
 * small chips drifting around them. The group leans toward the cursor.
 */
const W = 560;
const H = 540;
const BARS = [0.35, 0.6, 0.9, 0.5, 0.75, 0.4, 0.95, 0.65, 0.3, 0.8, 0.55, 0.7, 0.45, 0.85, 0.6, 0.35, 0.75, 0.5, 0.9, 0.4];
const STEPS = ['Separate vocal', 'Fix the pitch', 'Sing as Arijit'];
const PATHS = [
  'M291 92 C 372 92, 431 104, 431 151',
  'M431 326 C 431 384, 414 428, 362 428',
];

const pct = (v, total) => `${(v / total) * 100}%`;

function Card({ x, y, w, h, z = 0, delay = 0, className = '', children }) {
  return (
    <div
      className={`flow-card absolute ${className}`}
      style={{ left: pct(x, W), top: pct(y, H), width: pct(w, W), height: pct(h, H), '--z': `${z}px`, animationDelay: `${delay}ms` }}
    >
      {children}
    </div>
  );
}

export default function HeroFlow() {
  const ref = useRef(null);
  const onMove = (e) => {
    const el = ref.current;
    if (!el || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty('--ry', `${((e.clientX - r.left) / r.width - 0.5) * 10}deg`);
    el.style.setProperty('--rx', `${(0.5 - (e.clientY - r.top) / r.height) * 8}deg`);
  };
  const onLeave = () => {
    ref.current?.style.setProperty('--rx', '0deg');
    ref.current?.style.setProperty('--ry', '0deg');
  };

  return (
    <div className="flow-wrap relative w-full max-w-[560px] mx-auto" onMouseMove={onMove} onMouseLeave={onLeave}>
      <div ref={ref} className="flow-scene relative w-full" style={{ aspectRatio: `${W} / ${H}` }}>
        {/* connectors with travelling dots */}
        <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 w-full h-full overflow-visible" aria-hidden="true">
          <defs>
            <linearGradient id="flow-line" x1="0" x2="1" y1="0" y2="1">
              <stop offset="0" stopColor="#635bff" />
              <stop offset="1" stopColor="#ff6ec7" />
            </linearGradient>
            <filter id="flow-glow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="3" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          {PATHS.map((d, i) => (
            <g key={d}>
              <path d={d} fill="none" stroke="rgba(99,91,255,0.18)" strokeWidth="6" strokeLinecap="round" />
              <path d={d} fill="none" stroke="url(#flow-line)" strokeWidth="2" strokeLinecap="round" className="flow-dash" />
              {[0, 1, 2].map((k) => (
                <circle key={k} r={k === 0 ? 4.5 : 3} fill={k === 1 ? '#ff6ec7' : '#635bff'} filter="url(#flow-glow)">
                  <animateMotion dur="2.4s" begin={`${i * 1.2 + k * 0.8}s`} repeatCount="indefinite" path={d} keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines="0.4 0 0.2 1" />
                </circle>
              ))}
            </g>
          ))}
          {/* end-point sockets */}
          {[[291, 92], [431, 151], [431, 326], [362, 428]].map(([cx, cy]) => (
            <g key={`${cx}-${cy}`}>
              <circle cx={cx} cy={cy} r="7" fill="#ffffff" stroke="rgba(99,91,255,0.35)" />
              <circle cx={cx} cy={cy} r="3" fill="#635bff" className="svg-pulse" />
            </g>
          ))}
        </svg>

        {/* 1. your take */}
        <Card x={0} y={22} w={291} h={142} z={40} delay={200}>
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-full grid place-items-center bg-[#fff1f2] text-[#e5468f]"><Mic className="w-4 h-4" /></span>
            <div className="min-w-0">
              <div className="text-[12px] font-semibold text-[#0a2540] leading-tight">Your take</div>
              <div className="text-[10px] font-mono text-[#697386] truncate">bedroom_vocal.wav · ±42¢</div>
            </div>
          </div>
          <div className="mt-3 h-[46%] flex items-center gap-[3px]">
            {BARS.map((v, i) => (
              <span key={i} className="flow-bar flex-1 rounded-full bg-gradient-to-t from-[#ff9ec7] to-[#e5468f]" style={{ height: `${v * 100}%`, animationDelay: `${i * 70}ms` }} />
            ))}
          </div>
        </Card>

        {/* 2. Lyra engine */}
        <Card x={302} y={151} w={258} h={175} z={80} delay={400}>
          <div className="flex items-center gap-3">
            <span className="flow-core relative w-11 h-11 rounded-full grid place-items-center">
              <Sparkles className="relative w-5 h-5 text-[#635bff]" />
            </span>
            <div>
              <div className="text-[13px] font-semibold text-[#0a2540] leading-tight">Lyra engine</div>
              <div className="text-[10px] font-mono text-[#697386]">RVC v2 · Seed-VC</div>
            </div>
          </div>
          <ul className="mt-3 space-y-1.5">
            {STEPS.map((t, i) => (
              <li key={t} className="flow-step flex items-center gap-2 text-[11px] text-[#425466]" style={{ animationDelay: `${i * 900}ms` }}>
                <span className="flow-tick w-4 h-4 rounded-full grid place-items-center" style={{ animationDelay: `${i * 900}ms` }}>
                  <Check className="w-2.5 h-2.5" strokeWidth={3} />
                </span>
                {t}
              </li>
            ))}
          </ul>
        </Card>

        {/* 3. finished master */}
        <Card x={34} y={346} w={325} h={164} z={30} delay={600}>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <span className="w-9 h-9 rounded-xl grid place-items-center text-white bg-gradient-to-br from-[#635bff] to-[#e5468f] shadow-[0_6px_16px_-6px_rgba(99,91,255,0.8)]">
                <Music2 className="w-4 h-4 text-[#ffffff]" />
              </span>
              <div>
                <div className="text-[12px] font-semibold text-[#0a2540] leading-tight">Arijit Singh · Master</div>
                <div className="text-[10px] font-mono text-[#00a99a]">in tune · ±3¢</div>
              </div>
            </div>
            <span className="w-8 h-8 rounded-full grid place-items-center bg-[#635bff] text-[#ffffff] shadow-[0_6px_14px_-4px_rgba(99,91,255,0.8)]">
              <Play className="w-3.5 h-3.5 fill-current ml-0.5" />
            </span>
          </div>
          <svg viewBox="0 0 300 56" className="mt-2 w-full h-[38%]" aria-hidden="true">
            <path d="M0 40 H50 L58 22 H112 L120 34 H170 L178 12 H232 L240 28 H300" fill="none" stroke="rgba(99,91,255,0.15)" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M0 40 H50 L58 22 H112 L120 34 H170 L178 12 H232 L240 28 H300" fill="none" stroke="#635bff" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="flow-draw" pathLength="1" />
          </svg>
          <div className="mt-1 h-1.5 rounded-full bg-[#635bff]/10 overflow-hidden">
            <div className="flow-progress h-full rounded-full bg-gradient-to-r from-[#635bff] to-[#e5468f]" />
          </div>
        </Card>

        {/* drifting chips */}
        <span className="flow-chip absolute" style={{ left: pct(330, W), top: pct(40, H), animationDelay: '0s' }}>C major · 92 BPM</span>
        <span className="flow-chip absolute" style={{ left: pct(-10, W), top: pct(228, H), animationDelay: '1.4s' }}>De-reverb ✓</span>
        <span className="flow-chip absolute" style={{ left: pct(400, W), top: pct(452, H), animationDelay: '2.6s' }}>4 stems · MIDI</span>
      </div>
    </div>
  );
}
