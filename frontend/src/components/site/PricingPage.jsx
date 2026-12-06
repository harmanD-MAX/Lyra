import React, { useState } from 'react';
import { Check, Minus, Sparkles } from 'lucide-react';
import GradientMesh from '../landing/GradientMesh';

/**
 * Subscription page (UI only, payments are not wired up yet): three plans side by side as cards,
 * then a full comparison table.
 */
const V = '#635bff';
const P = '#e5468f';
const O = '#ff8a4c';
const T = '#00a99a';

/* ---------------------------------------------------------------- pictures */
function wave(x0, x1, y, amp, cycles, phase = 0) {
  let d = '';
  for (let i = 0; i <= 60; i++) {
    const u = i / 60;
    d += `${i ? 'L' : 'M'}${(x0 + (x1 - x0) * u).toFixed(1)},${(y + Math.sin(u * Math.PI * 2 * cycles + phase) * amp * Math.sin(Math.PI * u)).toFixed(1)} `;
  }
  return d;
}

function FreeArt() {
  return (
    <svg viewBox="0 0 240 110" className="w-full h-auto" aria-hidden="true">
      <circle cx="44" cy="55" r="22" fill="#ffffff" stroke={V} strokeWidth="2" />
      <text x="44" y="60" textAnchor="middle" fontSize="13" fontWeight="700" fill={V} fontFamily="Inter, sans-serif">AS</text>
      <path d={wave(76, 222, 55, 22, 3)} fill="none" stroke={V} strokeWidth="3" strokeLinecap="round">
        <animate attributeName="opacity" values="0.5;1;0.5" dur="2.6s" repeatCount="indefinite" />
      </path>
    </svg>
  );
}

function PlusArt() {
  return (
    <svg viewBox="0 0 240 110" className="w-full h-auto" aria-hidden="true">
      {[[V, 'AS', 26], [P, 'SN', 55], [T, 'KK', 84]].map(([c, t, y]) => (
        <g key={t}>
          <circle cx="34" cy={y} r="13" fill="#ffffff" stroke={c} strokeWidth="2" />
          <text x="34" y={y + 4} textAnchor="middle" fontSize="9" fontWeight="700" fill={c} fontFamily="Inter, sans-serif">{t}</text>
        </g>
      ))}
      <path d={wave(60, 224, 42, 18, 3)} fill="none" stroke={V} strokeWidth="2.5" strokeLinecap="round" opacity="0.8" />
      <path d={wave(60, 224, 68, 18, 3, 1.2)} fill="none" stroke={P} strokeWidth="2.5" strokeLinecap="round" opacity="0.8">
        <animate attributeName="opacity" values="0.4;0.9;0.4" dur="2.4s" repeatCount="indefinite" />
      </path>
    </svg>
  );
}

function ProArt() {
  return (
    <svg viewBox="0 0 240 110" className="w-full h-auto" aria-hidden="true">
      <defs>
        <linearGradient id="pr-g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={V} /><stop offset="0.6" stopColor={P} /><stop offset="1" stopColor={O} /></linearGradient>
      </defs>
      <g transform="translate(18 24)">
        <circle cx="20" cy="20" r="20" fill="url(#pr-g)" />
        <rect x="15" y="8" width="10" height="17" rx="5" fill="none" stroke="#ffffff" strokeWidth="2" />
        <path d="M11 22 a9 9 0 0 0 18 0 M20 31 v4" fill="none" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" />
      </g>
      <path d={wave(66, 168, 55, 20, 2.5)} fill="none" stroke="url(#pr-g)" strokeWidth="3" strokeLinecap="round" />
      <g transform="translate(180 10)">
        <rect width="46" height="88" rx="10" fill="#0a2540" />
        <rect x="4" y="6" width="38" height="76" rx="7" fill="url(#pr-g)" />
        {[0, 1, 2, 3].map((i) => (
          <rect key={i} x={10 + i * 7} y="60" width="4" height="12" rx="2" fill="#ffffff" opacity="0.85">
            <animate attributeName="height" values="4;12;6;12;4" dur={`${1 + i * 0.2}s`} repeatCount="indefinite" />
          </rect>
        ))}
      </g>
    </svg>
  );
}

/* ------------------------------------------------------------------- plans */
const PLANS = [
  {
    id: 'free', name: 'Free', blurb: 'Arijit Singh on RVC, free forever.', monthly: 0, yearly: 0, Art: FreeArt,
    cta: 'Start free', lead: 'Includes',
    points: ['Arijit Singh voice', 'RVC v2 engine', 'Unlimited songs', 'Upload, record, YouTube or Spotify link', 'Voice and music separation', 'Key, BPM and snap to key', 'Voice and music mixer', 'MP3 download'],
  },
  {
    id: 'plus', name: 'Plus', blurb: 'Every voice, both engines, full studio.', monthly: 7.99, yearly: 79.9, Art: PlusArt, popular: true,
    cta: 'Choose Plus', lead: 'Everything in Free, plus',
    points: ['Sonu Nigam and KK', 'Seed-VC engine, best line wins', 'Vocal Take: tune your own singing', 'Fix this part: re-sing one line', 'Old-song restore', 'Breaths, consonants and vibrato kept', 'Harmony in key', 'Acoustic rack and mastering', 'WAV master, stems and MIDI'],
  },
  {
    id: 'pro', name: 'Pro', blurb: 'Your own voice and Instagram reels.', monthly: 14.99, yearly: 149.9, Art: ProArt,
    cta: 'Choose Pro', lead: 'Everything in Plus, plus',
    points: ['Train your own voice', 'Faster training on two GPUs', 'Your voice on any song', 'Reel Studio: paste an Instagram reel', 'Trim, split, fade and crop to 9:16', 'Text on video, export the reel'],
  },
];

const money = (v) => (v === 0 ? '$0' : `$${v.toFixed(2)}`);

const Y = true;
const N = false;
const TABLE = [
  ['Getting your song in', [
    ['Upload audio', Y, Y, Y],
    ['Record in the browser', Y, Y, Y],
    ['YouTube or Spotify link', Y, Y, Y],
    ['Songs you can make', 'Unlimited', 'Unlimited', 'Unlimited'],
    ['Saved in My Songs', Y, Y, Y],
  ]],
  ['Voices', [
    ['Arijit Singh', Y, Y, Y],
    ['Sonu Nigam', N, Y, Y],
    ['KK', N, Y, Y],
    ['Your own trained voice', N, N, Y],
  ]],
  ['Singing engines', [
    ['RVC v2 (tightest pitch, fastest)', Y, Y, Y],
    ['Seed-VC (clearest words)', N, Y, Y],
    ['Both engines, best line wins', N, Y, Y],
  ]],
  ['Clean-up and tuning', [
    ['Voice and music separation', Y, Y, Y],
    ['Key and BPM detection', Y, Y, Y],
    ['Snap to key', Y, Y, Y],
    ['Vocal Take: tune your own singing', N, Y, Y],
    ['Follow a guide song', N, Y, Y],
    ['Fix this part: re-sing one line', N, Y, Y],
    ['Old-song restore: tape speed and hiss', N, Y, Y],
    ['Breaths and consonants kept', N, Y, Y],
    ['Vibrato and sharp leaps kept', N, Y, Y],
    ['Harmony in key (third or fifth)', N, Y, Y],
  ]],
  ['Mix and sound', [
    ['Voice and music mixer', Y, Y, Y],
    ['Acoustic rack: reverb and depth', N, Y, Y],
    ['Mastering and style presets', N, Y, Y],
  ]],
  ['Downloads', [
    ['MP3', Y, Y, Y],
    ['WAV master', N, Y, Y],
    ['Stems: vocal and music', N, Y, Y],
    ['MIDI of the melody', N, Y, Y],
  ]],
  ['Your voice', [
    ['Train from a YouTube playlist or uploads', N, N, Y],
    ['Faster training on two GPUs', N, N, Y],
    ['Use your voice on any song', N, N, Y],
  ]],
  ['Reel Studio', [
    ['Paste an Instagram reel link', N, N, Y],
    ['Upload your own video', N, N, Y],
    ['Add one or more of your songs', N, N, Y],
    ['Trim, split and move clips', N, N, Y],
    ['Fade, crop to 9:16, zoom and pan', N, N, Y],
    ['Text on video', N, N, Y],
    ['Export the reel', N, N, Y],
  ]],
];

function Cell({ v, hi }) {
  if (v === true) {
    return <span className={`inline-grid place-items-center w-6 h-6 rounded-full ${hi ? 'bg-gradient-to-br from-[#635bff] to-[#e5468f]' : 'bg-[#00a99a]'}`}><Check className="w-3.5 h-3.5" style={{ color: '#ffffff' }} strokeWidth={3} /></span>;
  }
  if (v === false) return <Minus className="w-4 h-4 mx-auto text-white/25" />;
  return <span className="text-sm font-semibold text-white">{v}</span>;
}

export default function PricingPage({ onStart }) {
  const [yearly, setYearly] = useState(false);
  const [notice, setNotice] = useState('');

  const choose = (plan) => {
    if (plan.id === 'free') { onStart?.(); return; }
    setNotice(`${plan.name} is coming soon. Payments aren't open yet, so everything you use today is free.`);
  };

  return (
    <main className="relative text-white overflow-x-hidden">
      {/* header band */}
      <section className="relative pt-36 pb-16 px-4 sm:px-6 overflow-hidden">
        <div className="hero-band absolute inset-x-0 -top-[10%] h-[95%] pointer-events-none" aria-hidden="true">
          <GradientMesh className="hero-band-canvas" />
        </div>
        <div className="relative max-w-3xl mx-auto text-center">
          <span className="inline-flex items-center gap-2 h-8 px-4 rounded-full bg-[#ffffff]/80 text-xs font-semibold text-white backdrop-blur"><Sparkles className="w-3.5 h-3.5 text-[#635bff]" /> Pricing</span>
          <h1 className="mt-6 text-4xl sm:text-6xl font-bold tracking-[-0.03em] text-[#0a2540]" style={{ fontFamily: 'var(--font-display)' }}>
            Pick the plan that fits your voice.
          </h1>
          <p className="mt-5 text-lg text-[#0a2540]/75 font-medium">Unlimited songs on every plan. Start free with Arijit Singh, upgrade for every voice, both engines, your own voice and reels.</p>

          <div className="mt-8 inline-flex items-center p-1 rounded-full bg-[#ffffff]/85 shadow-[0_10px_30px_-15px_rgba(50,50,93,0.5)] backdrop-blur">
            {[['Monthly', false], ['Yearly', true]].map(([l, v]) => (
              <button key={l} type="button" onClick={() => setYearly(v)}
                className={`h-9 px-5 rounded-full text-sm font-semibold transition cursor-pointer ${yearly === v ? 'bg-[#0a2540]' : 'text-white/70 hover:text-white'}`}
                style={yearly === v ? { color: '#ffffff' } : undefined}>
                {l}{v && <span className={`ml-2 text-[10px] px-1.5 py-0.5 rounded-full ${yearly ? 'bg-[#00a99a]' : 'bg-[#00a99a]/15 text-[#00806f]'}`} style={yearly ? { color: '#ffffff' } : undefined}>2 months free</span>}
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* plan cards */}
      <section className="relative px-4 sm:px-6 pb-10">
        <div className="max-w-6xl mx-auto grid md:grid-cols-3 gap-5 items-stretch">
          {PLANS.map((p) => {
            const price = yearly ? p.yearly : p.monthly;
            const card = (
              <div className={`relative h-full rounded-[1.75rem] p-6 flex flex-col ${p.popular ? 'bg-[#ffffff]' : 'bg-[#ffffff]/80 backdrop-blur'} shadow-[0_30px_60px_-30px_rgba(50,50,93,0.45)]`}>
                {p.popular && <span className="absolute -top-3 right-6 h-6 px-3 inline-flex items-center rounded-full text-[11px] font-bold bg-gradient-to-r from-[#635bff] via-[#e5468f] to-[#ff8a4c]" style={{ color: '#ffffff' }}>Most popular</span>}
                <div className="rounded-2xl p-3 bg-gradient-to-br from-[#635bff]/10 via-[#e5468f]/8 to-[#ff8a4c]/8"><p.Art /></div>
                <h2 className="mt-5 text-2xl font-bold text-white" style={{ fontFamily: 'var(--font-display)' }}>{p.name}</h2>
                <p className="mt-1 text-sm text-white/60">{p.blurb}</p>
                <div className="mt-5 flex items-end gap-1.5">
                  <span className="text-4xl font-bold text-white" style={{ fontFamily: 'var(--font-display)' }}>{money(price)}</span>
                  <span className="pb-1.5 text-sm text-white/50">{p.monthly === 0 ? 'forever' : yearly ? '/ year' : '/ month'}</span>
                </div>
                <button type="button" onClick={() => choose(p)}
                  className={`mt-5 h-11 rounded-full text-sm font-semibold transition cursor-pointer ${p.popular ? 'bg-gradient-to-r from-[#635bff] to-[#e5468f] hover:opacity-90' : p.id === 'pro' ? 'bg-[#0a2540] hover:bg-[#635bff]' : 'bg-[#ffffff] border border-[#0a2540]/15 text-white hover:border-[#635bff] hover:text-[#635bff]'}`}
                  style={p.id !== 'free' ? { color: '#ffffff' } : undefined}>
                  {p.cta}
                </button>
                <div className="mt-6 text-xs font-semibold uppercase tracking-[0.12em] text-white/45">{p.lead}</div>
                <ul className="mt-3 space-y-2.5 text-sm">
                  {p.points.map((pt) => (
                    <li key={pt} className="flex gap-2.5 text-white/80">
                      <Check className="w-4 h-4 mt-0.5 shrink-0" style={{ color: p.popular ? P : p.id === 'pro' ? V : T }} strokeWidth={2.6} />{pt}
                    </li>
                  ))}
                </ul>
              </div>
            );
            return p.popular
              ? <div key={p.id} className="rounded-[1.9rem] p-[2px] bg-gradient-to-br from-[#635bff] via-[#e5468f] to-[#ff8a4c] md:-translate-y-3 shadow-[0_40px_80px_-30px_rgba(229,70,143,0.55)]">{card}</div>
              : <div key={p.id} className="rounded-[1.9rem] p-[1px] bg-[#ffffff]">{card}</div>;
          })}
        </div>
        {notice && (
          <div className="max-w-6xl mx-auto mt-6 rounded-2xl bg-[#0a2540] px-5 py-3 text-sm flex items-center justify-between gap-4" style={{ color: '#ffffff' }}>
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} className="text-xs opacity-70 hover:opacity-100 cursor-pointer">Close</button>
          </div>
        )}
      </section>

      {/* comparison table */}
      <section className="relative px-4 sm:px-6 py-16">
        <div className="max-w-6xl mx-auto">
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white" style={{ fontFamily: 'var(--font-display)' }}>Compare every feature</h2>
          <p className="mt-2 text-white/60">What each plan includes, line by line.</p>

          <div className="mt-8 rounded-[1.75rem] bg-[#ffffff]/85 backdrop-blur shadow-[0_30px_60px_-30px_rgba(50,50,93,0.4)] overflow-x-auto">
            <table className="w-full min-w-[640px] text-left">
              <thead className="sticky top-0">
                <tr className="border-b border-[#0a2540]/[0.08]">
                  <th className="p-5 text-sm font-semibold text-white/50 w-[44%]">Features</th>
                  {PLANS.map((p) => (
                    <th key={p.id} className={`p-5 text-center ${p.popular ? 'bg-gradient-to-b from-[#635bff]/10 to-transparent' : ''}`}>
                      <div className="text-base font-bold text-white" style={{ fontFamily: 'var(--font-display)' }}>{p.name}</div>
                      <div className="text-xs text-white/50">{p.monthly ? `${money(yearly ? p.yearly : p.monthly)}${yearly ? '/yr' : '/mo'}` : 'Free'}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {TABLE.map(([group, rows]) => (
                  <React.Fragment key={group}>
                    <tr><td colSpan={4} className="px-5 pt-6 pb-2 text-xs font-semibold uppercase tracking-[0.16em] text-[#635bff]">{group}</td></tr>
                    {rows.map(([label, ...vals]) => (
                      <tr key={label} className="border-t border-[#0a2540]/[0.05] hover:bg-[#635bff]/[0.03] transition-colors">
                        <td className="px-5 py-3.5 text-sm text-white/80">{label}</td>
                        {vals.map((v, i) => (
                          <td key={i} className={`px-5 py-3.5 text-center ${PLANS[i].popular ? 'bg-[#635bff]/[0.04]' : ''}`}><Cell v={v} hi={PLANS[i].popular} /></td>
                        ))}
                      </tr>
                    ))}
                  </React.Fragment>
                ))}
                <tr className="border-t border-[#0a2540]/[0.08]">
                  <td className="p-5" />
                  {PLANS.map((p) => (
                    <td key={p.id} className={`p-5 text-center ${p.popular ? 'bg-[#635bff]/[0.04]' : ''}`}>
                      <button type="button" onClick={() => choose(p)} className="h-9 px-4 rounded-full text-xs font-semibold bg-[#0a2540] hover:bg-[#635bff] transition cursor-pointer" style={{ color: '#ffffff' }}>{p.cta}</button>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>

          {/* small print */}
          <div className="mt-10 grid md:grid-cols-3 gap-4">
            {[
              ['Unlimited songs on every plan', 'Make as many songs as you like, even on Free. Plans add voices and tools, never song limits.'],
              ['Cancel any time', 'Plans renew each month or year until you cancel. Songs you made stay in My Songs if you change plans.'],
              ['Artist voices', 'Covers in Arijit, Sonu or KK\'s voice are for personal, non-commercial use on every plan.'],
            ].map(([t, b]) => (
              <div key={t} className="rounded-2xl bg-[#ffffff]/70 border border-[#ffffff] p-5">
                <div className="text-sm font-semibold text-white">{t}</div>
                <p className="mt-1.5 text-sm text-white/60 leading-relaxed">{b}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}
