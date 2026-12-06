import React, { useCallback, useEffect, useState } from 'react';
import { X, GraduationCap, Square, Play, RotateCcw, ListMusic, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react';

/** Seed-VC training status of one singer (polled). */
export function useSeedvcVoice(modelId, active = true, everyMs = 15000) {
  const [status, setStatus] = useState(null);
  const load = useCallback(() => {
    if (!modelId || modelId === 'raw') return Promise.resolve();
    return fetch(`/api/seedvc_voices/${modelId}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setStatus(d)).catch(() => {});
  }, [modelId]);
  useEffect(() => {
    if (!active) return undefined;
    load();
    const id = setInterval(load, everyMs);
    return () => clearInterval(id);
  }, [active, everyMs, load]);
  return [status, setStatus, load];
}

const PRESETS = [
  { id: 'quick', label: 'Quick', sub: '2,000 steps · ~45 min' },
  { id: 'standard', label: 'Standard', sub: '3,500 steps · ~1.3 h' },
  { id: 'best', label: 'Best', sub: '5,000 steps · ~2 h' },
];
const SONG_COUNTS = [15, 20, 25, 30, 40];

/*
 * Train Seed-VC on a singer's songs (backend/seedvc_voice.py): download a YouTube playlist,
 * clean the vocals, cut clips and fine-tune. Progress is saved every 500 steps and continues
 * after a Kaggle restart.
 */
export default function SeedVCTrainer({ open, onClose, modelId, singerName }) {
  const [status, setStatus, load] = useSeedvcVoice(modelId, open, 4000);
  const [playlist, setPlaylist] = useState('');
  const [count, setCount] = useState(25);
  const [preset, setPreset] = useState('best');
  const [error, setError] = useState('');
  const [showLog, setShowLog] = useState(false);
  const [bothGpus, setBothGpus] = useState(true);
  useEffect(() => { if (open) setError(''); }, [open]);
  if (!open) return null;

  const st = status || {};
  const name = st.name || singerName || 'this singer';
  const running = st.running;
  const canContinue = !running && ['stopped', 'error'].includes(st.state) && (st.songs >= 5);

  const call = async (path, body) => {
    setError('');
    try {
      const res = await fetch(`/api/seedvc_voices/${modelId}/${path}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
      setStatus(data);
    } catch (e) {
      setError(e.message);
    }
    load();
  };
  const multi = (st.gpu_count || 0) > 1;
  const startFromPlaylist = () => call('train', { playlist_url: playlist.trim(), songs: count, preset, both_gpus: multi && bothGpus });
  const cont = () => call('train', { preset: st.preset || preset, both_gpus: multi && bothGpus });
  const restart = () => {
    if (window.confirm('Train again from the beginning? The songs and clean clips are kept; only the training restarts.')) {
      call('train', { preset, restart: true, both_gpus: multi && bothGpus });
    }
  };
  const stop = () => call('stop');

  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center p-3 sm:p-6 bg-[#f1efff]/60 backdrop-blur-xl animate-fadeIn" onClick={onClose}>
      <div className="panel rim-glow w-full max-w-xl max-h-[94vh] overflow-y-auto p-6 space-y-5 animate-scaleIn" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2 text-white" style={{ fontFamily: 'var(--font-display)' }}>
              <GraduationCap className="w-5 h-5 text-[#00a99a]" /> Train Seed-VC on {name}
            </h2>
            <p className="text-xs text-white/55 mt-1">
              Seed-VC learns {name}'s real voice from his songs: clearer Hindi words with a closer likeness.
              Done once; after that the <b>Seed-VC</b> engine sings as him.
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-secondary btn-sm btn-icon" title="Close"><X /></button>
        </div>

        {st.seedvc_installed === false && (
          <div className="rounded-2xl border border-amber-300/60 bg-amber-50 p-3 text-xs text-amber-800">
            Seed-VC isn't installed yet. Start Lyra with Seed-VC switched on and wait for "Seed-VC is installed and ready".
          </div>
        )}

        {st.trained && !running && (
          <div className="rounded-2xl border border-emerald-300/60 bg-emerald-50 p-3 text-sm text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" /> {name}'s Seed-VC voice is trained and in use. Pick Seed-VC on the song page.
          </div>
        )}

        {running && (
          <div className="panel-inset p-3 space-y-2">
            <div className="flex justify-between gap-3 text-xs">
              <span className="text-white/75 flex items-center gap-2 min-w-0"><Loader2 className="w-3.5 h-3.5 animate-spin text-[#00a99a] shrink-0" /> <span className="truncate">{st.message}</span></span>
              <span className="font-mono text-[#00a99a] shrink-0">{st.progress || 0}%</span>
            </div>
            <div className="progress-track"><div className="progress-fill" style={{ width: `${Math.max(2, st.progress || 0)}%` }} /></div>
            <div className="text-[11px] text-white/50">
              {st.state === 'downloading' && st.download_total > 0 && <>Step 1 of 3 · downloaded {st.downloaded || 0} of {st.download_total} songs{st.download_errors?.length ? ` · ${st.download_errors.length} failed` : ''}</>}
              {st.state === 'preparing' && <>Step 2 of 3 · cleaning vocals and cutting clips ({st.clips || 0} clips so far)</>}
              {st.state === 'training' && <>Step 3 of 3 · training on {st.clip_minutes || '…'} min of singing{st.loss ? ` · loss ${st.loss}` : ''}</>}
            </div>
            <p className="text-[11px] text-white/40">
              {st.gpus > 1
                ? 'Training on both GPUs: please don\'t convert songs until it finishes. '
                : 'You can close this window and keep converting songs (training uses the second GPU). '}
              Keep the Kaggle cell running; progress is saved every 500 steps.
            </p>
            <div className="flex items-center gap-3">
              <button type="button" className="btn btn-secondary btn-sm" onClick={stop}><Square /> Stop</button>
              <button type="button" className="text-[11px] text-white/45 hover:text-white underline" onClick={() => setShowLog((v) => !v)}>{showLog ? 'Hide details' : 'Show details'}</button>
            </div>
          </div>
        )}

        {!running && ['stopped', 'error'].includes(st.state) && (
          <div className="rounded-2xl border border-amber-300/60 bg-amber-50 p-3 text-xs text-amber-800 space-y-2">
            <div className="flex gap-2"><AlertCircle className="w-4 h-4 shrink-0" /> <span className="break-words">{st.message}</span></div>
            {canContinue && (
              <button type="button" className="btn btn-primary btn-sm" onClick={cont}>
                <Play /> Continue{st.saved_step ? ` from step ${st.saved_step}` : ''}
              </button>
            )}
            <button type="button" className="ml-3 text-[11px] underline" onClick={() => setShowLog((v) => !v)}>{showLog ? 'Hide details' : 'Show details'}</button>
          </div>
        )}
        {showLog && st.log_tail?.length > 0 && (
          <pre className="max-h-48 overflow-auto rounded-xl bg-[#0a2540] text-[#e3e8ee] p-3 text-[10px] leading-snug whitespace-pre-wrap select-text">{st.log_tail.join('\n')}</pre>
        )}

        {!running && multi && (
          <button type="button" onClick={() => setBothGpus(!bothGpus)} className="w-full option-card !py-2.5" aria-pressed={bothGpus}>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-white">Use both GPUs</span>
              <span className="block text-[11px] text-white/45">{bothGpus ? 'About 1.7× faster; songs can\'t be converted while it trains' : 'Slower; trains on the second GPU so you can keep converting songs'}</span>
            </span>
            <span className="switch" data-on={bothGpus} />
          </button>
        )}

        {!running && (
          <div className="space-y-3">
            <div className="panel-inset p-3 space-y-2.5">
              <div className="text-xs text-white/75 flex items-center gap-2"><ListMusic className="w-4 h-4 text-[#00a99a]" /> YouTube playlist of {name}'s songs</div>
              <input value={playlist} onChange={(e) => setPlaylist(e.target.value)} placeholder="https://youtube.com/playlist?list=..."
                className="w-full rounded-xl bg-[#ffffff] border border-white/10 px-3 py-2 text-xs font-mono outline-none focus:border-[#00a99a]/60 select-text" />
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-white/55">
                <span>Songs to use</span>
                <div className="seg">
                  {SONG_COUNTS.map((n) => (
                    <button key={n} type="button" className="seg-item !h-7 !px-2.5 !text-[11px]" data-active={count === n} data-tone="teal" onClick={() => setCount(n)}>{n}</button>
                  ))}
                </div>
                {count === 25 && <span className="text-[#00a99a]">recommended</span>}
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-white/55">
                <span>Quality</span>
                <div className="seg">
                  {PRESETS.map((p) => (
                    <button key={p.id} type="button" className="seg-item !h-7 !px-2.5 !text-[11px]" data-active={preset === p.id} data-tone="teal" onClick={() => setPreset(p.id)} title={p.sub}>{p.label}</button>
                  ))}
                </div>
                <span>{PRESETS.find((p) => p.id === preset)?.sub}</span>
              </div>
              <button type="button" className="btn btn-teal w-full" disabled={!playlist.includes('list=') || st.seedvc_installed === false} onClick={startFromPlaylist}>
                <GraduationCap /> Download {count} songs &amp; train
              </button>
              <p className="text-[11px] text-white/40">
                Best: clean, solo songs (a cappella "vocals only" playlists are ideal). Live, remix, slowed, lofi, mashup and duet
                videos are skipped. Downloads go through your computer's download helper when it's running. Songs already
                downloaded are reused.
              </p>
            </div>
            {st.songs > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-white/55">
                <span>{st.songs} songs saved{st.clips ? ` · ${st.clips} clean clips${st.clip_minutes ? ` (${st.clip_minutes} min)` : ''}` : ''}</span>
                {(st.trained || st.saved_step > 0) && (
                  <button type="button" className="underline inline-flex items-center gap-1 hover:text-white" onClick={restart}><RotateCcw className="w-3 h-3" /> Train again from the start</button>
                )}
              </div>
            )}
            {st.download_errors?.length > 0 && (
              <div className="text-[11px] text-amber-700">Could not download: {st.download_errors.slice(0, 4).map((x) => x.song).join('; ')}{st.download_errors.length > 4 ? ` and ${st.download_errors.length - 4} more` : ''}</div>
            )}
          </div>
        )}
        {error && <p className="text-xs text-rose-600">{error}</p>}
      </div>
    </div>
  );
}
