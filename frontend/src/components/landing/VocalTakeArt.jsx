import React from 'react';

/**
 * Vocal Take picture: your recording as a row of bars. A scan line sweeps across and the shaky,
 * uneven bars become an even, in-tune take, while the Raw / Fixed switch flips.
 */
const V = '#635bff';
const P = '#e5468f';
const O = '#ff8a4c';
const R = '#fb7185';

const N = 34;
const BARS = Array.from({ length: N }, (_, i) => {
  const u = i / (N - 1);
  const shape = 0.35 + 0.65 * Math.abs(Math.sin(u * Math.PI * 2.2 + 0.3));
  const jitter = ((i * 37) % 11) / 11 - 0.5;
  return { raw: Math.max(0.12, shape + jitter * 0.55), fixed: shape, off: jitter * 14 };
});

export default function VocalTakeArt() {
  const W = 460, H = 270, x0 = 40, gap = 11.4, mid = 170, maxH = 120, dur = '5s';
  const sweep = { dur, repeatCount: 'indefinite', keyTimes: '0;0.55;0.9;1' };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label="A shaky vocal take turning into a clean, in-tune take">
      <defs>
        <linearGradient id="vt-g" gradientUnits="userSpaceOnUse" x1="40" y1="0" x2="420" y2="0"><stop offset="0" stopColor={V} /><stop offset="0.55" stopColor={P} /><stop offset="1" stopColor={O} /></linearGradient>
        <clipPath id="vt-fixed"><rect x="0" y="0" height={H} width={x0}><animate attributeName="width" values={`${x0};${W - 40};${W - 40};${x0}`} {...sweep} /></rect></clipPath>
        <clipPath id="vt-raw"><rect x={x0} y="0" height={H} width={W}><animate attributeName="x" values={`${x0};${W - 40};${W - 40};${x0}`} {...sweep} /></rect></clipPath>
        <filter id="vt-sh" x="-20%" y="-40%" width="140%" height="180%"><feDropShadow dx="0" dy="8" stdDeviation="10" floodColor="#32325d" floodOpacity="0.18" /></filter>
      </defs>

      {/* record button */}
      <g transform="translate(70 52)">
        <circle r="26" fill="#ffffff" filter="url(#vt-sh)" />
        <circle r="11" fill={R}><animate attributeName="r" values="10;12.5;10" dur="1.6s" repeatCount="indefinite" /></circle>
        <circle r="26" fill="none" stroke={R} strokeWidth="2"><animate attributeName="r" values="26;38" dur="1.6s" repeatCount="indefinite" /><animate attributeName="opacity" values="0.6;0" dur="1.6s" repeatCount="indefinite" /></circle>
      </g>

      {/* Raw / Fixed switch */}
      <g transform="translate(270 32)">
        <rect width="150" height="40" rx="20" fill="#ffffff" filter="url(#vt-sh)" />
        <rect x="4" y="4" width="71" height="32" rx="16" fill="#0a2540">
          <animate attributeName="x" values="4;4;75;75;4" keyTimes="0;0.5;0.56;0.9;1" dur={dur} repeatCount="indefinite" />
        </rect>
        <text x="40" y="25" textAnchor="middle" fontSize="13" fontWeight="600" fontFamily="Inter, sans-serif" fill="#0a2540" opacity="0.9">Raw<animate attributeName="fill" values="#ffffff;#ffffff;#0a2540;#0a2540;#ffffff" keyTimes="0;0.5;0.56;0.9;1" dur={dur} repeatCount="indefinite" /></text>
        <text x="111" y="25" textAnchor="middle" fontSize="13" fontWeight="600" fontFamily="Inter, sans-serif" fill="#0a2540" opacity="0.9">Fixed<animate attributeName="fill" values="#0a2540;#0a2540;#ffffff;#ffffff;#0a2540" keyTimes="0;0.5;0.56;0.9;1" dur={dur} repeatCount="indefinite" /></text>
      </g>

      {/* the take */}
      <rect x="20" y={mid - 84} width={W - 40} height="168" rx="26" fill="#ffffff" fillOpacity="0.7" filter="url(#vt-sh)" />
      <g clipPath="url(#vt-raw)">
        {BARS.map((b, i) => {
          const h = b.raw * maxH;
          return <rect key={i} x={x0 + i * gap} y={mid - h / 2 + b.off} width="7" height={h} rx="3.5" fill={R} fillOpacity="0.55" />;
        })}
      </g>
      <g clipPath="url(#vt-fixed)">
        {BARS.map((b, i) => {
          const h = b.fixed * maxH;
          return <rect key={i} x={x0 + i * gap} y={mid - h / 2} width="7" height={h} rx="3.5" fill="url(#vt-g)" />;
        })}
      </g>
      <rect x={x0 - 4} y={mid - 78} width="3" height="156" rx="1.5" fill={V}>
        <animate attributeName="x" values={`${x0 - 4};${W - 42};${W - 42};${x0 - 4}`} {...sweep} />
      </rect>
    </svg>
  );
}
