import React, { useCallback, useEffect, useRef, useState } from 'react';
import { X, Sparkles, Download, Loader2, AlertCircle, Music2, RotateCcw } from 'lucide-react';

/*
 * Make full song: ACE-Step 1.5 writes a new full song from the converted one (same lyrics,
 * melody and music style, new arrangement), then Lyra re-sings the vocal as Arijit Singh
 * and masters it. See backend/full_song.py.
 */
export default function FullSong({ open, onClose, job, onTrainVoice }) {
  const jobId = job?.id;
  const [info, setInfo] = useState(null);       // {installed, default_caption, runs}
  const [lyrics, setLyrics] = useState('');
  const [caption, setCaption] = useState('');
  const [strength, setStrength] = useState(0.7);
  const [mode, setMode] = useState('direct'); // direct: ACE sings as Arijit (trained voice); convert: Lyra converts
  const [current, setCurrent] = useState(null); // run being made or shown
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [hearOriginal, setHearOriginal] = useState(false);
  const pollRef = useRef(0);

  const load = useCallback(() => {
    if (!jobId) return;
    fetch(`/api/jobs/${jobId}/full_song`).then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d) return;
      setInfo(d);
      setCaption((c) => c || d.default_caption || '');
      const running = d.runs.find((r) => r.status === 'running');
      setCurrent((cur) => cur || running || d.runs[0] || null);
    }).catch(() => {});
  }, [jobId]);

  useEffect(() => { if (open) { setError(''); load(); } }, [open, load]);

  // follow the run being made
  useEffect(() => {
    if (!open || current?.status !== 'running') return undefined;
    clearTimeout(pollRef.current);
    pollRef.current = setTimeout(() => {
      fetch(`/api/jobs/${jobId}/full_song/${current.id}`).then((r) => r.json()).then((s) => {
        setCurrent(s);
        if (s.status !== 'running') load();
      }).catch(() => setCurrent((c) => ({ ...c })));
    }, 2000);
    return () => clearTimeout(pollRef.current);
  }, [open, current, jobId, load]);

  if (!open) return null;

  const make = async () => {
    setBusy(true);
    setError('');
    setHearOriginal(false);
    try {
      const res = await fetch(`/api/jobs/${jobId}/full_song`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lyrics, caption, strength, mode: info?.ace_voice_ready ? mode : 'convert' }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not start');
      setCurrent(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const running = current?.status === 'running';
  const done = current?.status === 'done';
  const pct = Math.max(2, current?.progress || 0);

  return (
    <div className="fixed inset-0 z-[85] flex items-center justify-center p-3 sm:p-6 bg-black/75 backdrop-blur-sm animate-fadeIn" onClick={onClose}>
      <div className="panel rim-glow w-full max-w-2xl max-h-[94vh] overflow-y-auto !bg-[#0f1115] p-6 space-y-5 animate-scaleIn" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2" style={{ fontFamily: 'var(--font-display)' }}>
              <Sparkles className="w-5 h-5 text-[#e5a958]" /> Make full song
            </h2>
            <p className="text-xs text-white/50 mt-1">
              A new full song made from this one: same lyrics, melody and music style with a fresh arrangement,
              sung by <span className="text-[#ffd9a1]">Arijit Singh</span>.
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-ghost btn-sm btn-icon" title="Close"><X /></button>
        </div>

        {/* result / progress */}
        {current && (
          <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4 space-y-3">
            {running && (
              <>
                <div className="flex justify-between text-xs">
                  <span className="text-white/75 flex items-center gap-2"><Loader2 className="w-3.5 h-3.5 animate-spin text-[#e5a958]" /> {current.message}</span>
                  <span className="font-mono text-[#e5a958]">{current.progress || 0}%</span>
                </div>
                <div className="h-2 rounded-full bg-white/10 overflow-hidden"><div className="h-full bg-[#e5a958] transition-all" style={{ width: `${pct}%` }} /></div>
                <p className="text-[11px] text-white/40">You can close this window; the song keeps being made. A 3-minute song takes a few minutes.</p>
              </>
            )}
            {current.status === 'error' && (
              <div className="flex gap-2 items-start text-xs text-rose-200"><AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-px" /><span className="break-words">{current.message}</span></div>
            )}
            {done && (
              <>
                <div className="flex items-center justify-between gap-2">
                  <div className="text-sm font-semibold flex items-center gap-2"><Music2 className="w-4 h-4 text-[#3fe0c5]" /> {hearOriginal ? 'Before Arijit (song engine voice)' : 'Full song: Arijit Singh'}</div>
                  <button type="button" className="text-[11px] text-white/50 hover:text-white underline" onClick={() => setHearOriginal((v) => !v)}>
                    {hearOriginal ? 'Hear Arijit version' : 'Hear before Arijit'}
                  </button>
                </div>
                <audio key={hearOriginal ? 'ai' : 'final'} src={hearOriginal ? current.urls.ai_voice : current.urls.master_mp3} controls className="w-full" />
                <div className="flex flex-wrap gap-2">
                  <a href={current.download.master_mp3} className="btn btn-primary btn-sm"><Download /> MP3</a>
                  <a href={current.download.master_wav} className="btn btn-secondary btn-sm"><Download /> WAV</a>
                  {current.lyrics && (
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => setLyrics(current.lyrics)} title="Put these lyrics in the box below to fix words and make it again">
                      <RotateCcw /> Edit lyrics &amp; make again
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {/* settings */}
        <div className="space-y-4">
          <label className="block space-y-1.5">
            <span className="text-xs text-white/70">Lyrics</span>
            <textarea
              value={lyrics} onChange={(e) => setLyrics(e.target.value)} rows={5}
              placeholder="Leave empty to use this song's own lyrics (Lyra reads them from the song). Or paste them here to fix any words."
              className="w-full rounded-lg bg-black/30 border border-white/10 px-3 py-2 text-sm outline-none focus:border-[#e5a958]/60 resize-y"
            />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs text-white/70">Style</span>
            <input
              value={caption} onChange={(e) => setCaption(e.target.value)} maxLength={512}
              className="w-full rounded-lg bg-black/30 border border-white/10 px-3 py-2 text-sm outline-none focus:border-[#e5a958]/60"
            />
          </label>
          <label className="block">
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-white/70">How close to the original</span>
              <span className="font-mono text-[#e5a958]">{Math.round(strength * 100)}%</span>
            </div>
            <input type="range" min={0.3} max={1} step={0.05} value={strength} onChange={(e) => setStrength(parseFloat(e.target.value))}
              className="lyra-range w-full cursor-pointer"
              style={{ background: `linear-gradient(90deg, #e5a958 ${((strength - 0.3) / 0.7) * 100}%, rgba(255,255,255,0.1) ${((strength - 0.3) / 0.7) * 100}%)` }} />
            <div className="flex justify-between text-[10px] text-white/35 mt-1"><span>More creative</span><span>Same melody &amp; feel</span></div>
          </label>
          <div className="space-y-1.5">
            <div className="flex items-center gap-2 text-xs text-white/60">Voice: <span className="chip chip-gold">Arijit Singh</span></div>
            {info?.ace_voice_ready ? (
              <div className="flex flex-wrap gap-1.5">
                {[{ id: 'direct', label: 'ACE sings as Arijit', sub: 'best quality, no conversion' },
                  { id: 'convert', label: 'Convert with Lyra', sub: 'closest timbre' }].map((o) => (
                  <button key={o.id} type="button" onClick={() => setMode(o.id)}
                    className={`rounded-lg border px-3 py-1.5 text-xs ${mode === o.id ? 'border-[#e5a958]/60 bg-[#e5a958]/15 text-[#ffd9a1]' : 'border-white/10 bg-white/[0.03] text-white/70'}`}>
                    {o.label} <span className="text-white/40">· {o.sub}</span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-[11px] text-white/45">
                The song engine's voice is converted to Arijit by Lyra.{' '}
                {onTrainVoice && <button type="button" className="underline hover:text-white" onClick={onTrainVoice}>Train his voice for ACE</button>}
                {' '}to skip conversion for cleaner audio.
              </p>
            )}
          </div>
          {info && !info.installed && (
            <p className="text-[11px] text-amber-200/80">First time only: Lyra installs the song engine (ACE-Step 1.5) before making the song. That adds about 5–10 minutes.</p>
          )}
          {error && <p className="text-xs text-rose-300">{error}</p>}
          <button type="button" className="btn btn-primary w-full" onClick={make} disabled={busy || running}>
            {running ? <><Loader2 className="animate-spin" /> Making your song...</> : <><Sparkles /> {done ? 'Make another version' : 'Make full song'}</>}
          </button>
        </div>

        {info?.runs?.length > 1 && (
          <div className="space-y-1.5 border-t border-white/[0.06] pt-4">
            <div className="text-[11px] text-white/45">Earlier versions</div>
            {info.runs.filter((r) => r.id !== current?.id).map((r) => (
              <button key={r.id} type="button" onClick={() => { setCurrent(r); setHearOriginal(false); }}
                className="w-full flex items-center justify-between gap-2 rounded-lg border border-white/10 bg-white/[0.03] hover:bg-white/[0.07] px-3 py-2 text-xs">
                <span>{new Date((r.created_at || 0) * 1000).toLocaleString()} · {Math.round((r.strength || 0) * 100)}% close</span>
                <span className={r.status === 'done' ? 'text-emerald-300' : r.status === 'error' ? 'text-rose-300' : 'text-amber-200'}>{r.status}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
