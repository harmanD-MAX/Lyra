import React, { useEffect, useRef } from 'react';

/**
 * Flowing sound-wave lines: thin sine waves that drift past each other, swelling in the middle and
 * fading at the edges, like a voice on an oscilloscope. Pauses off-screen and for reduced motion.
 *
 * variant "simple" (login page): white lines.
 * variant "hero"   (landing page): more lines in ReCover's colours with a soft glow, glowing dots that
 *                   travel along the main wave, and lines that swell toward the cursor.
 */
const SIMPLE = [
  { amp: 0.30, freq: 1.6, speed: 0.9, phase: 0.0, width: 2.4, alpha: 0.95 },
  { amp: 0.22, freq: 2.3, speed: -1.2, phase: 1.3, width: 1.6, alpha: 0.7 },
  { amp: 0.36, freq: 1.1, speed: 0.6, phase: 2.6, width: 1.2, alpha: 0.5 },
  { amp: 0.16, freq: 3.1, speed: 1.6, phase: 4.0, width: 1.0, alpha: 0.45 },
  { amp: 0.26, freq: 1.9, speed: -0.8, phase: 5.2, width: 1.0, alpha: 0.35 },
];

const HERO = [
  { amp: 0.34, freq: 1.5, speed: 0.8, phase: 0.0, width: 3.2, alpha: 1.0, from: '#635bff', to: '#e5468f', main: true },
  { amp: 0.26, freq: 2.2, speed: -1.1, phase: 1.2, width: 2.2, alpha: 0.85, from: '#e5468f', to: '#ff8a4c' },
  { amp: 0.40, freq: 1.1, speed: 0.55, phase: 2.5, width: 1.8, alpha: 0.7, from: '#00a99a', to: '#635bff' },
  { amp: 0.20, freq: 2.9, speed: 1.5, phase: 3.9, width: 1.4, alpha: 0.6, from: '#8f88ff', to: '#00a99a' },
  { amp: 0.30, freq: 1.8, speed: -0.75, phase: 5.1, width: 1.3, alpha: 0.55, from: '#ff8a4c', to: '#e5468f' },
  { amp: 0.14, freq: 3.6, speed: 1.9, phase: 0.7, width: 1.0, alpha: 0.45, from: '#635bff', to: '#8f88ff' },
  { amp: 0.44, freq: 0.8, speed: 0.35, phase: 3.3, width: 1.0, alpha: 0.35, from: '#e5468f', to: '#635bff' },
];

export default function SoundWaves({ className = '', color = '255,255,255', variant = 'simple' }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const hero = variant === 'hero';
    const lines = hero ? HERO : SIMPLE;
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    let raf = 0, visible = true;
    const mouse = { x: -1, y: -1, k: 0, target: 0 };
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);
    const onMove = (e) => {
      const r = canvas.getBoundingClientRect();
      mouse.x = (e.clientX - r.left) / r.width;
      mouse.y = (e.clientY - r.top) / r.height;
      mouse.target = mouse.x >= -0.1 && mouse.x <= 1.1 && mouse.y >= -0.3 && mouse.y <= 1.3 ? 1 : 0;
    };
    if (hero) window.addEventListener('pointermove', onMove, { passive: true });
    const dots = hero ? Array.from({ length: 5 }, (_, i) => ({ u: i / 5, speed: 0.05 + i * 0.012 })) : [];

    const waveY = (L, u, t, h, mid, breath) => {
      const env = Math.sin(Math.PI * u) ** 2;               // calm at the edges, full in the middle
      const swell = hero ? 1 + 0.9 * mouse.k * Math.exp(-((u - mouse.x) ** 2) / 0.02) : 1;
      return mid + Math.sin(u * Math.PI * 2 * L.freq + t * L.speed + L.phase)
        * L.amp * h * (hero ? 0.78 : 0.5) * env * breath * swell
        * (0.85 + 0.15 * Math.sin(u * 9 + t * 2.1));
    };

    let last = performance.now(), clock = 0;
    const draw = (now) => {
      raf = requestAnimationFrame(draw);
      if (!visible) { last = now; return; }
      clock += still ? 0 : (now - last) / 1000;
      last = now;
      const t = clock;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (w < 20 || h < 20) return;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      mouse.k += (mouse.target - mouse.k) * 0.05;
      const mid = h / 2;
      const breath = hero ? 0.8 + 0.2 * Math.sin(t * 0.8) : 0.65 + 0.35 * Math.sin(t * 0.8);
      const step = hero ? 2 : 3;
      lines.forEach((L) => {
        ctx.beginPath();
        for (let x = 0; x <= w; x += step) {
          const y = waveY(L, x / w, t, h, mid, breath);
          if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        if (hero) {
          const g = ctx.createLinearGradient(0, 0, w, 0);
          g.addColorStop(0, `${L.from}00`);
          g.addColorStop(0.18, L.from);
          g.addColorStop(0.82, L.to);
          g.addColorStop(1, `${L.to}00`);
          ctx.strokeStyle = g;
          ctx.globalAlpha = L.alpha;
          ctx.shadowColor = L.from;
          ctx.shadowBlur = L.main ? 18 : 8;
        } else {
          ctx.strokeStyle = `rgba(${color},${L.alpha})`;
        }
        ctx.lineWidth = hero ? L.width * 1.5 : L.width;
        ctx.lineCap = 'round';
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.shadowBlur = 0;
      });
      // glowing dots riding the main wave
      const main = lines[0];
      dots.forEach((d) => {
        d.u = (d.u + d.speed * (still ? 0 : 0.016)) % 1;
        const u = 0.08 + d.u * 0.84;
        const x = u * w;
        const y = waveY(main, u, t, h, mid, breath);
        const fade = Math.sin(Math.PI * d.u);
        const g = ctx.createRadialGradient(x, y, 0, x, y, 14);
        g.addColorStop(0, `rgba(255,255,255,${0.95 * fade})`);
        g.addColorStop(0.35, `rgba(229,70,143,${0.55 * fade})`);
        g.addColorStop(1, 'rgba(229,70,143,0)');
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(x, y, 14, 0, Math.PI * 2); ctx.fill();
      });
    };
    raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); io.disconnect(); window.removeEventListener('pointermove', onMove); };
  }, [color, variant]);
  return <canvas ref={ref} aria-hidden="true" className={`block w-full h-full ${className}`} />;
}
