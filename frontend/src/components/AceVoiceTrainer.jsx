import React, { useCallback, useEffect, useState } from 'react';
import { X, Upload, Loader2, Trash2, Play, Square, CheckCircle2, AlertCircle, GraduationCap, RotateCcw, ListMusic } from 'lucide-react';

/** Status of an ACE voice (polled). */
export function useAceVoice(voice = 'arijit', active = true, everyMs = 20000) {
  const [status, setStatus] = useState(null);
  const load = useCallback(() => fetch(`/api/ace_voices/${voice}`)
    .then((r) => (r.ok ? r.json() : null)).then((d) => d && setStatus(d)).catch(() => {}), [voice]);
  useEffect(() => {
    if (!active) return undefined;
    load();
    const id = setInterval(load, everyMs);
    return () => clearInterval(id);
  }, [active, everyMs, load]);
  return [status, setStatus, load];
}

const PRESETS = [
  { id: 'quick', label: 'Quick', sub: '60 epochs' },
  { id: 'standard', label: 'Standard', sub: '100 epochs' },
  { id: 'best', label: 'Best', sub: '150 epochs' },
];

/*
 * Train ACE-Step 1.5 to sing in Arijit Singh's voice (a LoRA). Songs are kept on
 * Google Drive, training saves checkpoints and can continue after a disconnect.
 * See backend/ace_voice.py.
 */
export default function AceVoiceTrainer({ open, onClose, voice = 'arijit' }) {
  const [status, setStatus, load] = useAceVoice(voice, open, 4000);
  const [uploading, setUploading] = useState(false);
  const [preset, setPreset] = useState('standard');
  const [error, setError] = useState('');
  const [playlist, setPlaylist] = useState('');
  const [limit, setLimit] = useState(40);
  const [showLog, setShowLog] = useState(false);

  useEffect(() => { if (open) setError(''); }, [open]);
  if (!open) return null;

  const call = async (url, opts) => {
    setError('');
    try {
      const res = await fetch(url, opts);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || (res.status >= 500
          ? `The server didn't answer (${res.status}). If training is running, it keeps going; refresh in a moment.`
          : `Request failed (${res.status})`));
      }
      if (data.songs) setStatus(data);
      return data;
    } catch (e) {
      setError(e.message);
      return null;
    }
  };
  const upload = async (files) => {
    if (!files?.length) return;
    setUploading(true);
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append('files', f));
    await call(`/api/ace_voices/${voice}/songs`, { method: 'POST', body: fd });
    setUploading(false);
  };
  const remove = (name) => call(`/api/ace_voices/${voice}/songs/${encodeURIComponent(name)}`, { method: 'DELETE' });
  const train = (restart = false) => call(`/api/ace_voices/${voice}/train`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ preset, restart }),
  }).then(load);
  const importPlaylist = () => call(`/api/ace_voices/${voice}/import`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url: playlist.trim(), limit, train: true, preset }),
  }).then(load);
  const stop = () => call(`/api/ace_voices/${voice}/stop`, { method: 'POST' }).then(load);
  const useCheckpoint = () => call(`/api/ace_voices/${voice}/use_checkpoint`, { method: 'POST' }).then(load);

  const st = status || {};
  const songs = st.songs || [];
  const running = st.running;
  const canResume = ['interrupted', 'stopped', 'error'].includes(st.state) && st.checkpoints?.length > 0;

  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center p-3 sm:p-6 bg-black/75 backdrop-blur-sm animate-fadeIn" onClick={onClose}>
      <div className="panel rim-glow w-full max-w-2xl max-h-[94vh] overflow-y-auto !bg-[#0f1115] p-6 space-y-5 animate-scaleIn" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2" style={{ fontFamily: 'var(--font-display)' }}>
              <GraduationCap className="w-5 h-5 text-[#e5a958]" /> Train {st.name || 'Arijit Singh'} voice for ACE
            </h2>
            <p className="text-xs text-white/50 mt-1">
              Teach ACE-Step to sing in his voice. Done once; after that the <b>ACE · Arijit</b> engine and
              Make full song sing as him directly, with no conversion.
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-ghost btn-sm btn-icon" title="Close"><X /></button>
        </div>

        {/* state */}
        {st.ready && !running && (
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-100 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400" /> The voice is ready{st.epoch ? ` (trained to epoch ${st.epoch})` : ''}. Pick the ACE engine to use it.
          </div>
        )}
        {running && (
          <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3 space-y-2">
            <div className="flex justify-between text-xs">
              <span className="text-white/75 flex items-center gap-2"><Loader2 className="w-3.5 h-3.5 animate-spin text-[#e5a958]" /> {st.message}</span>
              <span className="font-mono text-[#e5a958]">{st.progress || 0}%</span>
            </div>
            <div className="h-2 rounded-full bg-white/10 overflow-hidden"><div className="h-full bg-[#e5a958] transition-all" style={{ width: `${Math.max(2, st.progress || 0)}%` }} /></div>
            {st.state === 'downloading' && st.download_total > 0 && (
              <div className="text-[11px] text-white/55">Downloaded {st.downloaded || 0} of {st.download_total} songs{st.download_errors?.length ? ` · ${st.download_errors.length} failed` : ''}. Training starts by itself afterwards.</div>
            )}
            <p className="text-[11px] text-white/40">Takes a few hours. You can close this window; keep Colab running. Progress is saved every 5 epochs.</p>
            <div className="flex items-center gap-3">
              <button type="button" className="btn btn-secondary btn-sm" onClick={stop}><Square /> Stop</button>
              {st.log_tail?.length > 0 && (
                <button type="button" className="text-[11px] text-white/45 hover:text-white underline" onClick={() => setShowLog((v) => !v)}>
                  {showLog ? 'Hide details' : 'Show details'}
                </button>
              )}
            </div>
            {showLog && st.log_tail?.length > 0 && (
              <pre className="max-h-48 overflow-auto rounded-lg bg-black/40 border border-white/10 p-2 text-[10px] leading-snug text-white/60 whitespace-pre-wrap select-text">{st.log_tail.join('\n')}</pre>
            )}
          </div>
        )}
        {!running && ['interrupted', 'stopped', 'error'].includes(st.state) && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-100 space-y-2">
            <div className="flex gap-2"><AlertCircle className="w-4 h-4 text-amber-300 shrink-0" /> <span className="break-words">{st.message}</span></div>
            {st.log_tail?.length > 0 && (
              <details className="text-[10px] text-white/50">
                <summary className="cursor-pointer">Show details</summary>
                <pre className="mt-1 max-h-48 overflow-auto rounded-lg bg-black/40 border border-white/10 p-2 leading-snug whitespace-pre-wrap select-text">{st.log_tail.join('\n')}</pre>
              </details>
            )}
            {canResume && (
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn btn-primary btn-sm" onClick={() => train(false)}><Play /> Continue training (from epoch {st.checkpoints[st.checkpoints.length - 1]})</button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={useCheckpoint}>Use it as it is now</button>
              </div>
            )}
          </div>
        )}

        {/* songs from a YouTube playlist */}
        {!running && (
          <div className="rounded-xl border border-[#e5a958]/25 bg-[#e5a958]/[0.04] p-3 space-y-2">
            <div className="text-xs text-white/75 flex items-center gap-2"><ListMusic className="w-4 h-4 text-[#e5a958]" /> From a YouTube playlist of his songs</div>
            <div className="flex gap-2">
              <input value={playlist} onChange={(e) => setPlaylist(e.target.value)} placeholder="https://youtube.com/playlist?list=..."
                className="flex-1 min-w-0 rounded-lg bg-black/30 border border-white/10 px-3 py-2 text-xs font-mono outline-none focus:border-[#e5a958]/60" />
              <select value={limit} onChange={(e) => setLimit(parseInt(e.target.value, 10))}
                className="rounded-lg bg-black/30 border border-white/10 px-2 text-xs outline-none" title="How many songs to take">
                {[20, 30, 40, 50].map((n) => <option key={n} value={n}>{n} songs</option>)}
              </select>
            </div>
            <button type="button" className="btn btn-primary btn-sm w-full" disabled={!playlist.includes('list=')} onClick={importPlaylist}>
              <GraduationCap /> Download {limit} songs &amp; train
            </button>
            <p className="text-[11px] text-white/40">Skips slowed, lofi, live, mashup, jukebox and very long videos. Downloads go through your
              computer's download helper when it's running (Colab is often blocked by YouTube).</p>
          </div>
        )}
        {st.playlist_skipped?.length > 0 && !running && (
          <div className="text-[11px] text-white/45">Left out from the playlist: {st.playlist_skipped.filter((x) => x.why !== 'already added').slice(0, 6).map((x) => `${x.song} (${x.why})`).join('; ')}</div>
        )}
        {st.download_errors?.length > 0 && !running && (
          <div className="text-[11px] text-amber-200/80">Could not download: {st.download_errors.slice(0, 5).map((x) => x.song).join('; ')}{st.download_errors.length > 5 ? ` and ${st.download_errors.length - 5} more` : ''}</div>
        )}

        {/* songs */}
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="text-white/70">Songs <span className="text-white/40">({songs.length}; 15–30 clean studio songs work best)</span></span>
          </div>
          <label className={`flex flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed px-4 py-5 cursor-pointer ${running || uploading ? 'opacity-50 pointer-events-none' : 'border-white/15 bg-white/[0.02] hover:bg-white/[0.05]'}`}>
            {uploading ? <Loader2 className="w-5 h-5 animate-spin text-[#e5a958]" /> : <Upload className="w-5 h-5 text-[#3fe0c5]" />}
            <span className="text-sm">{uploading ? 'Uploading...' : 'Add Arijit songs (you can pick many at once)'}</span>
            <span className="text-[11px] text-white/40">Studio versions where he sings alone. No live, duets, remixes or slowed edits.</span>
            <input type="file" accept="audio/*" multiple className="hidden" onChange={(e) => { upload(e.target.files); e.target.value = ''; }} />
          </label>
          {songs.length > 0 && (
            <div className="max-h-48 overflow-y-auto rounded-lg border border-white/10 divide-y divide-white/[0.06]">
              {songs.map((s) => (
                <div key={s.name} className="flex items-center gap-2 px-3 py-1.5 text-xs">
                  <span className="truncate flex-1">{s.name}</span>
                  <span className="text-white/40 font-mono">{s.size_mb} MB</span>
                  {!running && <button type="button" className="text-white/40 hover:text-rose-300" onClick={() => remove(s.name)} title="Remove"><Trash2 className="w-3.5 h-3.5" /></button>}
                </div>
              ))}
            </div>
          )}
          {st.skipped?.length > 0 && (
            <div className="text-[11px] text-amber-200/80">Skipped in the last preparation: {st.skipped.map((x) => `${x.song} (${x.why})`).join('; ')}</div>
          )}
        </div>

        {/* train */}
        {!running && (
          <div className="space-y-3 border-t border-white/[0.06] pt-4">
            <div className="flex flex-wrap gap-1.5">
              {PRESETS.map((p) => (
                <button key={p.id} type="button" onClick={() => setPreset(p.id)}
                  className={`rounded-lg border px-3 py-1.5 text-xs ${preset === p.id ? 'border-[#e5a958]/60 bg-[#e5a958]/15 text-[#ffd9a1]' : 'border-white/10 bg-white/[0.03] text-white/70'}`}>
                  {p.label} <span className="text-white/40">{p.sub}</span>
                </button>
              ))}
            </div>
            <button type="button" className="btn btn-primary w-full" disabled={songs.length < 5} onClick={() => train(false)}>
              <GraduationCap /> {st.ready ? 'Train again' : 'Prepare & train'} {songs.length < 5 ? '(add at least 5 songs)' : ''}
            </button>
            {(st.ready || st.checkpoints?.length > 0) && (
              <button type="button" className="text-[11px] text-white/45 hover:text-white underline inline-flex items-center gap-1" onClick={() => train(true)}>
                <RotateCcw className="w-3 h-3" /> Start over from scratch (re-reads all songs)
              </button>
            )}
            <p className="text-[11px] text-white/40">
              Lyra reads each song's lyrics, cuts them into 30–60 s pieces, then trains. On a Colab T4 expect a few hours;
              Kaggle's GPUs are a safer choice for long runs. Personal use only: releasing songs in a real singer's voice
              can break rights and platform rules.
            </p>
          </div>
        )}
        {error && <p className="text-xs text-rose-300">{error}</p>}
      </div>
    </div>
  );
}
