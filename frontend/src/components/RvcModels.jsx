import React, { useCallback, useEffect, useRef, useState } from 'react';
import { X, Link2, Upload, CheckCircle2, Trash2, Loader2, Boxes } from 'lucide-react';

/*
 * Ready-made RVC models for a built-in singer (backend/rvc_imports.py): import one from a link
 * (Hugging Face repo, or a direct .zip / .pth) or upload the files, switch between them and the
 * original, and keep the best. No training.
 */
export default function RvcModels({ open, onClose, modelId, singerName }) {
  const [data, setData] = useState(null);
  const [url, setUrl] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const fileRef = useRef(null);

  const load = useCallback(() => {
    if (!modelId) return;
    fetch(`/api/rvc_models/${modelId}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setData(d)).catch(() => {});
  }, [modelId]);
  useEffect(() => { if (open) { setError(''); setNote(''); load(); } }, [open, load]);

  const send = async (label, path, init) => {
    setBusy(label); setError(''); setNote('');
    try {
      const res = await fetch(`/api/rvc_models/${modelId}/${path}`, init);
      const d = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(d.detail || `Server replied ${res.status}`);
      setData(d);
      if (d.added) {
        setNote(`Added "${d.models.find((m) => m.id === d.added.id)?.name || d.added.id}" (${d.added.sr || '?'}, ${d.added.version || ''}) and switched to it. Convert a song to hear it.`);
        setUrl(''); setName('');
      }
    } catch (e) { setError(e.message); }
    setBusy('');
  };
  const json = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const importUrl = () => send('url', 'import_url', json({ url: url.trim(), name }));
  const upload = (files) => {
    if (!files?.length) return;
    const fd = new FormData();
    [...files].forEach((f) => fd.append('files', f));
    fd.append('name', name);
    send('upload', 'upload', { method: 'POST', body: fd });
  };
  const use = (id) => send(`use-${id}`, 'use', json({ id }));
  const remove = (id) => send(`del-${id}`, encodeURIComponent(id), { method: 'DELETE' });

  if (!open) return null;
  const who = data?.name || singerName || 'this singer';
  const rows = [{ id: 'original', name: `Original ${who} model`, sub: 'The one ReCover downloaded' }, ...(data?.models || []).map((m) => ({
    ...m, sub: [m.sr, m.version, m.has_index ? 'with index' : 'no index', `${m.size_mb} MB`].filter(Boolean).join(' · '),
  }))];

  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center p-3 sm:p-6 bg-[#f1efff]/60 backdrop-blur-xl animate-fadeIn" onClick={onClose}>
      <div className="panel rim-glow w-full max-w-xl max-h-[94vh] overflow-y-auto p-6 space-y-5 animate-scaleIn" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2 text-white" style={{ fontFamily: 'var(--font-display)' }}>
              <Boxes className="w-5 h-5 text-[#635bff]" /> RVC models for {who}
            </h2>
            <p className="text-xs text-white/55 mt-1">
              Try ready-made RVC v2 models of {who} shared online. Some are trained much longer on cleaner audio than the
              original. Add a few, convert the same song with each, and keep the best. No training needed.
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-secondary btn-sm btn-icon" title="Close"><X /></button>
        </div>

        {/* models */}
        <div className="space-y-2">
          {rows.map((m) => {
            const on = (data?.active || 'original') === m.id;
            return (
              <div key={m.id} className={`rounded-2xl border px-4 py-3 flex items-center gap-3 ${on ? 'border-[#635bff]/50 bg-[#635bff]/[0.06]' : 'border-[#0a2540]/[0.08] bg-[#ffffff]/70'}`}>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold text-white truncate">{m.name}</div>
                  <div className="text-[11px] text-white/50 truncate">{m.sub}</div>
                </div>
                {on ? (
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#635bff]"><CheckCircle2 className="w-4 h-4" /> In use</span>
                ) : (
                  <button type="button" disabled={!!busy} onClick={() => use(m.id)} className="btn btn-secondary btn-sm">{busy === `use-${m.id}` ? <Loader2 className="animate-spin" /> : 'Use'}</button>
                )}
                {m.id !== 'original' && (
                  <button type="button" disabled={!!busy} onClick={() => remove(m.id)} className="btn btn-ghost btn-sm btn-icon" title="Delete this model"><Trash2 /></button>
                )}
              </div>
            );
          })}
        </div>

        {/* add */}
        <div className="panel-inset p-4 space-y-3">
          <div className="text-sm font-semibold text-white">Add a model</div>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name (optional), e.g. Arijit 500 epochs"
            className="w-full h-10 px-3 rounded-xl bg-[#ffffff] border border-[#0a2540]/10 text-sm outline-none focus:border-[#635bff]" />
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Link2 className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
              <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://huggingface.co/user/arijit-rvc  or a .zip link"
                className="w-full h-10 pl-9 pr-3 rounded-xl bg-[#ffffff] border border-[#0a2540]/10 text-sm outline-none focus:border-[#635bff] font-mono" />
            </div>
            <button type="button" disabled={!url.trim() || !!busy} onClick={importUrl} className="btn btn-primary btn-sm">
              {busy === 'url' ? <><Loader2 className="animate-spin" /> Downloading…</> : 'Import'}
            </button>
          </div>
          <div className="text-center text-[11px] text-white/40">or</div>
          <input ref={fileRef} type="file" multiple accept=".zip,.pth,.index" className="hidden" onChange={(e) => { upload(e.target.files); e.target.value = ''; }} />
          <button type="button" disabled={!!busy} onClick={() => fileRef.current?.click()} className="btn btn-secondary btn-sm w-full">
            {busy === 'upload' ? <><Loader2 className="animate-spin" /> Uploading…</> : <><Upload /> Upload a .zip, or a .pth with its .index</>}
          </button>
          <p className="text-[11px] text-white/45 leading-relaxed">
            Works with Hugging Face model pages, direct .zip / .pth links, or files you downloaded (for example from a voice-model
            site). Pick RVC <b>v2</b> models that list many epochs and a clean dataset. Uploads must be under 100 MB each.
            Only plain model weights are accepted.
          </p>
        </div>

        {note && <p className="text-xs text-emerald-700">{note}</p>}
        {error && (
          <div className="rounded-xl border border-[#fecdd3] bg-[#fff1f2] px-3 py-2 text-xs text-[#9f1239]"><b>Couldn't add it:</b> {error}</div>
        )}
      </div>
    </div>
  );
}
