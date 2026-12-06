import React from 'react';

/**
 * Small animated diagrams for the landing page's pipeline cards, one per stage of how ReCover works
 * today. Plain SVG with SMIL/CSS animation (no WebGL), in ReCover's colours.
 */
const V = '#635bff';
const P = '#e5468f';
const T = '#00a99a';
const O = '#ff8a4c';
const INK = 'rgba(10,37,64,0.18)';

const wave = (x0, x1, y, amp, freq, phase = 0, step = 4) => {
  let d = '';
  for (let x = x0; x <= x1; x += step) {
    const u = (x - x0) / (x1 - x0);
    const env = Math.sin(Math.PI * u);
    d += `${x === x0 ? 'M' : 'L'}${x},${(y + Math.sin(u * Math.PI * 2 * freq + phase) * amp * env).toFixed(1)} `;
  }
  return d;
};

function Frame({ children }) {
  return (
    <svg viewBox="0 0 240 120" className="w-full h-auto" aria-hidden="true">
      <rect x="1" y="1" width="238" height="118" rx="16" fill="rgba(255,255,255,0.55)" stroke="rgba(255,255,255,0.9)" />
      {children}
    </svg>
  );
}

/** One mixed wave splits into a voice line and a music line. */
function Separate() {
  return (
    <Frame>
      <path d={wave(16, 104, 60, 22, 3.2)} fill="none" stroke={INK} strokeWidth="2.4" />
      <path d={wave(16, 104, 60, 14, 5.1, 1)} fill="none" stroke="rgba(10,37,64,0.12)" strokeWidth="1.6" />
      <path d="M104 60 C 124 60, 128 34, 146 34" fill="none" stroke={P} strokeWidth="2" className="flow-dash" />
      <path d="M104 60 C 124 60, 128 86, 146 86" fill="none" stroke={T} strokeWidth="2" className="flow-dash" />
      <path d={wave(146, 224, 34, 12, 3, 0.4)} fill="none" stroke={P} strokeWidth="2.6" strokeLinecap="round">
        <animate attributeName="opacity" values="0.55;1;0.55" dur="2.4s" repeatCount="indefinite" />
      </path>
      <path d={wave(146, 224, 86, 9, 6, 1.2)} fill="none" stroke={T} strokeWidth="2.2" strokeLinecap="round">
        <animate attributeName="opacity" values="1;0.55;1" dur="2.4s" repeatCount="indefinite" />
      </path>
      <text x="224" y="18" textAnchor="end" fontSize="8" fontFamily="JetBrains Mono" fill={P}>voice</text>
      <text x="224" y="112" textAnchor="end" fontSize="8" fontFamily="JetBrains Mono" fill={T}>music</text>
    </Frame>
  );
}

/** A hissy old recording is swept clean, and a tuning needle settles on 0¢. */
function Restore() {
  const dots = Array.from({ length: 34 }, (_, i) => [18 + (i * 37) % 150, 30 + (i * 53) % 60]);
  return (
    <Frame>
      <defs>
        <clipPath id="restore-clean"><rect x="0" y="0" height="120" width="16"><animate attributeName="width" values="16;168;168;16" keyTimes="0;0.5;0.9;1" dur="4s" repeatCount="indefinite" /></rect></clipPath>
      </defs>
      {/* hissy old recording */}
      <path d={Array.from({ length: 78 }, (_, i) => `${i ? 'L' : 'M'}${16 + i * 2},${(60 + Math.sin(i * 0.33) * 20 * Math.sin(Math.PI * i / 77) + ((i * 7919) % 9) - 4).toFixed(1)}`).join(' ')}
        fill="none" stroke="rgba(10,37,64,0.3)" strokeWidth="1.6" strokeLinejoin="round" />
      {/* restored: smooth, revealed behind the sweeper */}
      <g clipPath="url(#restore-clean)">
        <rect x="14" y="24" width="158" height="72" fill="rgba(255,255,255,0.85)" />
        <path d={wave(16, 170, 60, 20, 3.6)} fill="none" stroke={V} strokeWidth="2.6" strokeLinecap="round" />
      </g>
      {dots.map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r="1.3" fill="rgba(10,37,64,0.35)">
          <animate attributeName="opacity" values="0.8;0;0;0.8" keyTimes="0;0.4;0.85;1" dur="4s" begin={`${(x - 18) / 150 * 1.6}s`} repeatCount="indefinite" />
        </circle>
      ))}
      <rect x="16" y="22" width="3" height="76" rx="1.5" fill={T}>
        <animate attributeName="x" values="16;168;168;16" keyTimes="0;0.5;0.9;1" dur="4s" repeatCount="indefinite" />
      </rect>
      <g transform="translate(206 64)">
        <path d="M -22 0 A 22 22 0 0 1 22 0" fill="none" stroke={INK} strokeWidth="3" strokeLinecap="round" />
        <line x1="0" y1="0" x2="0" y2="-20" stroke={O} strokeWidth="2.4" strokeLinecap="round">
          <animateTransform attributeName="transform" type="rotate" values="38;-6;3;0;0;38" keyTimes="0;0.35;0.5;0.6;0.9;1" dur="4s" repeatCount="indefinite" />
        </line>
        <circle r="3" fill={O} />
        <text y="16" textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fill="rgba(10,37,64,0.55)">tune</text>
      </g>
    </Frame>
  );
}

/** A note curve: an octave slip is repaired, jumps stay sharp, the held note keeps its vibrato. */
function Melody() {
  const vib = Array.from({ length: 30 }, (_, i) => `L${150 + i * 2.6},${42 + Math.sin(i * 0.9) * 4}`).join(' ');
  return (
    <Frame>
      {[30, 50, 70, 90].map((y) => <line key={y} x1="14" x2="226" y1={y} y2={y} stroke="rgba(10,37,64,0.06)" />)}
      <path d={`M16 82 H64 L66 62 H112 L114 42 H150 ${vib}`} fill="none" stroke={V} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" className="draw-line" style={{ '--len': 320 }} />
      <circle cx="90" cy="22" r="4" fill={P}>
        <animate attributeName="cy" values="22;62;62;22" keyTimes="0;0.35;0.85;1" dur="3.6s" repeatCount="indefinite" />
        <animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;0.35;0.45;0.9;1" dur="3.6s" repeatCount="indefinite" />
      </circle>
      <text x="96" y="20" fontSize="8" fontFamily="JetBrains Mono" fill={P}>octave slip → fixed</text>
      <text x="226" y="112" textAnchor="end" fontSize="8" fontFamily="JetBrains Mono" fill={T}>vibrato kept</text>
    </Frame>
  );
}

/** Both engines sing every line; the better one is picked line by line. */
function Sing() {
  const pick = [0, 1, 0, 0, 1, 0];
  return (
    <Frame>
      <text x="16" y="30" fontSize="8" fontFamily="JetBrains Mono" fill={V}>RVC</text>
      <text x="16" y="56" fontSize="8" fontFamily="JetBrains Mono" fill={T}>Seed-VC</text>
      <text x="16" y="96" fontSize="8" fontFamily="JetBrains Mono" fill="rgba(10,37,64,0.55)">best</text>
      {pick.map((p, i) => {
        const x = 58 + i * 28;
        return (
          <g key={i}>
            <rect x={x} y="22" width="24" height="12" rx="4" fill={V} opacity={p === 0 ? 0.9 : 0.25} />
            <rect x={x} y="48" width="24" height="12" rx="4" fill={T} opacity={p === 1 ? 0.9 : 0.25} />
            <path d={`M${x + 12} ${p === 0 ? 36 : 62} V 84`} stroke={p === 0 ? V : T} strokeWidth="1.4" strokeDasharray="2 3" opacity="0.7" />
            <rect x={x} y="86" width="24" height="12" rx="4" fill={p === 0 ? V : T}>
              <animate attributeName="opacity" values="0;0;1;1" keyTimes="0;0.15;0.3;1" dur="3s" begin={`${i * 0.2}s`} repeatCount="indefinite" />
            </rect>
          </g>
        );
      })}
      <rect x="54" y="18" width="32" height="44" rx="6" fill="none" stroke={O} strokeWidth="1.6">
        <animate attributeName="x" values="54;82;110;138;166;194;54" dur="3s" repeatCount="indefinite" calcMode="discrete" />
      </rect>
    </Frame>
  );
}

/** The original's loud/soft shape and its breaths go back onto the new voice. */
function Expression() {
  const env = 'M16 60 C 40 30, 60 30, 80 60 C 96 78, 120 82, 140 60 C 160 34, 190 26, 224 60';
  return (
    <Frame>
      <path d={`${env} L224 60 C 190 94, 160 86, 140 60 C 120 38, 96 42, 80 60 C 60 90, 40 90, 16 60 Z`} fill="url(#exp-g)" opacity="0.55" />
      <defs>
        <linearGradient id="exp-g" x1="0" x2="1">
          <stop offset="0" stopColor={V} /><stop offset="0.5" stopColor={P} /><stop offset="1" stopColor={O} />
        </linearGradient>
      </defs>
      <path d={wave(16, 224, 60, 26, 9)} fill="none" stroke="rgba(10,37,64,0.35)" strokeWidth="1.2" />
      <text x="110" y="22" textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fill="rgba(10,37,64,0.5)">soft</text>
      {[0, 1, 2].map((i) => (
        <circle key={i} cx={104 + i * 8} cy="64" r="2.5" fill={T}>
          <animate attributeName="cy" values="64;36" dur="2.2s" begin={`${i * 0.5}s`} repeatCount="indefinite" />
          <animate attributeName="opacity" values="0;0.9;0" dur="2.2s" begin={`${i * 0.5}s`} repeatCount="indefinite" />
        </circle>
      ))}
      <text x="226" y="112" textAnchor="end" fontSize="8" fontFamily="JetBrains Mono" fill={T}>breaths · consonants</text>
    </Frame>
  );
}

/** Stems slide together into the master, then out as files. */
function Master() {
  const rows = [[V, 'vocal'], [T, 'music'], [P, 'harmony']];
  return (
    <Frame>
      {rows.map(([c, label], i) => (
        <g key={label}>
          <rect x="16" y={24 + i * 22} width="70" height="12" rx="6" fill={c} opacity="0.85">
            <animate attributeName="x" values="16;60;16" dur="3.2s" begin={`${i * 0.15}s`} repeatCount="indefinite" />
          </rect>
          <text x="16" y={20 + i * 22} fontSize="7" fontFamily="JetBrains Mono" fill="rgba(10,37,64,0.45)">{label}</text>
        </g>
      ))}
      <rect x="140" y="24" width="24" height="58" rx="8" fill="url(#m-g)" />
      <defs>
        <linearGradient id="m-g" x1="0" y1="1" x2="0" y2="0">
          <stop offset="0" stopColor={V} /><stop offset="0.6" stopColor={P} /><stop offset="1" stopColor={O} />
        </linearGradient>
      </defs>
      <text x="152" y="96" textAnchor="middle" fontSize="7.5" fontFamily="JetBrains Mono" fill="rgba(10,37,64,0.55)">master</text>
      {['WAV', 'MP3', 'MIDI', 'Reel'].map((t, i) => (
        <g key={t} transform={`translate(178 ${20 + i * 22})`}>
          <rect width="46" height="16" rx="8" fill="#ffffff" stroke="rgba(99,91,255,0.35)">
            <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.2;0.85;1" dur="3.2s" begin={`${0.3 + i * 0.2}s`} repeatCount="indefinite" />
          </rect>
          <text x="23" y="11" textAnchor="middle" fontSize="8" fontFamily="JetBrains Mono" fill={V}>
            {t}
            <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.2;0.85;1" dur="3.2s" begin={`${0.3 + i * 0.2}s`} repeatCount="indefinite" />
          </text>
        </g>
      ))}
    </Frame>
  );
}

const ARTS = { separate: Separate, restore: Restore, melody: Melody, sing: Sing, expression: Expression, master: Master };

export default function StageArt({ kind }) {
  const Art = ARTS[kind] || Separate;
  return <Art />;
}
