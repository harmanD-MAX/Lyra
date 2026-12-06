import React, { useEffect, useRef } from 'react';

/**
 * Flowing sound-wave lines: several thin sine waves that drift past each other, swelling in the
 * middle and fading at the edges, like a voice on an oscilloscope. Pauses off-screen and for
 * reduced motion.
 */
const LINES = [
  { amp: 0.30, freq: 1.6, speed: 0.9, phase: 0.0, width: 2.4, alpha: 0.95 },
  { amp: 0.22, freq: 2.3, speed: -1.2, phase: 1.3, width: 1.6, alpha: 0.7 },
  { amp: 0.36, freq: 1.1, speed: 0.6, phase: 2.6, width: 1.2, alpha: 0.5 },
  { amp: 0.16, freq: 3.1, speed: 1.6, phase: 4.0, width: 1.0, alpha: 0.45 },
  { amp: 0.26, freq: 1.9, speed: -0.8, phase: 5.2, width: 1.0, alpha: 0.35 },
];

export default function SoundWaves({ className = '', color = '255,255,255' }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    let raf = 0, visible = true;
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);

    const draw = (now) => {
      raf = requestAnimationFrame(draw);
      if (!visible) return;
      const t = still ? 0 : now / 1000;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (w < 20 || h < 20) return;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const mid = h / 2;
      // a slow "breath" so the lines swell and settle like a sung phrase
      const breath = 0.65 + 0.35 * Math.sin(t * 0.8);
      LINES.forEach((L) => {
        ctx.beginPath();
        for (let x = 0; x <= w; x += 3) {
          const u = x / w;
          const env = Math.sin(Math.PI * u) ** 2;            // calm at the edges, full in the middle
          const y = mid + Math.sin(u * Math.PI * 2 * L.freq + t * L.speed + L.phase)
            * L.amp * h * 0.5 * env * breath
            * (0.85 + 0.15 * Math.sin(u * 9 + t * 2.1));
          if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = `rgba(${color},${L.alpha})`;
        ctx.lineWidth = L.width;
        ctx.lineCap = 'round';
        ctx.stroke();
      });
    };
    raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); io.disconnect(); };
  }, [color]);
  return <canvas ref={ref} aria-hidden="true" className={`block w-full h-full ${className}`} />;
}
