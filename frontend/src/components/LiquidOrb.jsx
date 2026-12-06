import React, { useEffect, useRef } from 'react';

/**
 * Player visualizer: three soft, overlapping "liquid" blobs (singer colour, pink, peach) that
 * stretch outward where the music is loud, ripple with the beat and slowly turn. Small sparks
 * drift up from the edge on loud moments. The singer's name sits on a glass disc in the middle.
 *
 * getBands(t, n) -> n values (about 0..1) around the circle (the same data the old ring used).
 */
const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const LAYERS = [
  { tint: null, scale: 1.0, spin: 0.10, phase: 0, alpha: 0.55, blur: 18 },
  { tint: [255, 110, 199], scale: 0.85, spin: -0.07, phase: 2.1, alpha: 0.5, blur: 12 },
  { tint: [255, 184, 107], scale: 0.7, spin: 0.05, phase: 4.2, alpha: 0.45, blur: 6 },
];

export default function LiquidOrb({ color = [99, 91, 255], getBands, className = '', children }) {
  const canvasRef = useRef(null);
  const colorRef = useRef(color);
  const bandsRef = useRef(getBands);
  useEffect(() => { colorRef.current = color; }, [color]);
  useEffect(() => { bandsRef.current = getBands; }, [getBands]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const N = 72;
    const cur = new Array(N).fill(0.08);
    const sparks = [];
    let col = colorRef.current.slice();
    let level = 0;
    let raf, visible = true;
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);

    const blob = (cx, cy, R, amp, rot, phase, t) => {
      const pts = [];
      for (let i = 0; i < N; i++) {
        const a = (i / N) * Math.PI * 2 + rot;
        // neighbours averaged so the outline stays smooth and round
        const e = (cur[(i + N - 1) % N] + 2 * cur[i] + cur[(i + 1) % N]) / 4;
        const wob = 0.045 * Math.sin(a * 3 + t * 0.9 + phase) + 0.03 * Math.sin(a * 5 - t * 1.3 + phase);
        const r = R * (1 + wob + amp * e);
        pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
      }
      ctx.beginPath();
      const mid = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
      let m = mid(pts[N - 1], pts[0]);
      ctx.moveTo(m[0], m[1]);
      for (let i = 0; i < N; i++) {
        const p = pts[i];
        m = mid(p, pts[(i + 1) % N]);
        ctx.quadraticCurveTo(p[0], p[1], m[0], m[1]);
      }
      ctx.closePath();
      return pts;
    };

    const draw = (now) => {
      raf = requestAnimationFrame(draw);
      if (!visible) return;
      const t = still ? 0 : now / 1000;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (w < 40 || h < 40) return;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      col = mix(col, colorRef.current, 0.05);
      const target = bandsRef.current ? bandsRef.current(t, N) : null;
      let sum = 0;
      for (let i = 0; i < N; i++) {
        const v = target ? Math.min(1.1, target[i] ?? 0) : 0.08;
        cur[i] += (v - cur[i]) * (v > cur[i] ? 0.3 : 0.08);
        sum += cur[i];
      }
      level += (sum / N - level) * 0.1;

      const cx = w / 2, cy = h / 2;
      const R = Math.min(w, h) * 0.27 * (1 + level * 0.12);

      let edge = null;
      LAYERS.forEach((L, k) => {
        const tint = L.tint || col;
        const g = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.35, R * 0.1, cx, cy, R * 1.5);
        g.addColorStop(0, rgba(mix(tint, [255, 255, 255], 0.55), L.alpha));
        g.addColorStop(0.6, rgba(tint, L.alpha));
        g.addColorStop(1, rgba(tint, 0));
        ctx.filter = `blur(${L.blur * (Math.min(w, h) / 500)}px)`;
        ctx.fillStyle = g;
        const pts = blob(cx, cy, R * (1.25 - k * 0.12), 0.55 * L.scale, t * L.spin, L.phase, t);
        ctx.fill();
        if (k === 0) edge = pts;
      });
      ctx.filter = 'none';

      // thin bright outline that follows the outer blob
      ctx.strokeStyle = rgba(col, 0.35);
      ctx.lineWidth = 1.2;
      blob(cx, cy, R * 1.12, 0.5, t * 0.1, 0, t);
      ctx.stroke();

      // sparks rise from the edge where it is loudest
      if (!still && edge && level > 0.12 && sparks.length < 40 && Math.random() < level * 0.9) {
        let best = 0;
        for (let i = 1; i < N; i++) if (cur[i] + Math.random() * 0.2 > cur[best]) best = i;
        const [x, y] = edge[best];
        sparks.push({ x, y, vx: (x - cx) / R * 0.4, vy: -0.4 - Math.random() * 0.6, life: 1, size: 1 + Math.random() * 2 });
      }
      for (let i = sparks.length - 1; i >= 0; i--) {
        const s = sparks[i];
        s.x += s.vx; s.y += s.vy; s.life -= 0.012;
        if (s.life <= 0) { sparks.splice(i, 1); continue; }
        ctx.fillStyle = rgba(i % 2 ? [255, 110, 199] : col, s.life * 0.8);
        ctx.beginPath(); ctx.arc(s.x, s.y, s.size * s.life + 0.4, 0, Math.PI * 2); ctx.fill();
      }
    };
    raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); io.disconnect(); };
  }, []);

  return (
    <div className={`relative aspect-square ${className}`}>
      <canvas ref={canvasRef} className="absolute inset-0 w-full h-full" aria-hidden="true" />
      <div className="@container absolute inset-[31%] rounded-full grid place-items-center text-center border border-[#ffffff]/80 bg-[#ffffff]/75 backdrop-blur-md shadow-[0_20px_50px_-20px_rgba(50,50,93,0.45),inset_0_1px_0_rgba(255,255,255,0.9)] overflow-hidden">
        {children}
      </div>
    </div>
  );
}
