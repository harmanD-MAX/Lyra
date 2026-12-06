import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight, AudioWaveform, ChevronDown, Download, FileMusic, Layers, Mic2, Music4,
  Scissors, Sparkles, Wand2, Waves, SlidersHorizontal, Gauge, Compass,
  Zap, Cpu, CheckCircle2, BarChart3, Info, Check
} from 'lucide-react';
import LyraLogo from './LyraLogo';
import Glyph3D from './three/Glyph3D';
import SoundWaves from './SoundWaves';
import GradientMesh from './landing/GradientMesh';
import QualityRadar from './landing/QualityRadar';
import WhyLyra from './landing/WhyLyra';
import EngineArt from './landing/EngineArt';
import CleanArt from './landing/CleanArt';
import VocalTakeArt from './landing/VocalTakeArt';
import ReelArt from './landing/ReelArt';

const GOLD = '#635bff';

/** Stripe-style arrow: the stem slides in and the head moves right on hover. */
const ArrowGlyph = () => (
  <svg className="arrow-glyph" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
    <path className="arrow-stem" d="M0 5h7" />
    <path className="arrow-head" d="M1 1l4 4-4 4" />
  </svg>
);
const TEAL = '#00a99a';

/* ---------------------------------------------------------------------------
 * Motion helpers
 * ------------------------------------------------------------------------- */

const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/** Fade/slide children in when they scroll into view. */
function Reveal({ children, delay = 0, className = '', as: Tag = 'div' }) {
  const ref = useRef(null);
  const [shown, setShown] = useState(prefersReducedMotion);
  useEffect(() => {
    const el = ref.current;
    if (!el || shown) return undefined;
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setShown(true); io.disconnect(); }
    }, { threshold: 0.15 });
    io.observe(el);
    return () => io.disconnect();
  }, [shown]);
  return (
    <Tag
      ref={ref}
      className={`transition-all duration-[900ms] ease-[cubic-bezier(.2,.7,.2,1)] ${shown ? 'opacity-100 translate-y-0 blur-0' : 'opacity-0 translate-y-8 blur-[2px]'} ${className}`}
      style={{ transitionDelay: `${delay}ms` }}
    >
      {children}
    </Tag>
  );
}

/** Headline whose words rise into place one after another (Stripe-style). */
function RiseWords({ text, delay = 0, step = 70, className = '' }) {
  return text.split(' ').map((w, i) => (
    <React.Fragment key={i}>
      <span className="rise-word-wrap">
        <span className={`rise-word ${className}`} style={{ animationDelay: `${delay + i * step}ms` }}>{w}</span>
      </span>{' '}
    </React.Fragment>
  ));
}

/** Number that counts up when it scrolls into view. */
function CountUp({ to, decimals = 0, duration = 1400, suffix = '' }) {
  const ref = useRef(null);
  const [val, setVal] = useState(prefersReducedMotion() ? to : 0);
  useEffect(() => {
    const el = ref.current;
    if (!el || prefersReducedMotion()) return undefined;
    let raf = 0;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const t0 = performance.now();
      const tick = (now) => {
        const k = Math.min(1, (now - t0) / duration);
        setVal(to * (1 - Math.pow(1 - k, 3)));
        if (k < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    }, { threshold: 0.4 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [to, duration]);
  return <span ref={ref}>{val.toFixed(decimals)}{suffix}</span>;
}

/** Card that tilts toward the cursor with a moving glare. */
function TiltCard({ children, className = '', glow = GOLD, onClick }) {
  const ref = useRef(null);
  const onMove = (e) => {
    const el = ref.current;
    if (!el || prefersReducedMotion()) return;
    const r = el.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    el.style.setProperty('--rx', `${(0.5 - y) * 10}deg`);
    el.style.setProperty('--ry', `${(x - 0.5) * 12}deg`);
    el.style.setProperty('--gx', `${x * 100}%`);
    el.style.setProperty('--gy', `${y * 100}%`);
  };
  const onLeave = () => {
    const el = ref.current;
    if (!el) return;
    el.style.setProperty('--rx', '0deg');
    el.style.setProperty('--ry', '0deg');
  };
  return (
    <div
      ref={ref}
      onMouseMove={onMove}
      onMouseLeave={onLeave}
      onClick={onClick}
      className={`tilt-card group relative rounded-3xl border border-white/10 bg-white/[0.03] overflow-hidden ${onClick ? 'cursor-pointer' : ''} ${className}`}
      style={{ '--glow': glow }}
    >
      <div className="tilt-glare pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-500" />
      {children}
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * Interactive pitch-correction demo (illustrative, same idea as melody.py)
 * ------------------------------------------------------------------------- */

const DEMO_NOTES = [60, 62, 64, 67, 64, 62, 60];
const DEMO_FPS = 60;

function buildDemoCurve() {
  const offsets = [0.38, -0.42, 0.27, -0.33, 0.41, -0.22, 0.3];
  const pts = [];
  DEMO_NOTES.forEach((n, i) => {
    const len = 52;
    for (let k = 0; k < len; k++) {
      const t = k / DEMO_FPS;
      const drift = 0.22 * Math.sin(2 * Math.PI * 1.3 * t + i);
      const wobble = 0.12 * Math.sin(2 * Math.PI * 11 * t + i * 2) + 0.06 * Math.sin(2 * Math.PI * 17 * t);
      pts.push({ note: n, i, k, len, raw: n + offsets[i] + drift + wobble });
    }
  });
  return pts;
}

function correctDemo(pts, strength, steadiness, vibrato) {
  return pts.map((p) => {
    const t = p.k / DEMO_FPS;
    const edge = Math.min(1, p.k / 6, (p.len - 1 - p.k) / 6);
    const centre = p.note + [0.38, -0.42, 0.27, -0.33, 0.41, -0.22, 0.3][p.i];
    const dev = p.raw - centre;
    const steadied = centre + dev * (1 - steadiness * 0.95 * edge);
    const snapped = steadied + (p.note - centre) * strength;
    const vib = vibrato * 0.3 * Math.max(0, Math.min(1, (t - 0.25) / 0.25)) * Math.sin(2 * Math.PI * 5.5 * Math.max(0, t - 0.25));
    return snapped + vib * edge;
  });
}

function PitchDemo() {
  const [strength, setStrength] = useState(0.85);
  const [steadiness, setSteadiness] = useState(0.6);
  const [vibrato, setVibrato] = useState(0.4);
  const [showRaw, setShowRaw] = useState(true);
  const pts = useMemo(() => buildDemoCurve(), []);
  const corrected = useMemo(() => correctDemo(pts, strength, steadiness, vibrato), [pts, strength, steadiness, vibrato]);

  const W = 760, H = 300, lo = 58.5, hi = 68.5;
  const KEY = 64;
  const x = (i) => KEY + 10 + (i / (pts.length - 1)) * (W - KEY - 14);
  const y = (m) => H - ((m - lo) / (hi - lo)) * H;
  const path = (vals) => vals.map((v, i) => {
    const gap = i > 0 && pts[i].i !== pts[i - 1].i;
    return `${i === 0 || gap ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  }).join(' ');
  const cents = (vals) => {
    const s = vals.reduce((a, v, i) => a + Math.abs(v - pts[i].note), 0) / vals.length;
    return Math.round(s * 100);
  };

  return (
    <div className="grid lg:grid-cols-[1fr_280px] gap-6">
      <div className="relative rounded-3xl border border-[#ffffff]/80 bg-gradient-to-br from-[#ffffff]/75 to-[#f1efff]/60 backdrop-blur p-4 sm:p-6 overflow-hidden shadow-[0_30px_60px_-30px_rgba(50,50,93,0.35)]">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <span className="text-sm font-semibold text-white">Your melody</span>
          <div className="flex items-center gap-4 text-xs font-medium text-white/60">
            {showRaw && <span className="inline-flex items-center gap-1.5"><span className="w-4 border-t-2 border-dotted border-[#fb7185]" /> You</span>}
            <span className="inline-flex items-center gap-1.5"><span className="w-4 h-1 rounded-full bg-gradient-to-r from-[#635bff] to-[#e5468f]" /> Lyra</span>
            <span className="rounded-full bg-[#00a99a]/12 text-[#00806f] px-2.5 py-1 font-semibold">{Math.max(0, 100 - cents(corrected))}% in tune</span>
          </div>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto">
          <defs>
            <linearGradient id="demo-g" x1="0" x2="1"><stop offset="0" stopColor="#635bff" /><stop offset="0.6" stopColor="#e5468f" /><stop offset="1" stopColor="#ff8a4c" /></linearGradient>
          </defs>
          <filter id="demo-sh" x="-10%" y="-60%" width="120%" height="220%"><feDropShadow dx="0" dy="3" stdDeviation="4" floodColor="#32325d" floodOpacity="0.14" /></filter>
          {/* piano keys */}
          {Array.from({ length: 10 }, (_, k) => 59 + k).filter((m) => ![1, 3, 6, 8, 10].includes(m % 12)).map((m) => (
            <line key={m} x1={KEY + 4} x2={W} y1={y(m)} y2={y(m)} stroke="rgba(99,91,255,0.07)" />
          ))}
          <rect x="0" y="0" width={KEY} height={H} rx="8" fill="#ffffff" stroke="rgba(10,37,64,0.1)" />
          {Array.from({ length: 10 }, (_, k) => 59 + k).filter((m) => [4, 11].includes(m % 12)).map((m) => (
            <line key={m} x1="0" x2={KEY} y1={y(m + 0.5)} y2={y(m + 0.5)} stroke="rgba(10,37,64,0.12)" />
          ))}
          {Array.from({ length: 10 }, (_, k) => 59 + k).filter((m) => [1, 3, 6, 8, 10].includes(m % 12)).map((m) => (
            <rect key={m} x="0" y={y(m) - H / (hi - lo) * 0.3} width={KEY * 0.62} height={H / (hi - lo) * 0.6} rx="4" fill="#0a2540" />
          ))}
          {/* the notes of the melody */}
          {Object.values(pts.reduce((acc, p, k) => { (acc[p.i] ||= { note: p.note, a: k, b: k }).b = k; return acc; }, {})).map((n) => (
            <rect key={n.a} x={x(n.a)} y={y(n.note) - 9} width={x(n.b) - x(n.a)} height="18" rx="9" fill="#ffffff" filter="url(#demo-sh)" />
          ))}
          {showRaw && <path d={path(pts.map((p) => p.raw))} fill="none" stroke="rgba(251,113,133,0.6)" strokeWidth="2" strokeDasharray="1 5" strokeLinecap="round" />}
          <path d={path(corrected)} fill="none" stroke="url(#demo-g)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" style={{ filter: 'drop-shadow(0 4px 8px rgba(229,70,143,0.35))', transition: 'd 300ms ease' }} />
        </svg>
      </div>
      <div className="flex flex-col gap-3">
        {[
          ['Correction', strength, setStrength, 'How firmly notes land on the scale'],
          ['Steadiness', steadiness, setSteadiness, 'Removes shaky drift, keeps vibrato'],
          ['Vibrato bloom', vibrato, setVibrato, 'Adds trained-singer vibrato to long notes'],
        ].map(([label, val, set, hint]) => (
          <label key={label} className="block rounded-2xl bg-[#ffffff]/85 border border-[#ffffff] p-4 shadow-[0_16px_32px_-20px_rgba(50,50,93,0.45)] backdrop-blur">
            <div className="flex items-baseline justify-between mb-2">
              <span className="text-sm font-semibold text-white">{label}</span>
              <span className="text-xl font-bold bg-gradient-to-r from-[#635bff] to-[#e5468f] bg-clip-text text-transparent" style={{ fontFamily: 'var(--font-display)' }}>{Math.round(val * 100)}%</span>
            </div>
            <input type="range" min="0" max="1" step="0.01" value={val} onChange={(e) => set(parseFloat(e.target.value))} className="lyra-range w-full" />
            <span className="text-xs text-white/50">{hint}</span>
          </label>
        ))}
        <button type="button" onClick={() => setShowRaw((v) => !v)} className="mt-auto text-sm font-semibold rounded-full bg-[#0a2540] px-4 py-3 hover:bg-[#635bff] transition cursor-pointer" style={{ color: '#ffffff' }}>
          {showRaw ? 'Hide' : 'Show'} original take
        </button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * Section heading used across the page
 * ------------------------------------------------------------------------- */
function SectionHead({ eyebrow, icon: Icon, color = GOLD, title, children, center = false }) {
  return (
    <Reveal className={center ? 'text-center' : ''}>
      <div className="eyebrow" style={{ color }}>
        {Icon && <Icon className="w-3.5 h-3.5" />} {eyebrow}
      </div>
      <h2 className={`mt-4 text-3xl sm:text-5xl font-bold tracking-tight leading-[1.06] max-w-3xl ${center ? 'mx-auto' : ''}`} style={{ fontFamily: 'var(--font-display)' }}>
        {title}
      </h2>
      {children && (
        <p className={`mt-4 text-base sm:text-lg text-white/60 max-w-2xl leading-relaxed ${center ? 'mx-auto' : ''}`}>{children}</p>
      )}
    </Reveal>
  );
}

/* ---------------------------------------------------------------------------
 * Feature ribbon (replaces the old text marquee)
 * ------------------------------------------------------------------------- */
const RIBBON = [
  [Scissors, 'RoFormer separation', GOLD],
  [Waves, 'Old-song restore', TEAL],
  [Mic2, 'Seed-VC & RVC v2', GOLD],
  [Sparkles, 'Best engine per line', TEAL],
  [AudioWaveform, 'Breaths & consonants kept', GOLD],
  [Music4, 'Vibrato & sharp leaps', TEAL],
  [Cpu, 'Train Seed-VC on any voice', GOLD],
  [Mic2, 'Your own voice', TEAL],
  [Wand2, 'Harmony in key', GOLD],
  [SlidersHorizontal, 'Acoustic rack', TEAL],
  [Layers, 'Vocal & music stems', GOLD],
  [Download, 'Reel Studio', TEAL],
];

function FeatureRibbon() {
  const items = [...RIBBON, ...RIBBON];
  return (
    <div className="relative py-6 border-y border-white/[0.06] bg-gradient-to-b from-white/[0.015] to-transparent">
      <div className="ribbon">
        <div className="ribbon-track">
          {items.map(([Icon, label, c], i) => (
            <span key={i} className="ribbon-pill" aria-hidden={i >= RIBBON.length}>
              <i style={{ color: c }}><Icon /></i>
              {label}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * Benchmarks
 * ------------------------------------------------------------------------- */
function BenchmarkSection() {
  return (
    <section id="benchmarks" className="relative py-24 sm:py-28 px-4 sm:px-6">
      <div className="max-w-6xl mx-auto">
        <SectionHead eyebrow="Output quality" icon={BarChart3} color={TEAL} title={<>How your song <span className="font-accent text-[#00a99a]">comes out.</span></>} />
        <div className="mt-10"><QualityRadar /></div>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------
 * How to use — mirrors the studio as it is today
 * ------------------------------------------------------------------------- */
const GUIDE = [
  {
    art: 'mode', title: 'Choose a mode',
    body: 'Fix your own take, or re-sing any song in another voice.',
    where: 'Studio → mode switch',
  },
  {
    art: 'source', title: 'Add your audio',
    body: 'Record, upload, or paste a YouTube or Spotify link.',
    where: 'Studio → source tabs',
  },
  {
    art: 'voice', title: 'Pick voice & engine',
    body: 'Arijit, Sonu, KK, or your own trained voice.',
    where: 'Studio → voice & engine',
  },
  {
    art: 'tune', title: 'Fix pitch',
    body: 'In tune, with vibrato and breaths kept.',
    where: 'Fix Pitch switch · Fix this part',
  },
  {
    art: 'mix', title: 'Listen & mix',
    body: 'Solo vocal, music, and a simple mixer.',
    where: 'Player → stems · rack',
  },
  {
    art: 'export', title: 'Export & keep',
    body: 'Download, or make a reel. Saved in My Songs.',
    where: 'Player → export · Create reel',
  },
];

function GuideSection() {
  return (
    <section id="guide" className="relative py-24 sm:py-32 px-4 sm:px-6 overflow-hidden">
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_0%,rgba(99,91,255,0.07),transparent_60%)] pointer-events-none" />
      <div className="relative max-w-6xl mx-auto">
        <SectionHead eyebrow="How to use Lyra" icon={Compass} title={<>From first take to <span className="font-accent text-[#635bff]">finished master.</span></>}>
          Six steps, one screen.
        </SectionHead>

        <div className="mt-14 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {GUIDE.map((g, i) => {
            return (
              <Reveal key={g.title} delay={i * 80}>
                <div className="group panel !rounded-3xl p-5 h-full flex flex-col hover:border-white/20 transition-colors">
                  <div className="transition-transform duration-500 group-hover:-translate-y-1"><CleanArt kind={g.art} /></div>
                  <div className="mt-5 flex items-center gap-3">
                    <span className="font-mono text-xs text-[#635bff]">0{i + 1}</span>
                    <h3 className="text-lg font-semibold text-white">{g.title}</h3>
                  </div>
                  <p className="mt-2 text-sm text-white/60 leading-relaxed flex-1">{g.body}</p>
                  <div className="mt-4 pt-3 border-t border-white/[0.06] text-[11px] font-mono text-white/40">{g.where}</div>
                </div>
              </Reveal>
            );
          })}
        </div>

      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------
 * Engines
 * ------------------------------------------------------------------------- */
const ENGINES = [
  {
    name: 'Seed-VC', tag: 'Diffusion · 44.1 kHz', color: TEAL,
    body: 'Clearest words. Trains on any voice, even yours.',
    points: ['Clear Hindi words and soft lines', 'Train it on your own voice'],
  },
  {
    name: 'RVC v2', tag: 'Retrieval · 40 / 48 kHz', color: GOLD,
    body: 'Fastest, with the tightest pitch.',
    points: ['Rock-solid pitch', 'Arijit, Sonu and KK built in'],
  },
];

function EnginesSection() {
  return (
    <section id="engines" className="relative py-24 sm:py-32 px-4 sm:px-6 border-t border-white/[0.05]">
      <div className="max-w-6xl mx-auto">
        <SectionHead eyebrow="Two engines" icon={Cpu} color={TEAL} title="Pick the engine for the song.">
          Or use both: the better line wins.
        </SectionHead>
        <div className="mt-12 grid md:grid-cols-2 gap-5">
          {ENGINES.map((e, i) => (
            <Reveal key={e.name} delay={i * 120}>
              <div className="panel !rounded-3xl p-7 h-full relative overflow-hidden">
                <div className="absolute -top-20 -right-20 w-56 h-56 rounded-full blur-3xl opacity-25" style={{ background: e.color }} />
                <div className="relative -mx-2 mb-4 rounded-2xl p-3 bg-gradient-to-br from-[#ffffff]/70 to-[#ffffff]/30 border border-[#ffffff]/80">
                  <EngineArt engine={e.name} />
                </div>
                <div className="relative flex items-center justify-between">
                  <h3 className="text-2xl font-bold text-white">{e.name}</h3>
                  <span className={`chip ${e.color === TEAL ? 'chip-teal' : 'chip-gold'}`}>{e.tag}</span>
                </div>
                <p className="relative mt-4 text-sm text-white/65 leading-relaxed">{e.body}</p>
                <ul className="relative mt-6 space-y-2.5">
                  {e.points.map((p) => (
                    <li key={p} className="flex items-center gap-2.5 text-sm text-white/80">
                      <span className="w-5 h-5 rounded-full grid place-items-center" style={{ background: `${e.color}22` }}>
                        <Check className="w-3 h-3" style={{ color: e.color }} />
                      </span>
                      {p}
                    </li>
                  ))}
                </ul>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------
 * Voices & Pipeline Data
 * ------------------------------------------------------------------------- */
const VOICES = [
  { key: 'arijit_singh', name: 'Arijit Singh', tag: 'Soulful • warm chest voice', style: 'Meend glides, delayed vibrato bloom', color: GOLD, colorB: '#ff8a5c', rate: 5.15 },
  { key: 'sonu_nigam', name: 'Sonu Nigam', tag: 'Classical • crystal high register', style: 'Harkat & murki on note changes', color: TEAL, colorB: '#7aa2ff', rate: 5.95 },
  { key: 'kk', name: 'KK', tag: 'Rock & soul • belting power', style: 'Straight-tone push, late vibrato', color: '#e5468f', colorB: '#a78bfa', rate: 5.75 },
];

const PIPELINE = [
  { icon: Scissors, title: 'Separate', body: 'Voice pulled cleanly from the music.', art: 'separate' },
  { icon: Waves, title: 'Restore', body: 'Old songs: hiss gone, back in tune.', art: 'restore' },
  { icon: Music4, title: 'Melody engine', body: 'In key, with leaps and vibrato kept.', art: 'melody' },
  { icon: Mic2, title: 'Sing', body: 'Two engines; the better line wins.', art: 'sing' },
  { icon: AudioWaveform, title: 'Expression', body: 'Soft parts, breaths and words kept.', art: 'expression' },
  { icon: Layers, title: 'Master & share', body: 'Master, stems, MIDI, and reels.', art: 'master' },
];

const FAQ = [
  ['I can\'t sing. Will this actually help?', 'Yes — that\'s what Vocal Take mode is for. Record or upload your take; Lyra moves your notes onto the scale, steadies wobble and keeps your vibrato and breaths. Then keep your own voice, in tune, or hand it to a singer.'],
  ['Can Lyra sing songs in my own voice?', 'Yes. On the song page pick "Your voice", upload 15-30 minutes of your singing (or a YouTube playlist of it) and Lyra trains Seed-VC on it once. After that, convert any song into your voice.'],
  ['Which engine should I pick?', 'RVC v2 for the tightest pitch and fastest renders. Seed-VC for the clearest Hindi words and the most natural soft lines. When a voice has both, Lyra can sing with both and keep the better version of every line.'],
  ['How long does training a voice take?', 'Seed-VC training on one singer takes about 4.5 hours on one Kaggle T4 GPU, or roughly 2.5 hours on both GPUs of a T4 x2. It is done once per voice, saves progress every 500 steps and continues after a restart.'],
  ['Does it work on old Kishore Kumar or Rafi songs?', 'Old recordings are detected automatically. Lyra corrects the tape speed, removes hiss, uses a second separation model for a cleaner vocal and matches the new voice to the old sound.'],
  ['What do I get after a render?', 'A mastered song (WAV and MP3), the solo vocal, the instrumental, stems and MIDI. Rebalance in the Acoustic rack, re-sing a part with Fix this part, or put the song on a video in Reel Studio.'],
  ['Which hardware do I need?', 'An NVIDIA GPU (Kaggle or Colab work well; Kaggle T4 x2 is best for training) or an Apple Silicon Mac. It also runs on a CPU, just much slower.'],
  ['Is it OK to use famous voices?', 'Lyra is a personal, for-fun project. Voice likeness is protected in many places, so keep celebrity-voice renders private and don\'t publish or monetise them. Your own voice is always yours to use.'],
];

/* ---------------------------------------------------------------------------
 * Main Landing Page Component
 * ------------------------------------------------------------------------- */
export default function LandingPage({ onLaunchStudio }) {
  const [openFaq, setOpenFaq] = useState(0);

  const launch = (model, opts) => onLaunchStudio && onLaunchStudio(model, opts);

  return (
    <main className="relative text-white overflow-x-hidden">
      {/* ================================================================ HERO */}
      <section id="hero" className="relative min-h-[100svh] flex items-center overflow-hidden pt-28 pb-20 px-4 sm:px-6">
        {/* flowing gradient band with a slanted lower edge */}
        <div className="hero-band absolute inset-x-0 -top-[10%] h-[78%] pointer-events-none" aria-hidden="true">
          <GradientMesh className="hero-band-canvas" />
        </div>
        <div className="hero-grid absolute inset-0 opacity-50" />

        <div className="relative z-10 max-w-7xl mx-auto w-full grid lg:grid-cols-[1fr_1.05fr] gap-12 lg:gap-6 items-center">
          <div className="text-center lg:text-left">

            <h1 className="text-[2.6rem] sm:text-6xl lg:text-7xl font-bold tracking-[-0.035em] leading-[1.04] text-[#0a2540] hero-burn" style={{ fontFamily: 'var(--font-display)' }}>
              <RiseWords text="Sing it your way." delay={150} /><br />
              <RiseWords text="Hear it" delay={450} />
              <span className="rise-word-wrap"><span className="rise-word" style={{ animationDelay: '600ms' }}>perfected.</span></span>
            </h1>

            <Reveal delay={700}>
              <p className="mx-auto lg:mx-0 mt-6 max-w-xl text-base sm:text-lg text-[#0a2540]/80 leading-relaxed font-medium">
                Lyra tunes your take, then sings it back in your own voice — or as Arijit Singh, Sonu Nigam or KK in studio-mastered audio.
              </p>
            </Reveal>


            <Reveal delay={1000}>
              <div className="mt-9 grid grid-cols-3 gap-3 max-w-lg mx-auto lg:mx-0">
                {[[2, 'Singing engines', 'from-[#635bff] to-[#8f88ff]'], [3, 'Singers + your voice', 'from-[#e5468f] to-[#ff8a4c]'], [4, 'Stems per song', 'from-[#00a99a] to-[#635bff]']].map(([n, l, g]) => (
                  <div key={l} className="text-left rounded-2xl bg-[#ffffff]/85 border border-[#ffffff] p-4 shadow-[0_18px_36px_-20px_rgba(50,50,93,0.45)] backdrop-blur transition-transform hover:-translate-y-1">
                    <div className={`text-3xl font-bold bg-gradient-to-r ${g} bg-clip-text text-transparent`} style={{ fontFamily: 'var(--font-display)' }}><CountUp to={n} duration={1100} /></div>
                    <div className="mt-1 text-xs font-medium text-white/65 leading-snug">{l}</div>
                  </div>
                ))}
              </div>
            </Reveal>
          </div>

          <Reveal delay={300}>
            {/* flowing voice lines (the same family as the login page, richer here) */}
            <div className="relative w-full max-w-[600px] mx-auto aspect-[6/5]">
              <div className="absolute inset-[18%] rounded-full bg-[#ffffff]/30 blur-3xl pointer-events-none" />
              <SoundWaves variant="hero" className="absolute inset-0" />
            </div>
          </Reveal>
        </div>

        <button
          type="button"
          onClick={() => document.getElementById('guide')?.scrollIntoView({ behavior: 'smooth' })}
          className="absolute bottom-5 left-1/2 -translate-x-1/2 text-white/40 hover:text-white/80 transition cursor-pointer"
          aria-label="Scroll down"
        >
          <ChevronDown className="w-6 h-6 animate-bounce" />
        </button>
      </section>

      <FeatureRibbon />

      {/* ============================================================ WHY LYRA */}
      <section id="why" className="relative py-24 sm:py-28 px-4 sm:px-6">
        <div className="max-w-6xl mx-auto">
          <SectionHead eyebrow="Why Lyra" icon={Sparkles} title={<>What makes Lyra <span className="font-accent text-[#635bff]">different.</span></>} />
          <div className="mt-10"><WhyLyra Reveal={Reveal} /></div>
        </div>
      </section>

      <GuideSection />

      <BenchmarkSection />

      {/* =============================================================== DEMO */}
      <section id="demo" className="relative py-24 sm:py-32 px-4 sm:px-6 border-t border-white/[0.05]">
        <div className="max-w-6xl mx-auto">
          <SectionHead eyebrow="Play with it" icon={SlidersHorizontal} color={TEAL} title="Drag the sliders. Watch a shaky take become a melody." />
          <Reveal delay={150} className="mt-12">
            <PitchDemo />
          </Reveal>
        </div>
      </section>

      {/* ============================================================ MY VOICE */}
      <section id="myvoice" className="relative py-24 sm:py-32 px-4 sm:px-6 overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_80%_50%,rgba(99,91,255,0.08),transparent_60%)]" />
        <div className="relative max-w-6xl mx-auto grid lg:grid-cols-2 gap-14 items-center">
          <div>
            <SectionHead eyebrow="Vocal Take mode" icon={Mic2} title="For people who love singing more than they're good at it." />
            <div className="mt-10 space-y-6">
              {[
                ['01', 'Sing your take', 'Record or upload. Tuned the moment it lands.'],
                ['02', 'Compare', 'Fixed or raw: keep what sounds like you.'],
                ['03', 'Choose who sings', 'Your voice, in tune, or a singer.'],
              ].map(([n, t, b], i) => (
                <Reveal key={n} delay={i * 120}>
                  <div className="flex gap-5 group">
                    <span className="font-mono text-sm pt-1" style={{ color: GOLD }}>{n}</span>
                    <div className="border-l border-white/10 pl-5 group-hover:border-[#635bff]/60 transition-colors">
                      <h3 className="text-lg font-semibold">{t}</h3>
                      <p className="text-white/60 mt-1 leading-relaxed">{b}</p>
                    </div>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>

          <Reveal delay={200}>
            <div className="relative rounded-[2rem] p-4 sm:p-6 bg-gradient-to-br from-[#635bff]/12 via-[#e5468f]/8 to-[#ff8a4c]/10 border border-[#ffffff]/80">
              <VocalTakeArt />
            </div>
          </Reveal>
        </div>
      </section>

      {/* ============================================================ REELS */}
      <section id="reels" className="relative py-24 sm:py-28 px-4 sm:px-6 overflow-hidden">
        <div className="relative max-w-6xl mx-auto grid lg:grid-cols-[1fr_1.1fr] gap-14 items-center">
          <div>
            <SectionHead eyebrow="Reel Studio" icon={Sparkles} color="#e5468f" title={<>Your song, on any <span className="font-accent text-[#e5468f]">reel.</span></>} />
            <p className="mt-5 text-white/60 text-lg max-w-md">Paste an Instagram reel link or upload a video, then drop the song you made in Lyra onto it.</p>
            <div className="mt-8 grid grid-cols-2 gap-3 max-w-md">
              {[
                ['Paste or upload', 'Instagram reel link or your own video'],
                ['Add your songs', 'Any song you made, or several'],
                ['Edit the video', 'Trim, split, move, fade, crop to 9:16'],
                ['Text & export', 'Captions on top, then save the reel'],
              ].map(([t, b], i) => (
                <Reveal key={t} delay={i * 80}>
                  <div className="h-full rounded-2xl bg-[#ffffff]/80 border border-[#ffffff] p-4 shadow-[0_16px_32px_-22px_rgba(50,50,93,0.45)]">
                    <div className="text-sm font-semibold text-white">{t}</div>
                    <div className="mt-1 text-xs text-white/55 leading-relaxed">{b}</div>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
          <Reveal delay={150}>
            <div className="rounded-[2rem] p-4 sm:p-6 bg-gradient-to-br from-[#e5468f]/12 via-[#ff8a4c]/10 to-[#635bff]/12 border border-[#ffffff]/80">
              <ReelArt />
            </div>
          </Reveal>
        </div>
      </section>

      <EnginesSection />

      {/* ============================================================ PIPELINE */}
      <section id="features" className="relative py-24 sm:py-32 px-4 sm:px-6">
        <div className="max-w-6xl mx-auto">
          <SectionHead eyebrow="Under the hood" icon={Layers} color={TEAL} title="Six steps inside every render." />

          <div className="mt-14 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {PIPELINE.map((s, i) => (
              <Reveal key={s.title} delay={i * 100}>
                <TiltCard className="h-full" glow={i % 2 ? TEAL : GOLD}>
                  <div className="relative h-full flex flex-col p-5 gap-4">
                    <div className="transition-transform duration-500 group-hover:-translate-y-1"><CleanArt kind={s.art} /></div>
                    <div className="flex items-center gap-3">
                      <span className="w-9 h-9 rounded-xl grid place-items-center bg-[#ffffff]/80 border border-white/10">
                        <s.icon className="w-4 h-4" style={{ color: i % 2 ? TEAL : GOLD }} />
                      </span>
                      <h3 className="text-lg font-semibold text-white">{s.title}</h3>
                      <span className="ml-auto font-mono text-xs text-white/40">0{i + 1}</span>
                    </div>
                    <p className="text-sm text-white/60 leading-relaxed">{s.body}</p>
                  </div>
                </TiltCard>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ============================================================== VOICES */}
      <section id="models" className="relative py-24 sm:py-32 px-4 sm:px-6">
        <div className="max-w-6xl mx-auto">
          <SectionHead eyebrow="Voices" icon={Mic2} title={<>Three legends. <span className="font-accent text-[#635bff]">And you.</span></>} />
          <div className="mt-14 grid md:grid-cols-2 lg:grid-cols-4 gap-5">
            {VOICES.map((v, i) => (
              <Reveal key={v.key} delay={i * 100}>
                <TiltCard className="h-[420px]" glow={v.color} onClick={() => launch(v.key, { mode: 'convert' })}>
                  <Glyph3D kind="voice" colorA={v.color} colorB={v.colorB} rate={v.rate} tilt={0.55} zoom={1.0} className="absolute inset-x-0 top-10 h-52 opacity-85 group-hover:opacity-100 transition-opacity" />
                  <div className="absolute inset-0 bg-gradient-to-t from-black via-black/50 to-transparent pointer-events-none" />
                  <div className="relative h-full p-6 flex flex-col">
                    <div className="mt-auto">
                      <h3 className="text-2xl font-bold" style={{ fontFamily: "var(--font-display)" }}>{v.name}</h3>
                      <p className="text-sm mt-1" style={{ color: v.color }}>{v.tag}</p>
                      <p className="text-sm text-white/55 mt-3 min-h-[2.5rem]">{v.style}</p>
                      <span className="mt-5 inline-flex items-center gap-1.5 text-sm text-white/80 group-hover:gap-3 transition-all">Use this voice <ArrowRight className="w-4 h-4" /></span>
                    </div>
                  </div>
                </TiltCard>
              </Reveal>
            ))}
            <Reveal delay={300}>
              <TiltCard className="h-[420px]" glow="#a78bfa" onClick={() => launch(undefined, { mode: 'convert' })}>
                <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_25%,rgba(167,139,250,0.18),transparent_60%)]" />
                <div className="relative h-full p-6 flex flex-col">
                  <div className="relative h-48 shrink-0 -mx-6">
                    <SoundWaves variant="hero" className="absolute inset-0" />
                    <div className="absolute inset-0 grid place-items-center">
                      <div className="pulse-ring w-12 h-12 rounded-full grid place-items-center border border-[#a78bfa]/50 bg-[#ffffff]/80 backdrop-blur">
                        <Mic2 className="w-5 h-5 text-[#7c5ce0]" />
                      </div>
                    </div>
                  </div>
                  <div className="mt-auto pt-6">
                    <h3 className="text-2xl font-bold" style={{ fontFamily: "var(--font-display)" }}>Your voice</h3>
                    <p className="text-sm mt-1 text-[#7c5ce0]">Seed-VC trained on your singing</p>
                    <p className="text-sm text-white/55 mt-3">Upload your singing or a playlist once, then convert any song into your own voice.</p>
                    <span className="mt-5 inline-flex items-center gap-1.5 text-sm text-white/80 group-hover:gap-3 transition-all">Train your voice <ArrowRight className="w-4 h-4" /></span>
                  </div>
                </div>
              </TiltCard>
            </Reveal>
          </div>
        </div>
      </section>

      {/* =========================================================== COMPOSERS */}
      <section id="composers" className="relative py-24 sm:py-32 px-4 sm:px-6 overflow-hidden">
        <div className="hero-grid absolute inset-0 opacity-60" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_20%_30%,rgba(0,169,154,0.08),transparent_55%)]" />
        <div className="relative max-w-6xl mx-auto">
          <Reveal>
            <p className="text-xs tracking-[0.3em] uppercase" style={{ color: TEAL }}>For composers & musicians</p>
            <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight max-w-3xl" style={{ fontFamily: "var(--font-display)" }}>
              Demo a song in any voice. Drop it straight into your DAW.
            </h2>
          </Reveal>
          <div className="mt-14 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {[
              [Download, 'Stems', 'Lead vocal and music, ready for your DAW.'],
              [Music4, 'Pitch tuning', 'Locked to the key, vibrato kept.'],
              [Gauge, 'Key & BPM', 'Detected for you.'],
              [Wand2, 'Harmony', 'A third or fifth, in the same voice.'],
              [SlidersHorizontal, 'Mixer', 'Balance voice and music in the player.'],
              [Sparkles, 'Reel Studio', 'Put the song on a video.'],
            ].map(([Icon, t, b], i) => (
              <Reveal key={t} delay={i * 80}>
                <div className="h-full rounded-2xl border border-[#ffffff]/80 bg-[#ffffff]/55 backdrop-blur p-6 hover:-translate-y-1 hover:shadow-[0_20px_40px_-20px_rgba(50,50,93,0.35)] transition group">
                  <span className={`w-11 h-11 rounded-2xl grid place-items-center bg-gradient-to-br ${['from-[#635bff] to-[#8f88ff]', 'from-[#e5468f] to-[#ff8a4c]', 'from-[#00a99a] to-[#635bff]'][i % 3]} shadow-[0_10px_20px_-10px_rgba(99,91,255,0.7)] transition-transform group-hover:scale-110 group-hover:-rotate-6`}>
                    <Icon className="w-5 h-5 text-[#ffffff]" />
                  </span>
                  <h3 className="mt-4 text-lg font-semibold">{t}</h3>
                  <p className="mt-2 text-sm text-white/60 leading-relaxed">{b}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ================================================================= FAQ */}
      <section id="faq" className="relative py-24 sm:py-32 px-4 sm:px-6">
        <div className="max-w-3xl mx-auto">
          <SectionHead eyebrow="FAQ" icon={Info} title="Questions" />
          <div className="mt-10 divide-y divide-white/10 border-y border-white/10">
            {FAQ.map(([q, a], i) => (
              <Reveal key={q} delay={i * 60}>
                <button type="button" onClick={() => setOpenFaq(openFaq === i ? null : i)} className="w-full text-left py-5 flex items-center justify-between gap-6 cursor-pointer group">
                  <span className="text-base sm:text-lg font-medium group-hover:text-[#635bff] transition-colors">{q}</span>
                  <span className={`w-8 h-8 shrink-0 rounded-full grid place-items-center border border-white/10 transition-all duration-300 ${openFaq === i ? 'rotate-180 bg-white/10' : ''}`}>
                    <ChevronDown className="w-4 h-4 text-white/60" />
                  </span>
                </button>
                <div className={`grid transition-all duration-500 ${openFaq === i ? 'grid-rows-[1fr] opacity-100 pb-5' : 'grid-rows-[0fr] opacity-0'}`}>
                  <p className="overflow-hidden text-white/60 leading-relaxed">{a}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ================================================================= CTA */}
      <section className="relative py-32 px-4 sm:px-6 overflow-hidden">
        <div className="cta-band absolute inset-x-0 top-1/2 h-[70%] -translate-y-1/2 pointer-events-none" aria-hidden="true">
          <GradientMesh />
        </div>
        <Reveal className="relative max-w-3xl mx-auto text-center panel !rounded-[2rem] px-6 py-14 sm:px-12">
          <div className="flex justify-center"><LyraLogo /></div>
          <h2 className="mt-6 text-3xl sm:text-5xl font-bold tracking-tight" style={{ fontFamily: 'var(--font-display)' }}>
            Your song is <span className="font-accent text-[#635bff]">waiting.</span>
          </h2>
          <p className="mt-4 text-white/60 text-base sm:text-lg">Upload a take, paste a link, or record your voice.</p>
          <button type="button" onClick={() => launch(undefined, { mode: 'convert' })} className="mt-8 btn btn-lg btn-ink hover-arrow">
            Open the studio <ArrowGlyph />
          </button>
        </Reveal>
      </section>

      <footer className="border-t border-white/10 py-8 px-6">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-white/35">
          <div className="flex items-center gap-2.5"><LyraLogo /><span className="font-semibold tracking-[0.2em] text-white/60" style={{ fontFamily: 'var(--font-display)' }}>LYRA</span></div>
          <span>Neural vocal studio. Keep renders of real artists' voices private.</span>
        </div>
      </footer>
    </main>
  );
}
