import React from 'react';

/** Small pictures for the two engine cards on the landing page. */
const V = '#635bff';
const T = '#00a99a';

/** Seed-VC: scattered points settle into a smooth voice wave (diffusion). */
function SeedVcArt() {
  const pts = Array.from({ length: 36 }, (_, i) => {
    const x = 14 + i * 6;
    const y = 50 + Math.sin(i / 3.2) * 22 * Math.sin(Math.PI * i / 35);
    const sx = x + (((i * 37) % 21) - 10) * 2;
    const sy = 50 + (((i * 53) % 41) - 20) * 1.8;
    return { x, y, sx, sy, i };
  });
  return (
    <svg viewBox="0 0 240 100" className="w-full h-auto" aria-hidden="true">
      {pts.map((p) => (
        <circle key={p.i} r="2.6" fill={p.i % 3 ? T : V}>
          <animate attributeName="cx" values={`${p.sx};${p.x};${p.x};${p.sx}`} keyTimes="0;0.45;0.85;1" dur="4.2s" repeatCount="indefinite" />
          <animate attributeName="cy" values={`${p.sy};${p.y};${p.y};${p.sy}`} keyTimes="0;0.45;0.85;1" dur="4.2s" repeatCount="indefinite" />
        </circle>
      ))}
    </svg>
  );
}

/** RVC: a wobbly melody snaps onto clean, steady notes. */
function RvcArt() {
  // both shapes use the same 54 points, so the browser can morph one into the other
  const notes = [68, 50, 40, 48, 32];
  const xs = Array.from({ length: 54 }, (_, i) => 14 + i * 4);
  const steady = xs.map((x) => notes[Math.min(notes.length - 1, Math.floor((x - 14) / 43))]);
  const wobbly = steady.map((y, i) => y + Math.sin(i * 1.3) * 5 + Math.sin(i * 0.37) * 4);
  const d = (ys) => xs.map((x, i) => `${i ? 'L' : 'M'}${x},${ys[i].toFixed(1)}`).join(' ');
  return (
    <svg viewBox="0 0 240 100" className="w-full h-auto" aria-hidden="true">
      {notes.map((y) => <line key={y} x1="10" x2="230" y1={y} y2={y} stroke="rgba(10,37,64,0.06)" />)}
      <path fill="none" stroke={V} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" d={d(wobbly)}>
        <animate attributeName="d" values={`${d(wobbly)};${d(wobbly)};${d(steady)};${d(steady)};${d(wobbly)}`} keyTimes="0;0.2;0.45;0.85;1" dur="4.2s" repeatCount="indefinite" />
      </path>
    </svg>
  );
}

export default function EngineArt({ engine }) {
  return engine === 'Seed-VC' ? <SeedVcArt /> : <RvcArt />;
}
