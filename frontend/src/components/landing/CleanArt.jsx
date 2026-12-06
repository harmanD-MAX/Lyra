import React from 'react';

/**
 * Clean, label-free pictures for the landing page's "How to use" and "Under the hood" cards.
 * Soft tinted tile, white glass shapes, gradient strokes and one gentle loop each.
 */
const V = '#635bff';
const P = '#e5468f';
const T = '#00a99a';
const O = '#ff8a4c';

/** A smooth path through points (quadratic curves through the midpoints). */
export function smooth(pts) {
  if (pts.length < 2) return '';
  let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2;
    const my = (pts[i][1] + pts[i + 1][1]) / 2;
    d += ` Q${pts[i][0].toFixed(1)},${pts[i][1].toFixed(1)} ${mx.toFixed(1)},${my.toFixed(1)}`;
  }
  const l = pts[pts.length - 1];
  return `${d} L${l[0].toFixed(1)},${l[1].toFixed(1)}`;
}

const sine = (x0, x1, y, amp, cycles, phase = 0, n = 48, env = (u) => Math.sin(Math.PI * u)) =>
  Array.from({ length: n + 1 }, (_, i) => {
    const u = i / n;
    return [x0 + (x1 - x0) * u, y + Math.sin(u * Math.PI * 2 * cycles + phase) * amp * env(u)];
  });

function Tile({ id, a, b, children }) {
  return (
    <svg viewBox="0 0 240 150" className="w-full h-auto" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-bg`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={a} stopOpacity="0.16" />
          <stop offset="1" stopColor={b} stopOpacity="0.12" />
        </linearGradient>
        <linearGradient id={`${id}-g`} x1="0" x2="1">
          <stop offset="0" stopColor={a} />
          <stop offset="1" stopColor={b} />
        </linearGradient>
        <filter id={`${id}-sh`} x="-30%" y="-30%" width="160%" height="160%">
          <feDropShadow dx="0" dy="6" stdDeviation="7" floodColor="#32325d" floodOpacity="0.16" />
        </filter>
      </defs>
      <rect width="240" height="150" rx="22" fill={`url(#${id}-bg)`} />
      {children}
    </svg>
  );
}

const loop = (values, dur, extra = {}) => ({ values, dur, repeatCount: 'indefinite', ...extra });

/* ------------------------------------------------------------ HOW TO USE */

function Mode() {
  return (
    <Tile id="ca-mode" a={V} b={P}>
      <rect x="40" y="38" width="160" height="74" rx="37" fill="#ffffff" filter="url(#ca-mode-sh)" />
      <rect x="46" y="44" width="74" height="62" rx="31" fill="url(#ca-mode-g)">
        <animate attributeName="x" {...loop('46;46;120;120;46', '4s', { keyTimes: '0;0.4;0.5;0.9;1', calcMode: 'spline', keySplines: '0 0 1 1;.6 0 .2 1;0 0 1 1;.6 0 .2 1' })} />
      </rect>
      {/* microphone */}
      <rect x="77" y="58" width="12" height="22" rx="6" fill="none" stroke="#0a2540" strokeOpacity="0.55" strokeWidth="2.4" />
      <path d="M71 74 a12 12 0 0 0 24 0 M83 86 v6" fill="none" stroke="#0a2540" strokeOpacity="0.55" strokeWidth="2.4" strokeLinecap="round" />
      {/* note */}
      <path d="M153 88 V60 L169 56 V82" fill="none" stroke="#0a2540" strokeOpacity="0.55" strokeWidth="2.4" strokeLinejoin="round" />
      <circle cx="148" cy="88" r="5.5" fill="#0a2540" fillOpacity="0.55" />
      <circle cx="164" cy="82" r="5.5" fill="#0a2540" fillOpacity="0.55" />
    </Tile>
  );
}

function Source() {
  const srcs = [[30, 34, '#1ed760'], [30, 75, '#ff4e45'], [30, 116, V]];
  return (
    <Tile id="ca-src" a={P} b={O}>
      {srcs.map(([x, y, c], i) => (
        <g key={c}>
          <path d={`M${x + 12} ${y} C 90 ${y}, 100 75, 128 75`} fill="none" stroke={c} strokeOpacity="0.35" strokeWidth="2" />
          <circle r="3.5" fill={c}>
            <animateMotion path={`M${x + 12} ${y} C 90 ${y}, 100 75, 128 75`} dur="2.4s" begin={`${i * 0.5}s`} repeatCount="indefinite" />
          </circle>
          <circle cx={x} cy={y} r="11" fill="#ffffff" filter="url(#ca-src-sh)" />
          <circle cx={x} cy={y} r="5" fill={c} />
        </g>
      ))}
      <rect x="128" y="36" width="88" height="78" rx="20" fill="#ffffff" filter="url(#ca-src-sh)" />
      <circle cx="172" cy="75" r="22" fill="url(#ca-src-g)" />
      <path d="M172 86 V64 M163 72 L172 63 L181 72" fill="none" stroke="#ffffff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <animateTransform attributeName="transform" type="translate" {...loop('0 2;0 -2;0 2', '1.8s')} />
      </path>
    </Tile>
  );
}

function Voice() {
  const people = [[72, V], [120, P], [168, T]];
  return (
    <Tile id="ca-voice" a={T} b={V}>
      {people.map(([x, c], i) => (
        <g key={x}>
          <circle cx={x} cy="66" r="24" fill="#ffffff" filter="url(#ca-voice-sh)" />
          <circle cx={x} cy="60" r="7.5" fill={c} fillOpacity="0.85" />
          <path d={`M${x - 13} 80 a13 11 0 0 1 26 0 z`} fill={c} fillOpacity="0.85" />
          <circle cx={x} cy="66" r="27" fill="none" stroke="url(#ca-voice-g)" strokeWidth="3" opacity="0">
            <animate attributeName="opacity" {...loop('0;1;1;0;0', '4.5s', { keyTimes: '0;0.05;0.28;0.33;1', begin: `${i * 1.5}s` })} />
          </circle>
        </g>
      ))}
      <rect x="78" y="108" width="84" height="22" rx="11" fill="#ffffff" filter="url(#ca-voice-sh)" />
      <rect x="81" y="111" width="38" height="16" rx="8" fill="url(#ca-voice-g)">
        <animate attributeName="x" {...loop('81;81;121;121;81', '4.5s', { keyTimes: '0;0.45;0.55;0.95;1' })} />
      </rect>
    </Tile>
  );
}

function Tune() {
  const xs = Array.from({ length: 41 }, (_, i) => 26 + i * 4.7);
  const steps = xs.map((x) => [96, 74, 84, 52][Math.min(3, Math.floor((x - 26) / 48))]);
  const wob = steps.map((y, i) => y + Math.sin(i * 1.4) * 6 + Math.sin(i * 0.45) * 5);
  const d = (ys) => smooth(xs.map((x, i) => [x, ys[i]]));
  return (
    <Tile id="ca-tune" a={V} b={T}>
      <path d={d(wob)} fill="none" stroke={P} strokeOpacity="0.35" strokeWidth="2" strokeDasharray="2 5" strokeLinecap="round" />
      <path d={d(wob)} fill="none" stroke="url(#ca-tune-g)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
        <animate attributeName="d" {...loop(`${d(wob)};${d(steps)};${d(steps)};${d(wob)}`, '4s', { keyTimes: '0;0.35;0.85;1' })} />
      </path>
    </Tile>
  );
}

function Mix() {
  const ch = [[60, V, '0.3;0.75;0.3'], [100, P, '0.7;0.4;0.7'], [140, O, '0.45;0.8;0.45'], [180, T, '0.6;0.3;0.6']];
  return (
    <Tile id="ca-mix" a={P} b={V}>
      {ch.map(([x, c, vals], i) => {
        const [a] = vals.split(';').map(Number);
        const top = 30, h = 90;
        const ys = vals.split(';').map((v) => (top + h - Number(v) * h).toFixed(1)).join(';');
        return (
          <g key={x}>
            <rect x={x - 5} y={top} width="10" height={h} rx="5" fill="#ffffff" filter="url(#ca-mix-sh)" />
            <rect x={x - 5} y={top + h - a * h} width="10" height={a * h} rx="5" fill={c} fillOpacity="0.8">
              <animate attributeName="y" {...loop(ys, `${3 + i * 0.4}s`)} />
              <animate attributeName="height" {...loop(vals.split(';').map((v) => (Number(v) * h).toFixed(1)).join(';'), `${3 + i * 0.4}s`)} />
            </rect>
            <circle cx={x} cy={top + h - a * h} r="9" fill="#ffffff" stroke={c} strokeWidth="2.5">
              <animate attributeName="cy" {...loop(ys, `${3 + i * 0.4}s`)} />
            </circle>
          </g>
        );
      })}
    </Tile>
  );
}

function Export() {
  return (
    <Tile id="ca-exp" a={O} b={P}>
      {[[-12, V], [0, P], [12, O]].map(([r, c], i) => (
        <g key={r} transform={`rotate(${r} 120 92)`}>
          <rect x="94" y="26" width="52" height="66" rx="10" fill="#ffffff" filter="url(#ca-exp-sh)" />
          <rect x="102" y="38" width="36" height="5" rx="2.5" fill={c} fillOpacity="0.7" />
          <rect x="102" y="49" width={24 - i * 4} height="5" rx="2.5" fill="rgba(10,37,64,0.12)" />
          <path d={smooth(sine(102, 138, 72, 7, 2, i, 16))} fill="none" stroke={c} strokeOpacity="0.7" strokeWidth="2" />
        </g>
      ))}
      <g transform="translate(120 112)">
        <circle r="17" fill="url(#ca-exp-g)" filter="url(#ca-exp-sh)" />
        <path d="M0 -7 V6 M-6 0 L0 6 L6 0" fill="none" stroke="#ffffff" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
          <animateTransform attributeName="transform" type="translate" {...loop('0 -2;0 2;0 -2', '1.6s')} />
        </path>
      </g>
    </Tile>
  );
}

/* --------------------------------------------------------- UNDER THE HOOD */

function Separate() {
  const mixed = sine(20, 100, 75, 26, 3.5, 0, 40, (u) => Math.sin(Math.PI * u) * (0.7 + 0.3 * Math.sin(u * 23)));
  return (
    <Tile id="ca-sep" a={P} b={T}>
      <path d={smooth(mixed)} fill="none" stroke="#0a2540" strokeOpacity="0.25" strokeWidth="3" strokeLinecap="round" />
      <path d="M100 75 C 122 75, 124 44, 146 44" fill="none" stroke={P} strokeOpacity="0.5" strokeWidth="2" className="flow-dash" />
      <path d="M100 75 C 122 75, 124 106, 146 106" fill="none" stroke={T} strokeOpacity="0.5" strokeWidth="2" className="flow-dash" />
      <path d={smooth(sine(146, 222, 44, 14, 2.5))} fill="none" stroke={P} strokeWidth="3.5" strokeLinecap="round">
        <animate attributeName="opacity" {...loop('0.5;1;0.5', '2.4s')} />
      </path>
      <path d={smooth(sine(146, 222, 106, 10, 4, 1))} fill="none" stroke={T} strokeWidth="3.5" strokeLinecap="round">
        <animate attributeName="opacity" {...loop('1;0.5;1', '2.4s')} />
      </path>
    </Tile>
  );
}

function Restore() {
  const noisy = sine(20, 220, 75, 26, 4, 0, 90, (u) => Math.sin(Math.PI * u) * (0.8 + 0.35 * Math.sin(u * 61)));
  const clean = sine(20, 220, 75, 26, 4, 0, 60);
  return (
    <Tile id="ca-res" a={O} b={V}>
      <defs>
        <clipPath id="ca-res-clean"><rect x="0" y="0" height="150" width="20">
          <animate attributeName="width" {...loop('20;220;220;20', '4.5s', { keyTimes: '0;0.5;0.9;1' })} />
        </rect></clipPath>
        <clipPath id="ca-res-noisy"><rect x="20" y="0" height="150" width="220">
          <animate attributeName="x" {...loop('20;220;220;20', '4.5s', { keyTimes: '0;0.5;0.9;1' })} />
        </rect></clipPath>
      </defs>
      <g clipPath="url(#ca-res-noisy)">
        <path d={noisy.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')} fill="none" stroke="#0a2540" strokeOpacity="0.25" strokeWidth="2" />
        {Array.from({ length: 16 }, (_, i) => <circle key={i} cx={28 + ((i * 53) % 190)} cy={36 + ((i * 29) % 80)} r="1.8" fill={O} fillOpacity="0.7" />)}
      </g>
      <g clipPath="url(#ca-res-clean)">
        <path d={smooth(clean)} fill="none" stroke="url(#ca-res-g)" strokeWidth="4" strokeLinecap="round" />
      </g>
      <rect x="18" y="26" width="4" height="98" rx="2" fill="url(#ca-res-g)">
        <animate attributeName="x" {...loop('18;218;218;18', '4.5s', { keyTimes: '0;0.5;0.9;1' })} />
      </rect>
    </Tile>
  );
}

function Melody() {
  const notes = [[24, 70, 100], [70, 118, 78], [118, 160, 88], [160, 218, 50]];
  const pts = [];
  notes.forEach(([a, b, y], i) => {
    for (let x = a; x <= b; x += 3) {
      const vib = i === notes.length - 1 ? Math.sin((x - a) * 0.45) * 5 * Math.min(1, (x - a) / 24) : 0;
      pts.push([x, y + vib]);
    }
  });
  const d = smooth(pts);
  return (
    <Tile id="ca-mel" a={V} b={P}>
      {notes.map(([a, b, y]) => <rect key={a} x={a + 2} y={y - 9} width={b - a - 4} height="18" rx="9" fill="#ffffff" filter="url(#ca-mel-sh)" />)}
      <path d={d} fill="none" stroke="url(#ca-mel-g)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" strokeDasharray="400" strokeDashoffset="400">
        <animate attributeName="stroke-dashoffset" {...loop('400;0;0;400', '4.5s', { keyTimes: '0;0.5;0.9;1' })} />
      </path>
    </Tile>
  );
}

function Sing() {
  const pick = [0, 1, 0, 0, 1, 0];
  return (
    <Tile id="ca-sing" a={V} b={T}>
      {pick.map((p, i) => {
        const x = 30 + i * 32;
        return (
          <g key={i}>
            <rect x={x} y="28" width="26" height="16" rx="8" fill={V} fillOpacity={p ? 0.2 : 0.85} />
            <rect x={x} y="56" width="26" height="16" rx="8" fill={T} fillOpacity={p ? 0.85 : 0.2} />
            <rect x={x} y={p ? 56 : 28} width="26" height="16" rx="8" fill={p ? T : V}>
              <animate attributeName="y" {...loop(`${p ? 56 : 28};${p ? 56 : 28};108;108;${p ? 56 : 28}`, '4s', { keyTimes: `0;${0.08 + i * 0.07};${0.2 + i * 0.07};0.9;1` })} />
            </rect>
          </g>
        );
      })}
      <rect x="24" y="102" width="198" height="28" rx="14" fill="#ffffff" fillOpacity="0.7" filter="url(#ca-sing-sh)" />
      {pick.map((p, i) => (
        <rect key={i} x={30 + i * 32} y="108" width="26" height="16" rx="8" fill={p ? T : V} opacity="0">
          <animate attributeName="opacity" {...loop('0;0;1;1;0', '4s', { keyTimes: `0;${0.2 + i * 0.07};${0.21 + i * 0.07};0.9;1` })} />
        </rect>
      ))}
    </Tile>
  );
}

function Expression() {
  const env = (u) => 0.15 + 0.85 * Math.pow(Math.sin(Math.PI * u), 1.6);
  const top = Array.from({ length: 41 }, (_, i) => [24 + i * 4.8, 75 - 42 * env(i / 40)]);
  const bot = top.map(([x], i) => [x, 75 + 42 * env(i / 40)]).reverse();
  const area = `${smooth(top)} L${bot.map((p) => p.map((v) => v.toFixed(1)).join(',')).join(' L')} Z`;
  return (
    <Tile id="ca-exp2" a={V} b={O}>
      <g transform="translate(120 75)">
        <g>
          <animateTransform attributeName="transform" type="scale" {...loop('1 0.88;1 1.04;1 0.88', '3s')} />
          <path d={area} fill="url(#ca-exp2-g)" opacity="0.25" transform="translate(-120 -75)" />
        </g>
      </g>
      <g transform="translate(0 0)">
        <path d={smooth(sine(24, 216, 75, 38, 7, 0, 140, (u) => env(u) * 0.9))} fill="none" stroke="url(#ca-exp2-g)" strokeWidth="2.6" strokeLinecap="round" />
      </g>
      <circle cx="40" cy="75" r="4" fill={T}><animate attributeName="r" {...loop('3;5;3', '2s')} /></circle>
      <circle cx="200" cy="75" r="4" fill={T}><animate attributeName="r" {...loop('5;3;5', '2s')} /></circle>
    </Tile>
  );
}

function Master() {
  const rows = [[42, V], [75, P], [108, T]];
  return (
    <Tile id="ca-mas" a={T} b={P}>
      {rows.map(([y, c], i) => (
        <g key={y}>
          <rect x="24" y={y - 8} width="96" height="16" rx="8" fill="#ffffff" filter="url(#ca-mas-sh)" />
          <rect x="24" y={y - 8} width="60" height="16" rx="8" fill={c} fillOpacity="0.8">
            <animate attributeName="width" {...loop(`${50 + i * 12};${90 - i * 10};${50 + i * 12}`, `${2.6 + i * 0.4}s`)} />
          </rect>
          <path d={`M122 ${y} C 145 ${y}, 150 75, 166 75`} fill="none" stroke={c} strokeOpacity="0.5" strokeWidth="2" className="flow-dash" />
        </g>
      ))}
      <circle cx="190" cy="75" r="24" fill="url(#ca-mas-g)" filter="url(#ca-mas-sh)" />
      <circle cx="190" cy="75" r="24" fill="none" stroke="url(#ca-mas-g)" strokeWidth="2">
        <animate attributeName="r" {...loop('24;36', '2s')} />
        <animate attributeName="opacity" {...loop('0.8;0', '2s')} />
      </circle>
      <path d="M184 66 L198 75 L184 84 Z" fill="#ffffff" />
    </Tile>
  );
}

const ART = {
  mode: Mode, source: Source, voice: Voice, tune: Tune, mix: Mix, export: Export,
  separate: Separate, restore: Restore, melody: Melody, sing: Sing, expression: Expression, master: Master,
};

export default function CleanArt({ kind }) {
  const A = ART[kind];
  return A ? <A /> : null;
}
