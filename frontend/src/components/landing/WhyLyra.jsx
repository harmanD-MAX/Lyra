import React from 'react';

/**
 * "Why ReCover": what this product does that typical voice converters don't, as a bento of tiles with
 * one small animated picture each.
 */
const V = '#635bff';
const P = '#e5468f';
const T = '#00a99a';
const O = '#ff8a4c';

const wave = (x0, x1, y, amp, freq, phase = 0, step = 4) => {
  let d = '';
  for (let x = x0; x <= x1; x += step) {
    const u = (x - x0) / (x1 - x0);
    d += `${x === x0 ? 'M' : 'L'}${x},${(y + Math.sin(u * Math.PI * 2 * freq + phase) * amp * Math.sin(Math.PI * u)).toFixed(1)} `;
  }
  return d;
};

/** Sung sounds (consonants, breaths, long notes) kept as bubbles riding on a voice wave. */
function HindiArt() {
  const letters = [['c', 70, V], ['b', 170, P], ['v', 270, T], ['s', 370, O]];
  return (
    <svg viewBox="0 0 440 130" className="w-full h-auto" aria-hidden="true">
      <path d={wave(10, 430, 70, 34, 4)} fill="none" stroke="url(#why-h)" strokeWidth="3" strokeLinecap="round" />
      <defs><linearGradient id="why-h" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="0.5" stopColor={P} /><stop offset="1" stopColor={O} /></linearGradient></defs>
      {letters.map(([ch, x, c], i) => (
        <g key={ch} transform={`translate(${x} 64)`}>
          <animateTransform attributeName="transform" type="translate" values={`${x} 64;${x} 52;${x} 64`} dur="3s" begin={`${i * 0.4}s`} repeatCount="indefinite" />
          <circle r="22" fill="#ffffff" stroke={c} strokeWidth="2" />
          {ch === 'c' && <path d="M-9 -6 v12 M-3 -9 v18 M3 -4 v8 M9 -7 v14" stroke={c} strokeWidth="3" strokeLinecap="round" />}
          {ch === 'b' && <path d="M-10 2 C -5 -10, 5 -10, 10 2 M-6 6 C -2 0, 2 0, 6 6" fill="none" stroke={c} strokeWidth="2.6" strokeLinecap="round" />}
          {ch === 'v' && <path d="M-11 0 Q-8 -7 -5 0 T1 0 T7 0 T11 -2" fill="none" stroke={c} strokeWidth="2.6" strokeLinecap="round" />}
          {ch === 's' && <path d="M-10 4 L-4 -4 L2 2 L10 -8" fill="none" stroke={c} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />}
        </g>
      ))}
    </svg>
  );
}

/** Playlist rows flowing into a voice. */
function PlaylistArt() {
  return (
    <svg viewBox="0 0 220 130" className="w-full h-auto" aria-hidden="true">
      {[0, 1, 2, 3].map((i) => (
        <g key={i}>
          <rect x="12" y={18 + i * 26} width="92" height="18" rx="9" fill="#ffffff" stroke="rgba(99,91,255,0.3)">
            <animate attributeName="opacity" values="0.4;1;0.4" dur="2.4s" begin={`${i * 0.3}s`} repeatCount="indefinite" />
          </rect>
          <rect x="22" y={25 + i * 26} width={40 + (i % 2) * 18} height="4" rx="2" fill="rgba(10,37,64,0.25)" />
          <path d={`M106 ${27 + i * 26} C 134 ${27 + i * 26}, 140 65, 158 65`} fill="none" stroke={i % 2 ? P : V} strokeWidth="1.6" className="flow-dash" />
        </g>
      ))}
      <circle cx="182" cy="65" r="24" fill="url(#why-pl)" />
      <defs><linearGradient id="why-pl" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="1" stopColor={P} /></linearGradient></defs>
      <path d="M182 52 a6 6 0 0 1 6 6 v8 a6 6 0 0 1 -12 0 v-8 a6 6 0 0 1 6 -6 z M172 66 a10 10 0 0 0 20 0 M182 76 v5" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

/** A record with crackle that fades away. */
function OldSongArt() {
  const dots = Array.from({ length: 22 }, (_, i) => [40 + ((i * 47) % 150), 20 + ((i * 31) % 95)]);
  return (
    <svg viewBox="0 0 220 130" className="w-full h-auto" aria-hidden="true">
      <g transform="translate(110 65)">
        <g>
          <animateTransform attributeName="transform" type="rotate" values="0;360" dur="6s" repeatCount="indefinite" />
          <circle r="52" fill="#1f1d3a" />
          {[44, 36, 28].map((r) => <circle key={r} r={r} fill="none" stroke="rgba(255,255,255,0.12)" />)}
          <circle r="18" fill="url(#why-rec)" />
          <circle r="3" fill="#ffffff" />
          <path d="M-40 -18 A44 44 0 0 1 -18 -40" stroke="rgba(255,255,255,0.35)" strokeWidth="2" fill="none" />
        </g>
      </g>
      <defs><linearGradient id="why-rec" x1="0" x2="1"><stop offset="0" stopColor={O} /><stop offset="1" stopColor={P} /></linearGradient></defs>
      {dots.map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r="1.6" fill={O}>
          <animate attributeName="opacity" values="0.9;0;0;0.9" keyTimes="0;0.35;0.9;1" dur="3.2s" begin={`${(i % 7) * 0.2}s`} repeatCount="indefinite" />
        </circle>
      ))}
    </svg>
  );
}

/** Two engine lines; the better part of each is kept. */
function EnginesArt() {
  return (
    <svg viewBox="0 0 220 130" className="w-full h-auto" aria-hidden="true">
      <path d={wave(12, 208, 46, 16, 3)} fill="none" stroke={V} strokeWidth="2" opacity="0.35" />
      <path d={wave(12, 208, 84, 16, 3, 1)} fill="none" stroke={T} strokeWidth="2" opacity="0.35" />
      <path d={`${wave(12, 110, 46, 16, 1.5).trim()} L 112 84 ${wave(112, 208, 84, 16, 1.5, 1).replace('M', 'L')}`} fill="none" stroke="url(#why-en)" strokeWidth="3" strokeLinecap="round" strokeDasharray="420" strokeDashoffset="420">
        <animate attributeName="stroke-dashoffset" values="420;0;0;420" keyTimes="0;0.5;0.9;1" dur="4s" repeatCount="indefinite" />
      </path>
      <defs><linearGradient id="why-en" x1="0" x2="1"><stop offset="0" stopColor={V} /><stop offset="1" stopColor={T} /></linearGradient></defs>
      <text x="12" y="18" fontSize="9" fill={V} fontFamily="JetBrains Mono">RVC</text>
      <text x="12" y="122" fontSize="9" fill={T} fontFamily="JetBrains Mono">Seed-VC</text>
    </svg>
  );
}

/** A notebook cell starting a GPU. */
function GpuArt() {
  return (
    <svg viewBox="0 0 220 130" className="w-full h-auto" aria-hidden="true">
      <rect x="14" y="22" width="132" height="40" rx="12" fill="#0a2540" />
      <circle cx="34" cy="42" r="9" fill="#ffffff" />
      <path d="M31 37 L39 42 L31 47 Z" fill="#0a2540" />
      <rect x="52" y="38" width="80" height="4" rx="2" fill="rgba(255,255,255,0.5)">
        <animate attributeName="width" values="0;80;80" keyTimes="0;0.6;1" dur="3s" repeatCount="indefinite" />
      </rect>
      <g transform="translate(132 72)">
        <rect width="72" height="44" rx="10" fill="url(#why-gpu)" />
        {[0, 1, 2, 3, 4].map((i) => (
          <rect key={i} x={10 + i * 11} y="12" width="7" height="20" rx="2" fill="#ffffff" opacity="0.7">
            <animate attributeName="opacity" values="0.3;1;0.3" dur="1.2s" begin={`${i * 0.15}s`} repeatCount="indefinite" />
          </rect>
        ))}
      </g>
      <defs><linearGradient id="why-gpu" x1="0" x2="1"><stop offset="0" stopColor={T} /><stop offset="1" stopColor={V} /></linearGradient></defs>
      <path d="M80 62 C 80 90, 110 94, 132 94" fill="none" stroke={T} strokeWidth="1.6" className="flow-dash" />
    </svg>
  );
}

/** A phone playing the finished song as a reel. */
function ReelArt() {
  return (
    <svg viewBox="0 0 440 130" className="w-full h-auto" aria-hidden="true">
      {['WAV', 'MP3', 'STEMS', 'MIDI'].map((t, i) => (
        <g key={t} transform={`translate(${24 + i * 74} 50)`}>
          <rect width="62" height="30" rx="15" fill="#ffffff" stroke="rgba(99,91,255,0.3)">
            <animate attributeName="opacity" values="0.5;1;0.5" dur="2.4s" begin={`${i * 0.25}s`} repeatCount="indefinite" />
          </rect>
          <text x="31" y="19" textAnchor="middle" fontSize="11" fontFamily="JetBrains Mono" fill={V}>{t}</text>
        </g>
      ))}
      <g transform="translate(340 8)">
        <rect width="66" height="114" rx="14" fill="#0a2540" />
        <rect x="5" y="8" width="56" height="98" rx="10" fill="url(#why-reel)" />
        <path d={wave(12, 54, 60, 14, 2.5)} fill="none" stroke="#ffffff" strokeWidth="2.2">
          <animate attributeName="opacity" values="0.5;1;0.5" dur="1.6s" repeatCount="indefinite" />
        </path>
        <circle cx="33" cy="92" r="6" fill="#ffffff" />
      </g>
      <defs><linearGradient id="why-reel" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={V} /><stop offset="0.6" stopColor={P} /><stop offset="1" stopColor={O} /></linearGradient></defs>
      <path d="M318 65 L334 65" stroke={P} strokeWidth="2" className="flow-dash" />
    </svg>
  );
}

const TILES = [
  { title: 'Made for Hindi singing', body: 'Keeps the sharp consonants, breaths and soft lines that typical converters blur.', Art: HindiArt, wide: true, tint: 'from-[#635bff]/15 to-[#e5468f]/10' },
  { title: 'Your voice, from a playlist', body: 'Paste a playlist or upload your singing. No setup, no ML skills.', Art: PlaylistArt, tint: 'from-[#e5468f]/15 to-[#ff8a4c]/10' },
  { title: 'Old classics restored', body: 'Kishore and Rafi era tapes: hiss gone, back in tune.', Art: OldSongArt, tint: 'from-[#ff8a4c]/15 to-[#e5468f]/10' },
  { title: 'Two engines, best line wins', body: 'RVC and Seed-VC sing it; each line keeps the better take.', Art: EnginesArt, tint: 'from-[#00a99a]/15 to-[#635bff]/10' },
  { title: 'Runs free on a GPU', body: 'One cell on Kaggle or Colab. No servers to rent.', Art: GpuArt, tint: 'from-[#00a99a]/15 to-[#90e0ff]/15' },
  { title: 'From song to reel', body: 'Paste an Instagram reel or upload a video, put your song on it, edit and export.', Art: ReelArt, wide: true, tint: 'from-[#635bff]/12 to-[#ff8a4c]/12' },
];

export default function WhyLyra({ Reveal }) {
  return (
    <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {TILES.map((t, i) => {
        const Art = t.Art;
        return (
          <Reveal key={t.title} delay={i * 70} className={t.wide ? 'lg:col-span-2' : ''}>
            <div className={`group h-full rounded-[1.75rem] p-5 bg-gradient-to-br ${t.tint} border border-[#ffffff]/80 shadow-[0_20px_40px_-24px_rgba(50,50,93,0.35)] backdrop-blur-md transition-transform duration-500 hover:-translate-y-1 flex flex-col`}>
              <div className="flex-1 grid place-items-center"><div className={`w-full ${t.wide ? 'max-w-[440px]' : 'max-w-[240px]'}`}><Art /></div></div>
              <h3 className="mt-3 text-lg font-bold text-white" style={{ fontFamily: 'var(--font-display)' }}>{t.title}</h3>
              <p className="mt-1 text-sm text-white/60">{t.body}</p>
            </div>
          </Reveal>
        );
      })}
    </div>
  );
}
