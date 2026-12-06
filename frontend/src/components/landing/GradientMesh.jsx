import React, { useEffect, useRef } from 'react';

/**
 * Slowly flowing multi-colour gradient (WebGL), like the band at the top of Stripe's homepage.
 * Renders at a low resolution (the CSS blur hides it), pauses off-screen and for reduced motion.
 */
const COLORS = ['#a960ee', '#ff333d', '#90e0ff', '#ffcb57', '#635bff'];

const VERT = `attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }`;
const FRAG = `
precision mediump float;
uniform vec2 res; uniform float t;
uniform vec3 c0; uniform vec3 c1; uniform vec3 c2; uniform vec3 c3; uniform vec3 c4;
vec3 hash3(vec2 p){ vec3 q = vec3(dot(p,vec2(127.1,311.7)), dot(p,vec2(269.5,183.3)), dot(p,vec2(419.2,371.9))); return fract(sin(q)*43758.5453); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p); vec2 u = f*f*(3.0-2.0*f);
  float a = hash3(i).x, b = hash3(i+vec2(1,0)).x, c = hash3(i+vec2(0,1)).x, d = hash3(i+vec2(1,1)).x;
  return mix(mix(a,b,u.x), mix(c,d,u.x), u.y);
}
void main(){
  vec2 uv = gl_FragCoord.xy / res; vec2 p = uv * vec2(res.x/res.y, 1.0);
  float n1 = noise(p*1.3 + vec2(t*0.05, -t*0.04));
  float n2 = noise(p*1.9 - vec2(t*0.035, t*0.06) + n1);
  float n3 = noise(p*0.8 + vec2(-t*0.03, t*0.02) + n2*0.6);
  vec3 col = mix(c0, c1, smoothstep(0.2, 0.8, n1));
  col = mix(col, c2, smoothstep(0.35, 0.85, n2) * (0.6 + 0.4*uv.y));
  col = mix(col, c3, smoothstep(0.45, 0.9, n3) * (1.0 - uv.y) * 0.9);
  col = mix(col, c4, smoothstep(0.55, 0.95, n1*n2*1.6) * 0.8);
  gl_FragColor = vec4(col, 1.0);
}`;

const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);

export default function GradientMesh({ className = '', paused = false }) {
  const ref = useRef(null);
  const pausedRef = useRef(paused);
  const resumeRef = useRef(null);
  useEffect(() => {
    pausedRef.current = paused;
    if (!paused) resumeRef.current?.();
  }, [paused]);
  useEffect(() => {
    const canvas = ref.current;
    const gl = canvas?.getContext('webgl', { antialias: false, premultipliedAlpha: false });
    if (!gl) return undefined;
    const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
    const prog = gl.createProgram();
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return undefined;
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, 'p');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    COLORS.forEach((c, i) => gl.uniform3fv(gl.getUniformLocation(prog, `c${i}`), hex(c)));
    const uRes = gl.getUniformLocation(prog, 'res');
    const uT = gl.getUniformLocation(prog, 't');

    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    let raf = 0, visible = true;
    const size = () => {
      const r = canvas.getBoundingClientRect();
      canvas.width = Math.max(64, Math.round(r.width / 4));
      canvas.height = Math.max(64, Math.round(r.height / 4));
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(uRes, canvas.width, canvas.height);
    };
    let clock = 0, last = performance.now();   // paused time does not count, so it resumes where it stopped
    const draw = (now) => {
      if (!pausedRef.current) clock += now - last;
      last = now;
      gl.uniform1f(uT, (clock + 20000) / 1000);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      if (!still && visible && !pausedRef.current) raf = requestAnimationFrame(draw);
    };
    resumeRef.current = () => {
      cancelAnimationFrame(raf);
      last = performance.now();
      if (!still && visible) raf = requestAnimationFrame(draw);
    };
    size();
    draw(performance.now());
    const ro = new ResizeObserver(() => { size(); if (still || pausedRef.current) draw(performance.now()); });  // a resize clears the canvas
    ro.observe(canvas);
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      cancelAnimationFrame(raf);
      last = performance.now();
      if (visible && !still && !pausedRef.current) raf = requestAnimationFrame(draw);
    });
    io.observe(canvas);
    return () => { cancelAnimationFrame(raf); resumeRef.current = null; ro.disconnect(); io.disconnect(); };
  }, []);
  return <canvas ref={ref} aria-hidden="true" className={`block w-full h-full ${className}`} />;
}
