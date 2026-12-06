import React, { useEffect, useRef } from 'react';

/**
 * Player visualizer in the old media-player style (VLC / Winamp): a row of segmented LED bars,
 * bass on the left and treble on the right, each with a small peak cap that falls back slowly,
 * plus a faint mirror image underneath. Colours run from the singer's colour at the bottom to
 * pink at the top.
 *
 * getBands(t, n) -> n values (about 0..1), mirrored low-high-low as the old ring used them;
 * the second half (low -> high) is what is drawn.
 */
const BARS = 36;
const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k));
const TOP = [229, 70, 143];

export default function ClassicSpectrum({ color = [99, 91, 255], getBands, paused = false, className = '', children }) {
  const canvasRef = useRef(null);
  const colorRef = useRef(color);
  const bandsRef = useRef(getBands);
  const pausedRef = useRef(paused);
  useEffect(() => { pausedRef.current = paused; }, [paused]);
  useEffect(() => { colorRef.current = color; }, [color]);
  useEffect(() => { bandsRef.current = getBands; }, [getBands]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const level = new Array(BARS).fill(0);
    const peak = new Array(BARS).fill(0);
    const hold = new Array(BARS).fill(0);
    let raf, visible = true, drawnOnce = false;
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);

    const draw = (now) => {
      raf = requestAnimationFrame(draw);
      if (!visible) return;
      const t = still ? 0 : now / 1000;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (w < 40 || h < 40) return;
      const resized = canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr);
      // paused: the bars stay frozen where the song stopped (redrawn only if the size changes)
      if (pausedRef.current && !resized && drawnOnce) return;
      if (resized) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      drawnOnce = true;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const raw = bandsRef.current ? bandsRef.current(t, BARS * 2) : null;
      for (let i = 0; i < BARS; i++) {
        const v = raw ? Math.min(1, Math.max(0, raw[BARS + i] ?? 0)) : 0.05;
        level[i] += (v - level[i]) * (v > level[i] ? 0.45 : 0.12);
        if (level[i] >= peak[i]) { peak[i] = level[i]; hold[i] = 18; }
        else if (hold[i] > 0) hold[i] -= 1;
        else peak[i] = Math.max(level[i], peak[i] - 0.012);
      }

      const col = colorRef.current;
      const padX = Math.max(12, w * 0.06);
      const base = h * 0.72;                 // floor line; mirror image below it
      const maxH = base - h * 0.08;
      const gap = Math.max(2, (w - padX * 2) / BARS * 0.28);
      const bw = (w - padX * 2 - gap * (BARS - 1)) / BARS;
      const seg = Math.max(3, Math.round(maxH / 26));   // LED segment height
      const segGap = Math.max(1.5, seg * 0.35);
      const segs = Math.floor(maxH / (seg + segGap));

      // floor line
      ctx.fillStyle = rgba(col, 0.25);
      ctx.fillRect(padX, base + 1, w - padX * 2, 1);

      for (let i = 0; i < BARS; i++) {
        const x = padX + i * (bw + gap);
        const lit = Math.round(level[i] * segs);
        for (let k = 0; k < lit; k++) {
          const y = base - (k + 1) * (seg + segGap) + segGap;
          const c = mix(col, TOP, k / Math.max(1, segs - 1));
          ctx.fillStyle = rgba(c, 0.95);
          ctx.fillRect(x, y, bw, seg);
          if (k < 8) {   // reflection of the lowest segments
            ctx.fillStyle = rgba(c, 0.12 * (1 - k / 8));
            ctx.fillRect(x, base + 3 + k * (seg + segGap), bw, seg);
          }
        }
        // unlit segments, very faint, so the grid of LEDs is visible
        ctx.fillStyle = rgba(col, 0.07);
        for (let k = lit; k < segs; k++) ctx.fillRect(x, base - (k + 1) * (seg + segGap) + segGap, bw, seg);
        // falling peak cap
        const py = base - Math.max(1, Math.round(peak[i] * segs)) * (seg + segGap) + segGap - seg * 0.6;
        ctx.fillStyle = rgba(TOP, 0.9);
        ctx.fillRect(x, py, bw, Math.max(2, seg * 0.45));
      }
    };
    raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); io.disconnect(); };
  }, []);

  return (
    <div className={`relative w-full ${className}`}>
      <canvas ref={canvasRef} className="absolute inset-0 w-full h-full" aria-hidden="true" />
      {children && <div className="absolute left-0 right-0 top-2 flex justify-center pointer-events-none">{children}</div>}
    </div>
  );
}
