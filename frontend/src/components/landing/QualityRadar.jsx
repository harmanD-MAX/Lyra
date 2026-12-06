import React, { useEffect, useRef, useState } from 'react';

/**
 * Output qualities in plain words: ReCover against a basic voice converter, on a radar chart that grows
 * in when it scrolls into view. Scores are ReCover's own estimate (0-10), and the chart says so.
 */
const QUALITIES = [
  { label: 'Clear words', lyra: 8.5, basic: 6.5 },
  { label: 'Soft parts feel soft', lyra: 8.5, basic: 4 },
  { label: 'Vibrato kept', lyra: 9, basic: 5 },
  { label: 'In tune', lyra: 9, basic: 7.5 },
  { label: 'Old songs', lyra: 8, basic: 3.5 },
  { label: 'Natural breaths', lyra: 8, basic: 4 },
];

const CX = 210, CY = 170, R = 120;

function point(i, v, n) {
  const a = -Math.PI / 2 + (i / n) * Math.PI * 2;
  return [CX + Math.cos(a) * R * (v / 10), CY + Math.sin(a) * R * (v / 10)];
}

export default function QualityRadar() {
  const ref = useRef(null);
  const [k, setK] = useState(0);            // 0 → 1 as the chart grows in
  const [hover, setHover] = useState(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { setK(1); return undefined; }
    let raf = 0;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const t0 = performance.now();
      const tick = (now) => {
        const u = Math.min(1, (now - t0) / 1400);
        setK(1 - Math.pow(1 - u, 3));
        if (u < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    }, { threshold: 0.3 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, []);

  const n = QUALITIES.length;
  const poly = (key) => QUALITIES.map((q, i) => point(i, q[key] * k, n).join(',')).join(' ');

  return (
    <div ref={ref} className="grid lg:grid-cols-[1.1fr_1fr] gap-6 items-center">
      <div className="panel !rounded-[2rem] p-4 sm:p-6">
        <svg viewBox="-70 0 560 340" className="w-full h-auto" role="img" aria-label="Output qualities: ReCover compared with a basic voice converter">
          <defs>
            <linearGradient id="qr-fill" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#635bff" stopOpacity="0.45" />
              <stop offset="0.55" stopColor="#e5468f" stopOpacity="0.35" />
              <stop offset="1" stopColor="#ff8a4c" stopOpacity="0.35" />
            </linearGradient>
            <linearGradient id="qr-line" x1="0" x2="1"><stop offset="0" stopColor="#635bff" /><stop offset="1" stopColor="#e5468f" /></linearGradient>
          </defs>
          {[2, 4, 6, 8, 10].map((v) => (
            <polygon key={v} points={QUALITIES.map((_, i) => point(i, v, n).join(',')).join(' ')}
              fill={v === 10 ? 'rgba(255,255,255,0.55)' : 'none'} stroke="rgba(10,37,64,0.08)" />
          ))}
          {QUALITIES.map((_, i) => {
            const [x, y] = point(i, 10, n);
            return <line key={i} x1={CX} y1={CY} x2={x} y2={y} stroke="rgba(10,37,64,0.08)" />;
          })}
          <polygon points={poly('basic')} fill="rgba(154,163,178,0.25)" stroke="#9aa3b2" strokeWidth="1.5" strokeDasharray="4 4" />
          <polygon points={poly('lyra')} fill="url(#qr-fill)" stroke="url(#qr-line)" strokeWidth="2.5" strokeLinejoin="round" />
          {QUALITIES.map((q, i) => {
            const [x, y] = point(i, q.lyra * k, n);
            return <circle key={q.label} cx={x} cy={y} r={hover === i ? 6 : 4} fill="#ffffff" stroke="#635bff" strokeWidth="2.5" />;
          })}
          {QUALITIES.map((q, i) => {
            const [x, y] = point(i, 11.9, n);
            const anchor = Math.abs(x - CX) < 8 ? 'middle' : x > CX ? 'start' : 'end';
            return (
              <text key={q.label} x={x} y={y + 4} textAnchor={anchor} fontSize="12.5" fontWeight={hover === i ? 700 : 600}
                fill={hover === i ? '#635bff' : 'rgba(10,37,64,0.75)'} fontFamily="Inter, sans-serif"
                onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} style={{ cursor: 'default' }}>
                {q.label}
              </text>
            );
          })}
        </svg>
      </div>
      <div className="space-y-2.5">
        {QUALITIES.map((q, i) => (
          <div key={q.label} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}
            className={`panel !rounded-2xl px-4 py-3 transition-all ${hover === i ? '-translate-y-0.5 !shadow-[0_14px_30px_-14px_rgba(99,91,255,0.6)]' : ''}`}>
            <div className="flex items-center justify-between text-sm">
              <span className="font-semibold text-white">{q.label}</span>
              <span className="font-mono text-xs text-white/45">{q.basic} → <b className="text-[#635bff]">{q.lyra}</b></span>
            </div>
            <div className="mt-2 relative h-2 rounded-full bg-[#0a2540]/[0.06] overflow-hidden">
              <div className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-[#635bff] to-[#e5468f]" style={{ width: `${q.lyra * 10 * k}%` }} />
              <div className="absolute inset-y-0 w-[3px] -ml-[1.5px] rounded-full bg-[#ffffff] shadow-[0_0_0_1px_rgba(10,37,64,0.35)]" style={{ left: `${q.basic * 10 * k}%` }} title="Basic voice converter" />
            </div>
          </div>
        ))}
        <div className="flex flex-wrap items-center gap-4 pt-1 text-[11px] text-white/50">
          <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-gradient-to-r from-[#635bff] to-[#e5468f]" /> ReCover</span>
          <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full border border-dashed border-[#9aa3b2] bg-[#9aa3b2]/25" /> Basic voice converter (white mark on bars)</span>
          <span>Scores out of 10 · our estimate</span>
        </div>
      </div>
    </div>
  );
}
