import React from 'react';

/**
 * Reel Studio picture: paste a reel link, the video lands in a phone, and your ReCover song drops onto
 * the timeline under it (video, song and text tracks, with a moving playhead).
 */
const V = '#635bff';
const P = '#e5468f';
const O = '#ff8a4c';
const T = '#00a99a';

export default function ReelArt() {
  const dur = '6s';
  const loop = { dur, repeatCount: 'indefinite' };
  const bars = Array.from({ length: 26 }, (_, i) => 6 + Math.abs(Math.sin(i * 0.9) * 12 + Math.sin(i * 0.31) * 5));
  return (
    <svg viewBox="0 0 520 380" className="w-full h-auto" role="img" aria-label="A reel link pasted, the video in a phone and your song on the timeline">
      <defs>
        <linearGradient id="rl-ig" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stopColor="#feda75" /><stop offset="0.35" stopColor="#fa7e1e" /><stop offset="0.65" stopColor="#d62976" /><stop offset="1" stopColor="#4f5bd5" /></linearGradient>
        <linearGradient id="rl-vid" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={V} /><stop offset="0.55" stopColor={P} /><stop offset="1" stopColor={O} /></linearGradient>
        <linearGradient id="rl-song" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="1" stopColor={P} /></linearGradient>
        <filter id="rl-sh" x="-20%" y="-30%" width="140%" height="160%"><feDropShadow dx="0" dy="8" stdDeviation="10" floodColor="#32325d" floodOpacity="0.2" /></filter>
      </defs>

      {/* paste link bar */}
      <g transform="translate(20 20)">
        <rect width="290" height="44" rx="22" fill="#ffffff" filter="url(#rl-sh)" />
        <rect x="8" y="8" width="28" height="28" rx="9" fill="url(#rl-ig)" />
        <rect x="14" y="14" width="16" height="16" rx="5" fill="none" stroke="#ffffff" strokeWidth="2" />
        <circle cx="22" cy="22" r="3.6" fill="none" stroke="#ffffff" strokeWidth="2" />
        <text x="48" y="27" fontSize="13" fontFamily="Inter, sans-serif" fill="rgba(10,37,64,0.55)">instagram.com/reel/…</text>
        <rect x="216" y="8" width="66" height="28" rx="14" fill="#0a2540" />
        <text x="249" y="26.5" textAnchor="middle" fontSize="12" fontWeight="600" fontFamily="Inter, sans-serif" fill="#ffffff">Paste</text>
      </g>

      {/* phone */}
      <g transform="translate(360 14)" filter="url(#rl-sh)">
        <rect width="132" height="236" rx="24" fill="#0a2540" />
        <rect x="7" y="7" width="118" height="222" rx="18" fill="url(#rl-vid)" />
        <circle cx="96" cy="70" r="30" fill="#ffffff" opacity="0.18"><animate attributeName="cy" values="70;90;70" dur="5s" repeatCount="indefinite" /></circle>
        <circle cx="40" cy="160" r="22" fill="#ffffff" opacity="0.14"><animate attributeName="cx" values="40;60;40" dur="4s" repeatCount="indefinite" /></circle>
        <rect x="20" y="118" width="92" height="22" rx="8" fill="#0a2540" opacity="0.55" />
        <text x="66" y="133" textAnchor="middle" fontSize="11" fontWeight="700" fontFamily="Inter, sans-serif" fill="#ffffff">my cover ♪</text>
        <g transform="translate(20 196)">
          {[0, 1, 2, 3, 4, 5, 6].map((i) => (
            <rect key={i} x={i * 13} y="0" width="7" height="16" rx="3.5" fill="#ffffff" opacity="0.85">
              <animate attributeName="height" values="6;16;8;14;6" dur={`${1 + i * 0.13}s`} repeatCount="indefinite" />
              <animate attributeName="y" values="5;0;4;1;5" dur={`${1 + i * 0.13}s`} repeatCount="indefinite" />
            </rect>
          ))}
        </g>
      </g>

      {/* timeline */}
      <g transform="translate(20 268)">
        <rect width="480" height="100" rx="20" fill="#ffffff" fillOpacity="0.85" filter="url(#rl-sh)" />
        {/* video track */}
        {Array.from({ length: 9 }, (_, i) => (
          <rect key={i} x={16 + i * 50} y="14" width="46" height="20" rx="5" fill="url(#rl-vid)" opacity={0.35 + (i % 3) * 0.15} />
        ))}
        {/* song track, drops in */}
        <g>
          <animateTransform attributeName="transform" type="translate" values="0 -60;0 -60;0 0;0 0;0 -60" keyTimes="0;0.15;0.3;0.92;1" {...loop} />
          <animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;0.15;0.3;0.92;1" {...loop} />
          <rect x="60" y="42" width="300" height="22" rx="11" fill="url(#rl-song)" />
          {bars.map((h, i) => <rect key={i} x={72 + i * 11} y={53 - h / 2} width="4" height={h} rx="2" fill="#ffffff" opacity="0.85" />)}
        </g>
        {/* text track */}
        <rect x="150" y="72" width="110" height="16" rx="8" fill={T} fillOpacity="0.8" />
        <rect x="290" y="72" width="70" height="16" rx="8" fill={O} fillOpacity="0.75" />
        {/* playhead */}
        <g>
          <animateTransform attributeName="transform" type="translate" values="16 0;460 0" {...loop} />
          <rect x="-1.5" y="6" width="3" height="88" rx="1.5" fill="#0a2540" />
          <circle cx="0" cy="6" r="5" fill="#0a2540" />
        </g>
      </g>

      {/* flow from link to phone */}
      <path d="M310 42 C 335 42, 340 60, 356 70" fill="none" stroke={P} strokeWidth="2" className="flow-dash" />
    </svg>
  );
}
