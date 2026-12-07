import React, { useCallback, useEffect, useState } from 'react';
import { X, GraduationCap, Square, Play, RotateCcw, ListMusic, CheckCircle2, AlertCircle, Loader2, Upload, Trash2 } from 'lucide-react';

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

// time on Kaggle T4s, measured on the first real run (about 3.2 s per step on one GPU)
const PRESETS = [
  { id: 'quick', label: 'Quick', one: '~1.8 h', two: '~1 h' },
  { id: 'standard', label: 'Standard', one: '~3 h', two: '~1.8 h' },
  { id: 'best', label: 'Best', one: '~4.5 h', two: '~2.6 h' },
];
const SONG_COUNTS = [15, 20, 25, 30, 40];

/** TITAN RVC training status of one singer (polled). */
export function useTitan(modelId, active = true, everyMs = 10000) {
  const [t, setT] = useState(null);
  const load = useCallback(() => {
    if (!modelId || modelId === 'raw') { setT(null); return Promise.resolve(); }
    return fetch(`/api/titan/${modelId}`).then((r) => (r.ok ? r.json() : null)).then((d) => setT(d)).catch(() => {});
  }, [modelId]);
  useEffect(() => {
    if (!active) return undefined;
    load();
    const id = setInterval(load, everyMs);
    return () => clearInterval(id);
  }, [active, everyMs, load]);
  return [t, setT, load];
}

const TITAN_PRESETS = [
  { id: 'standard', label: 'Standard', time: '~1.5 h' },
  { id: 'best', label: 'Best', time: '~2.5 h' },
];

/*
 * TITAN RVC (backend/titan_rvc.py): a smoother 48 kHz RVC model trained on the same clean clips,
 * starting from the TITAN pretrain. When done, RVC sings with it automatically.
 */
function TitanPanel({ modelId, name, clips }) {
  const [t, setT] = useTitan(modelId, true, 5000);
  const [preset, setPreset] = useState('standard');
  const [err, setErr] = useState('');
  const [showLog, setShowLog] = useState(false);
  const call = async (path, body) => {
    setErr('');
    try {
      const res = await fetch(`/api/titan/${modelId}/${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(d.detail || `Server replied ${res.status}`);
      setT(d);
    } catch (e) { setErr(e.message); }
  };
  const st = t || {};
  const canContinue = !st.running && ['stopped', 'error'].includes(st.state) && st.saved_step > 0;
  return (
    <div className="rounded-2xl p-4 space-y-3 bg-gradient-to-br from-[#635bff]/10 to-[#e5468f]/8 border border-[#ffffff]/80">
      <div>
        <div className="text-sm font-bold text-white flex items-center gap-2" style={{ fontFamily: 'var(--font-display)' }}>
          <span className="h-5 px-2 rounded-full grid place-items-center text-[10px] font-bold bg-gradient-to-r from-[#635bff] to-[#e5468f]" style={{ color: '#ffffff' }}>TITAN</span>
          Smoother RVC for {name}
        </div>
        <p className="text-xs text-white/60 mt-1">
          Trains a new 48 kHz RVC model on the same clean clips, starting from TITAN. Fewer cracks, more air, same likeness.
          When it's done, RVC sings with it automatically. {(t?.gpu_count || 0) > 1 ? 'Trains on both GPUs.' : 'Trains on the GPU.'} Progress is saved every 500 steps.
        </p>
      </div>
      {st.installed && (
        <div className="rounded-xl border border-emerald-300/60 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {st.using_step
            ? <span>Using the model from <b>step {st.using_step}</b>{st.total_steps ? ` of ${st.total_steps}` : ''}. {st.running ? 'Training continues; the final model replaces it when done.' : 'Press Continue any time to train it further.'}</span>
            : <span>TITAN model is trained and in use. Pick <b>RVC · TITAN</b> on the song page.</span>}
        </div>
      )}
      {st.pretrain && (
        <p className={`text-[11px] ${st.pretrain === 'titan' ? 'text-emerald-700' : 'text-amber-700'}`}>
          {st.pretrain === 'titan' ? 'Started from the TITAN model.' : 'TITAN could not be loaded, so this trained from the normal RVC v2 model (less smooth). Check the log.'}
        </p>
      )}
      {st.installed && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] text-white/55">Compare:</span>
          {[[true, 'TITAN model'], [false, 'Original RVC model']].map(([on, label]) => (
            <button key={label} type="button" onClick={() => call('enable', { on })}
              className={`h-8 px-3 rounded-full text-xs font-semibold border transition cursor-pointer ${st.enabled === on ? 'bg-[#0a2540] border-[#0a2540]' : 'bg-[#ffffff] border-[#0a2540]/10 text-white/70'}`}
              style={st.enabled === on ? { color: '#ffffff' } : undefined}>{label}</button>
          ))}
        </div>
      )}
      {st.saved_step > 0 && st.state !== 'done' && st.saved_step !== st.using_step && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => call('use_now')} className="btn btn-secondary btn-sm"><CheckCircle2 /> Use step {st.saved_step} now</button>
          <span className="text-[11px] text-white/50">Try the model saved so far. {st.running ? 'Stop training before converting songs (they share the GPUs).' : ''}</span>
        </div>
      )}
      {st.running ? (
        <div className="space-y-2">
          <div className="flex justify-between gap-3 text-xs">
            <span className="text-white/75 flex items-center gap-2 min-w-0"><Loader2 className="w-3.5 h-3.5 animate-spin text-[#635bff] shrink-0" /> <span className="truncate">{st.message}</span></span>
            <span className="font-mono text-[#635bff] shrink-0">{Math.round(st.progress || 0)}%</span>
          </div>
          <div className="h-1.5 rounded-full bg-[#0a2540]/[0.06] overflow-hidden"><div className="h-full bg-gradient-to-r from-[#635bff] to-[#e5468f] transition-all" style={{ width: `${st.progress || 0}%` }} /></div>
          <button type="button" onClick={() => call('stop')} className="btn btn-secondary btn-sm"><Square /> Stop (saves progress)</button>
        </div>
      ) : clips > 0 ? (
        <div className="space-y-2.5">
          {st.state === 'error' ? (
            <div className="rounded-xl border border-[#fecdd3] bg-[#fff1f2] px-3 py-2 text-xs text-[#9f1239] space-y-1.5">
              <div className="flex items-start gap-2"><AlertCircle className="w-4 h-4 shrink-0 text-[#e11d48]" /> <span><b>TITAN training failed:</b> {st.message}</span></div>
              {st.log_tail?.length > 0 && (
                <button type="button" onClick={() => setShowLog((v) => !v)} className="underline text-[11px]">{showLog ? 'Hide' : 'Show'} details</button>
              )}
              {showLog && <pre className="max-h-40 overflow-auto whitespace-pre-wrap text-[10px] font-mono bg-[#ffffff] rounded-lg p-2 text-[#0a2540]/80">{st.log_tail.join('\n')}</pre>}
            </div>
          ) : st.state && st.state !== 'done' && st.message && <p className="text-[11px] text-white/55">{st.message}</p>}
          <div className="flex flex-wrap gap-2">
            {TITAN_PRESETS.map((p) => (
              <button key={p.id} type="button" onClick={() => setPreset(p.id)}
                className={`h-9 px-3 rounded-full text-xs font-semibold border transition cursor-pointer ${preset === p.id ? 'bg-[#0a2540] border-[#0a2540]' : 'bg-[#ffffff] border-[#0a2540]/10 text-white/70'}`}
                style={preset === p.id ? { color: '#ffffff' } : undefined}>
                {p.label} · {p.time}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            {canContinue && <button type="button" onClick={() => call('train', { preset: st.preset || preset })} className="btn btn-primary btn-sm"><Play /> Continue from step {st.saved_step}</button>}
            <button type="button" onClick={() => call('train', { preset, restart: true })} className={canContinue ? 'btn btn-secondary btn-sm' : 'btn btn-primary btn-sm'}>
              {st.installed ? <><RotateCcw /> Train TITAN again</> : <><Play /> Train TITAN model</>}
            </button>
          </div>
        </div>
      ) : (
        <p className="text-[11px] text-white/55">Add songs above first: TITAN trains on the same clean clips.</p>
      )}
      {st.state !== 'error' && st.log_tail?.length > 0 && (
        <div>
          <button type="button" onClick={() => setShowLog((v) => !v)} className="text-[11px] text-white/50 underline">{showLog ? 'Hide' : 'Show'} training log</button>
          {showLog && <pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap text-[10px] font-mono bg-[#ffffff] rounded-lg p-2 text-[#0a2540]/80">{st.log_tail.join('\n')}</pre>}
        </div>
      )}
      {err && <p className="text-xs text-rose-600">{err}</p>}
    </div>
  );
}

/*
 * Train Seed-VC on a singer's songs (backend/seedvc_voice.py): download a YouTube playlist,
 * clean the vocals, cut clips and fine-tune. Progress is saved every 500 steps and continues
 * after a Kaggle restart.
 */
export default function SeedVCTrainer({ open, onClose, modelId, singerName, isPersonal = false, onDeleted }) {
  const [status, setStatus, load] = useSeedvcVoice(modelId, open, 4000);
  const [playlist, setPlaylist] = useState('');
  const [count, setCount] = useState(25);
  const [preset, setPreset] = useState('best');
  const [error, setError] = useState('');
  const [showLog, setShowLog] = useState(false);
  const [bothGpus, setBothGpus] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [withMusic, setWithMusic] = useState(false);
  const [uploadNote, setUploadNote] = useState('');
  useEffect(() => { if (open) setError(''); }, [open]);
  if (!open) return null;

  const st = status || {};
  const name = st.name || singerName || 'this singer';
  const whose = isPersonal ? 'your' : `${name}'s`;
  // Files go up one at a time: the Kaggle link (Cloudflare tunnel) refuses requests over 100 MB.
  const upload = async (files) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    const tooBig = list.filter((f) => f.size > 95 * 1024 * 1024);
    const ok = list.filter((f) => f.size <= 95 * 1024 * 1024);
    setUploading(true);
    setError('');
    let done = 0;
    for (const f of ok) {
      setUploadNote(`Uploading ${done + 1} of ${ok.length}: ${f.name}`);
      try {
        const fd = new FormData();
        fd.append('files', f);
        fd.append('has_music', withMusic ? 'true' : 'false');
        const res = await fetch(`/api/seedvc_voices/${modelId}/songs`, { method: 'POST', body: fd });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.detail || `Upload failed (${res.status})`);
        setStatus(data);
        done += 1;
      } catch (e) {
        setError(`${f.name}: ${e.message}`);
      }
    }
    setUploadNote(tooBig.length
      ? `${done} uploaded. Too big (over 100 MB): ${tooBig.map((f) => f.name).join(', ')}. Save them as MP3 (about 10x smaller) and add them again.`
      : `${done} file${done === 1 ? '' : 's'} uploaded.`);
    setUploading(false);
  };
  const trainUploaded = () => call('train', { preset, both_gpus: (st.gpu_count || 0) > 1 && bothGpus });
  const deleteVoice = async () => {
    if (!window.confirm(`Delete the voice "${name}" and everything trained for it?`)) return;
    await fetch(`/api/voices/${modelId}`, { method: 'DELETE' }).catch(() => {});
    onDeleted?.();
  };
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
              <GraduationCap className="w-5 h-5 text-[#00a99a]" /> Train Seed-VC on {isPersonal ? 'your voice' : name}
            </h2>
            <p className="text-xs text-white/55 mt-1">
              {isPersonal
                ? <>Seed-VC learns your voice from your own singing. Done once; after that you can convert any song into <b>your voice</b>.</>
                : <>Seed-VC learns {name}'s real voice from his songs: clearer Hindi words with a closer likeness. Done once; after that the <b>Seed-VC</b> engine sings as him.</>}
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-secondary btn-sm btn-icon" title="Close"><X /></button>
        </div>

        {st.seedvc_installed === false && (
          <div className="rounded-2xl border border-amber-300/60 bg-amber-50 p-3 text-xs text-amber-800">
            Seed-VC isn't installed yet. Start ReCover with Seed-VC switched on and wait for "Seed-VC is installed and ready".
          </div>
        )}

        {st.trained && !running && (
          <div className="rounded-2xl border border-emerald-300/60 bg-emerald-50 p-3 text-sm text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" /> {isPersonal ? 'Your' : `${name}'s`} Seed-VC voice is trained and in use. Pick it on the song page and convert any song.
          </div>
        )}
        {st.trained && st.model_file && (
          <p className="text-[11px] text-white/55 -mt-2">
            Seed-VC model file: {st.model_file.size_mb} MB, saved {new Date(st.model_file.saved_at * 1000).toLocaleString()}
            {st.installed_steps ? ` · trained ${st.installed_steps} steps` : ''}
            {st.finished_steps ? (
              <span className="block text-emerald-700 mt-0.5">Training finished: all {st.finished_steps} steps{st.preset ? ` (${st.preset} preset)` : ''}{st.clip_minutes ? ` on ${st.clip_minutes} min of singing` : ''}.</span>
            ) : (
              <span className="block text-amber-700 mt-0.5">The last training run didn't finish. Press Continue below to complete it.</span>
            )}
            {st.installed_steps > 0 && st.installed_steps < 2000 && (
              <span className="block text-amber-700 mt-0.5">Only {st.installed_steps} steps: too few for a close likeness. Train again with Best.</span>
            )}
          </p>
        )}

        {!isPersonal && <TitanPanel modelId={modelId} name={name} clips={st.clips || 0} />}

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
              <div className="text-xs text-white/75 flex items-center gap-2"><Upload className="w-4 h-4 text-[#635bff]" /> Upload {isPersonal ? 'your singing' : 'recordings'}</div>
              <label className={`flex flex-col items-center justify-center gap-1 rounded-2xl border border-dashed px-4 py-4 cursor-pointer ${uploading ? 'opacity-50 pointer-events-none' : 'border-white/15 bg-[#ffffff]/60 hover:bg-[#ffffff]'}`}>
                {uploading ? <Loader2 className="w-5 h-5 animate-spin text-[#635bff]" /> : <Upload className="w-5 h-5 text-[#635bff]" />}
                <span className="text-sm text-white">{uploading ? 'Uploading…' : 'Choose audio files (you can pick many)'}</span>
                <span className="text-[11px] text-white/45">One file per song works best · MP3 or WAV · under 100 MB each</span>
                <span className="text-[11px] text-white/45">{isPersonal ? 'Sing several songs in a quiet room: 15-30 minutes in total works best, at least 5.' : 'Clean recordings of this singer alone.'}</span>
                <input type="file" accept="audio/*" multiple className="hidden" onChange={(e) => { upload(e.target.files); e.target.value = ''; }} />
              </label>
              {uploadNote && <div className="text-[11px] text-white/55">{uploadNote}</div>}
              <button type="button" onClick={() => setWithMusic(!withMusic)} className="w-full flex items-center justify-between gap-3 text-left text-[11px] text-white/60 cursor-pointer" aria-pressed={withMusic}>
                <span>These recordings have music behind the voice (ReCover removes it)</span>
                <span className="switch" data-on={withMusic} />
              </button>
              {st.songs > 0 && (
                <button type="button" className="btn btn-primary w-full" disabled={st.seedvc_installed === false} onClick={trainUploaded}>
                  <GraduationCap /> Train on {st.songs} recording{st.songs === 1 ? '' : 's'}
                </button>
              )}
            </div>
            <div className="text-center text-[11px] text-white/35">or</div>
            <div className="panel-inset p-3 space-y-2.5">
              <div className="text-xs text-white/75 flex items-center gap-2"><ListMusic className="w-4 h-4 text-[#00a99a]" /> YouTube playlist of {whose} songs</div>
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
                    <button key={p.id} type="button" className="seg-item !h-7 !px-2.5 !text-[11px]" data-active={preset === p.id} data-tone="teal" onClick={() => setPreset(p.id)}>{p.label}</button>
                  ))}
                </div>
                <span>{(() => { const p = PRESETS.find((x) => x.id === preset); return multi && bothGpus ? `${p.two} on 2 GPUs` : `${p.one} on 1 GPU`; })()}</span>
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
        {isPersonal && !running && (
          <button type="button" onClick={deleteVoice} className="text-[11px] text-rose-600/80 hover:text-rose-600 underline inline-flex items-center gap-1"><Trash2 className="w-3 h-3" /> Delete this voice</button>
        )}
      </div>
    </div>
  );
}
