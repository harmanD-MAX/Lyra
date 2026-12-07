import React, { useState, useRef, useEffect, useCallback, useMemo } from 'react';
import { BrandMark, BrandName } from './BrandLogo';
import AccountMenu from './AccountMenu';
import GradientMesh from './landing/GradientMesh';
import {
  Compass, Music2, Play, Pause,
  Download, Volume2, VolumeX, ArrowRight,
  Sparkles, Mic, Upload, Link as LinkIcon, RotateCcw, RotateCw,
  Sliders, CheckCircle2, AlertCircle,
  ChevronDown, ChevronUp, Disc, Loader2, X, RefreshCw,
  PlusCircle, Trash2, Check, Cloud, Headphones,
  Layers, FileAudio, Square, User, Zap, Waves, Menu, LogOut, Clapperboard, Wand2, AlertTriangle, DoorOpen
} from 'lucide-react';
import ProcessingStatus from './ProcessingStatus';
import ComposerTools from './ComposerTools';
import ReelStudio from './ReelStudio';
import DownloadHelper, { useHelperStatus } from './DownloadHelper';
import ClassicSpectrum from './ClassicSpectrum';
import SeedVCTrainer, { useSeedvcVoice } from './SeedVCTrainer';
import { decodeTrack, createAnalyser } from './audio/spectrum';

const GOLD = '#635bff';
const TEAL = '#00a99a';

const SINGERS = [
  { id: 'arijit_singh', name: 'Arijit Singh', vibe: 'Soulful · warm', initials: 'AS', color: GOLD },
  { id: 'sonu_nigam', name: 'Sonu Nigam', vibe: 'Classical · bright', initials: 'SN', color: TEAL },
  { id: 'kk', name: 'KK', vibe: 'Rock · power', initials: 'KK', color: '#e5468f' },
];

const STEMS = [
  { id: 'master', label: 'Master 3D', hint: 'Full 3D spatial remaster' },
  { id: 'vocal_arijit', label: 'Solo vocal', hint: 'Converted vocal only' },
  { id: 'instrumental', label: 'Instrumental', hint: 'Isolated backing track' },
];

const WAVE = [
  18, 25, 34, 48, 65, 82, 54, 38, 50, 72, 90, 98, 76, 58, 42, 55, 78, 88, 95, 80,
  62, 45, 60, 82, 96, 74, 52, 36, 50, 70, 85, 92, 70, 54, 38, 48, 68, 85, 92, 78,
  58, 42, 55, 75, 88, 96, 82, 64, 48, 62, 80, 94, 72, 52, 38, 50, 68, 84, 90, 75,
  56, 40, 52, 72, 88, 95, 80, 62, 46, 60, 78, 92, 70, 50, 36, 48, 66, 82, 90, 74,
  54, 38, 50, 70, 88, 98, 80, 60, 42, 56, 76, 92, 68, 48, 34, 46, 64, 80, 92, 76,
  52, 36, 48, 68, 86, 94, 78, 58, 40, 28, 20, 14,
];

const hexToRgb = (hex) => {
  const v = parseInt(hex.replace('#', ''), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
};

/** Strip YouTube boilerplate from a track title. */
function cleanTitle(title, fallback = 'Studio Vocal Project') {
  let t = title || '';
  t = t.replace(/#[\w\d_-]+/gi, '');
  t = t.replace(/\|\s*Fan Farmayish[\w\s|]*/gi, '');
  t = t.replace(/\|.*$/g, '');
  t = t.replace(/-\s*Topic/gi, '');
  return t.trim() || fallback;
}

/** Range input whose track fills up to the current value. */
function FillRange({ value, min = 0, max = 1, step = 0.01, onChange, color = GOLD, className = '', ...rest }) {
  const pct = max > min ? ((value - min) / (max - min)) * 100 : 0;
  return (
    <input
      type="range"
      min={min}
      max={max}
      step={step}
      value={value}
      onChange={onChange}
      className={`lyra-range w-full cursor-pointer ${className}`}
      style={{ background: `linear-gradient(90deg, ${color} ${pct}%, rgba(10,37,64,0.1) ${pct}%)` }}
      {...rest}
    />
  );
}

/** Live microphone level bars, drawn from an AnalyserNode. */
function LiveMeter({ analyser, className = '' }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const data = analyser ? new Uint8Array(analyser.fftSize) : null;
    const bars = 48;
    const hist = new Array(bars).fill(0.04);
    let raf;
    const draw = () => {
      raf = requestAnimationFrame(draw);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (canvas.width !== w * dpr) { canvas.width = w * dpr; canvas.height = h * dpr; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      let level = 0.04 + Math.random() * 0.03;
      if (analyser && data) {
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i++) { const v = (data[i] - 128) / 128; sum += v * v; }
        level = Math.min(1, Math.sqrt(sum / data.length) * 4.5);
      }
      hist.shift();
      hist.push(Math.max(0.04, level));
      ctx.clearRect(0, 0, w, h);
      const bw = w / bars;
      hist.forEach((v, i) => {
        const bh = Math.max(3, v * h * 0.95);
        const a = 0.25 + 0.75 * (i / bars);
        const grad = ctx.createLinearGradient(0, h / 2 - bh / 2, 0, h / 2 + bh / 2);
        grad.addColorStop(0, `rgba(251,113,133,${a})`);
        grad.addColorStop(1, `rgba(99,91,255,${a})`);
        ctx.fillStyle = grad;
        const x = i * bw + bw * 0.25;
        const r = Math.min(bw * 0.25, 2);
        ctx.beginPath();
        ctx.roundRect(x, h / 2 - bh / 2, bw * 0.5, bh, r);
        ctx.fill();
      });
    };
    draw();
    return () => cancelAnimationFrame(raf);
  }, [analyser]);
  return <canvas ref={ref} className={className} aria-hidden="true" />;
}

/** Compact preview transport used for recorded / uploaded takes. */
function PreviewPlayer({ playing, onToggle, time, duration, onSeek, formatTime }) {
  return (
    <div className="flex items-center gap-3 panel-inset px-3 py-2.5">
      <button type="button" onClick={onToggle} className="btn btn-primary btn-sm btn-icon" title={playing ? 'Pause preview' : 'Play preview'}>
        {playing ? <Pause key="pause" className="icon-swap fill-current" /> : <Play key="play" className="icon-swap fill-current ml-0.5" />}
      </button>
      <span className={`eq-loader text-[#635bff] ${playing ? '' : 'is-paused'}`}><span /><span /><span /></span>
      <FillRange value={time} min={0} max={duration || 1} step={0.05} onChange={onSeek} />
      <span className="text-[11px] font-mono text-white/55 shrink-0 tabular-nums">{formatTime(time)} / {formatTime(duration)}</span>
    </div>
  );
}

/** Fixed Notes vs Raw switch shown once a take is loaded. */
/** Upload illustration for the empty drop zone. */
function DropArt({ active }) {
  return (
    <svg viewBox="0 0 120 84" className="w-40 h-28 shrink-0" aria-hidden="true">
      <defs>
        <linearGradient id="drop-g" x1="0" x2="1">
          <stop offset="0%" stopColor={GOLD} />
          <stop offset="100%" stopColor={TEAL} />
        </linearGradient>
      </defs>
      <rect x="22" y="10" width="76" height="64" rx="12" fill="rgba(10,37,64,0.03)" stroke="rgba(10,37,64,0.12)" />
      {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => {
        const h = [10, 18, 28, 20, 34, 24, 30, 16, 26, 14, 8][i];
        return <rect key={i} x={31 + i * 5.6} y={52 - h / 2} width="3" height={h} rx="1.5" fill="url(#drop-g)" opacity={0.35 + (i % 3) * 0.2} />;
      })}
      <g className={active ? '' : 'svg-float'}>
        <circle cx="60" cy="24" r="11" fill="#f6f9fc" stroke={GOLD} />
        <path d="M60 29 V19 M55.5 23 L60 18.5 L64.5 23" stroke={GOLD} strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </svg>
  );
}

export default function StudioView({
  selectedModel,
  setSelectedModel,
  mode,
  setMode,
  audioFile,
  setAudioFile,
  youtubeUrl,
  setYoutubeUrl,
  spotifyUrl,
  setSpotifyUrl,
  isSubmitting,
  currentJob,
  setCurrentJob,
  activeJobId,
  setActiveJobId,
  errorMsg,
  setErrorMsg,
  recentJobs,
  sysInfo,
  onStartConversion,
  onResetJob,
  onBackToLanding,
  onDeleteJob,
  personalVoices = [],
  onVoicesChanged,
  initialTab = 'studio',
  auth = null,
  onLogin,
  onRefreshJobs = () => {},
}) {
  const [showComposerTools, setShowComposerTools] = useState(false);
  const [showReelStudio, setShowReelStudio] = useState(false);
  // Instagram reel as the source: the converted song opens in Reel Studio on that same video
  const [reelUrl, setReelUrl] = useState('');
  const [reelVideo, setReelVideo] = useState(null);           // or the reel's video file, uploaded
  const reelLinkOk = /instagram\.com\/(reel|reels|p|tv)\/[\w-]+/i.test(reelUrl);
  const [openReelWhenDone, setOpenReelWhenDone] = useState(false);
  const [reelTrack, setReelTrack] = useState('master');      // which version of the song the reel uses
  const [audioVersion, setAudioVersion] = useState(0);       // bumps when the song is re-rendered (rack, autotune)
  useEffect(() => {
    if (openReelWhenDone && currentJob?.results?.reel_id) {
      setOpenReelWhenDone(false);
      setReelTrack('master');
      Object.values(stemAudiosRef.current || {}).forEach((el) => { try { el?.pause(); } catch (e) { /* ignore */ } });
      setIsPlaying(false);
      setShowReelStudio(true);
    }
  }, [openReelWhenDone, currentJob?.results?.reel_id]);
  const [showHelper, setShowHelper] = useState(false);
  const helperStatus = useHelperStatus(true, 15000);
  // Optional reference mastering: master to sound like a finished song the user picks
  const [referenceSong, setReferenceSong] = useState(null);
  const [clearReference, setClearReference] = useState(false);
  // Navigation tabs in sidebar: 'studio' | 'my-songs' (Templates & Settings removed per request)
  const [activeTab, setActiveTab] = useState(initialTab);

  // When switching to My Songs library, auto-sync jobs from Cloudflare R2
  useEffect(() => {
    if (activeTab === 'my-songs' && onRefreshJobs) {
      onRefreshJobs();
    }
  }, [activeTab]);

  // Input method tabs in the Ingestion Dock: 'file' | 'spotify' | 'youtube' | 'record'
  const [ingestMethod, setIngestMethod] = useState('file');
  // High-level distinct song creation option: 'cover' (Neural AI Cover) | 'sang_by_me' (I Sang / Vocal Take)
  const [creationCategory, setCreationCategory] = useState(mode === 'record' || mode === 'my_voice' ? 'sang_by_me' : 'cover');
  // Chosen neural engine for conversion: 'rvc' | 'seedvc'
  const [selectedEngine, setSelectedEngine] = useState('rvc');
  // Is Seed-VC really ready for the chosen singer? Checked again every 20 s until it is
  // (it may still be installing in the background on Kaggle).
  const [engineInfo, setEngineInfo] = useState(null);
  useEffect(() => {
    let alive = true;
    let timer = null;
    const load = () => fetch('/api/engines').then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!alive || !d) return;
      setEngineInfo(d);
      if (!d.seedvc_installed) timer = setTimeout(load, 20000);
    }).catch(() => { if (alive) timer = setTimeout(load, 20000); });
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, [personalVoices.length]);
  const [showSeedvcTrainer, setShowSeedvcTrainer] = useState(false);
  const isPersonal = Boolean(personalVoices.find((v) => v.id === selectedModel));
  // personal voices trained only with Seed-VC have no RVC model
  const rvcReady = selectedModel === 'raw' || !engineInfo || engineInfo.voices?.[selectedModel]?.available?.rvc !== false;
  const voiceName = (SINGERS.find((x) => x.id === selectedModel) || personalVoices.find((v) => v.id === selectedModel) || {}).name;
  const createVoice = async () => {
    const name = window.prompt('Name your voice (for example your own name):', '');
    if (!name || !name.trim()) return;
    const fd = new FormData();
    fd.append('name', name.trim());
    const res = await fetch('/api/voices/create', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.voice) { window.alert(data.detail || 'Could not create the voice'); return; }
    onVoicesChanged?.();
    setSelectedModel(data.voice.id);
    setShowSeedvcTrainer(true);
  };
  const [seedvcTraining, , reloadSeedvcTraining] = useSeedvcVoice(selectedModel, Boolean(engineInfo?.seedvc_installed) && selectedModel !== 'raw', 10000);
  const seedvcVoiceReady = Boolean(engineInfo?.voices?.[selectedModel]?.available?.seedvc) || Boolean(seedvcTraining?.trained);
  const seedvcState = !engineInfo ? 'unknown'
    : !engineInfo.seedvc_installed ? (engineInfo.seedvc_installing ? 'installing' : 'missing')
      : seedvcVoiceReady ? 'ready' : 'no_sample';
  useEffect(() => {
    // never let a song be "converted with Seed-VC" when Seed-VC cannot sing it
    if (selectedEngine === 'seedvc' && seedvcState !== 'ready' && seedvcState !== 'unknown' && rvcReady) setSelectedEngine('rvc');
    // a voice that only has Seed-VC sings with Seed-VC
    if (selectedEngine === 'rvc' && !rvcReady && seedvcState === 'ready') setSelectedEngine('seedvc');
  }, [selectedEngine, seedvcState, rvcReady]);
  // ACE · Arijit engine: ACE-Step sings a new version of the song in Arijit's trained voice
  // Auto-tune & Fix Pitch toggle checkbox for recorded/uploaded audio
  // auto-tune: on for your own singing (Vocal Take), off for AI covers, where the original singer
  // is already in tune and snapping the melody flattens slides and emotion
  const [fixPitch, setFixPitch] = useState(creationCategory === 'sang_by_me');
  // plain conversion: the voice model only, no extras (to compare with the full pipeline)
  const [plainConversion, setPlainConversion] = useState(false);
  useEffect(() => { setFixPitch(creationCategory === 'sang_by_me'); }, [creationCategory]);

  // Active playing audio track: 'master' | 'vocal_arijit' | 'instrumental' | 'vocal_original'
  const [activeTrack, setActiveTrack] = useState('master');
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.85);
  const [isMuted, setIsMuted] = useState(false);
  const [showAcousticPanel, setShowAcousticPanel] = useState(false);
  // Mobile: the sidebar becomes a slide-in drawer
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [isAudioLoading, setIsAudioLoading] = useState(false);

  // High precision slider scrubbing & waveform seek states
  const [isSeeking, setIsSeeking] = useState(false);
  const [seekTime, setSeekTime] = useState(0);
  const [hoverTime, setHoverTime] = useState(null);
  const [hoverX, setHoverX] = useState(0);

  // Acoustic Remix parameters
  const [vocalGainDb, setVocalGainDb] = useState(2.8);
  const [instGainDb, setInstGainDb] = useState(-4.0);
  const [hallReverb, setHallReverb] = useState(0.05);
  const [spatialDepth, setSpatialDepth] = useState(0.03);
  const [isRemixing, setIsRemixing] = useState(false);
  const [cacheBuster, setCacheBuster] = useState('');
  const [remixSuccessMsg, setRemixSuccessMsg] = useState('');
  const [autotuneOn, setAutotuneOn] = useState(false);
  const [isAutotuning, setIsAutotuning] = useState(false);

  // Mic recording
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const recordTimerRef = useRef(null);
  // Live input level for the recording meter
  const recCtxRef = useRef(null);
  const [recAnalyser, setRecAnalyser] = useState(null);

  // Mic recording pitch correction & preview states
  const [rawAudioFile, setRawAudioFile] = useState(null);
  const [rawAudioUrl, setRawAudioUrl] = useState('');
  const [previewPlaying, setPreviewPlaying] = useState(false);
  const [previewTime, setPreviewTime] = useState(0);
  const [previewDuration, setPreviewDuration] = useState(0);
  const previewAudioRef = useRef(null);

  // Drag and drop state
  const [dragActive, setDragActive] = useState(false);

  // Spotify live preview metadata
  const [spotifyMeta, setSpotifyMeta] = useState(null);
  const [isFetchingSpotify, setIsFetchingSpotify] = useState(false);

  const audioRef = useRef(null);
  const stemAudiosRef = useRef({});
  const fileInputRef = useRef(null);

  const STEM_KEYS = ['master', 'vocal_arijit', 'instrumental'];

  // When job completes or changes, auto-load track
  const currentResults = currentJob?.results;
  const isCloudSaved = Boolean(
    currentResults?.saved_to_cloud ||
    currentResults?.cloud_master_3d_url ||
    currentJob?.saved_to_cloud ||
    currentJob?.results?.saved_to_cloud
  );

  // A track is only strictly cloud-only if it was fetched from R2 archive without local stems
  const isCloudOnly = Boolean(currentResults?.cloud_only && !currentResults?.vocal_wav && !currentResults?.input_audio);

  const availableStems = useMemo(() => {
    if (isCloudOnly) {
      return STEMS.filter((s) => s.id === 'master');
    }
    return STEMS;
  }, [isCloudOnly]);

  const activeStemKeys = useMemo(() => {
    return availableStems.map((s) => s.id);
  }, [availableStems]);

  // If cloud-only, force active track to master so invalid stems cannot be requested
  useEffect(() => {
    if (isCloudOnly && activeTrack !== 'master') {
      setActiveTrack('master');
    }
  }, [isCloudOnly, activeTrack]);

  // Songs saved to Cloudflare R2 or archived in cloud are displayed in Library / My Songs
  const cloudSavedJobs = useMemo(() => {
    return recentJobs.filter((j) => {
      const r = j.results || {};
      return Boolean(r.saved_to_cloud || r.cloud_master_3d_url || j.saved_to_cloud || r.cloud_only);
    });
  }, [recentJobs]);

  const singerName = currentResults?.singer || (
    selectedModel === 'raw' ? 'Your Voice'
      : personalVoices.find((v) => v.id === selectedModel)?.name
      || (selectedModel === 'sonu_nigam' ? 'Sonu Nigam' : selectedModel === 'kk' ? 'KK' : 'Arijit Singh')
  );

  // Cloudflare R2 Single-File Storage States & Confirmation Modal
  const [showCloudModal, setShowCloudModal] = useState(false);
  const [pendingAction, setPendingAction] = useState(null); // 'new_song' | 'back' | { type: 'switch_song', jobId }
  const [isSavingToCloud, setIsSavingToCloud] = useState(false);
  const [cloudSaveSuccess, setCloudSaveSuccess] = useState(false);

  // Warn on page reload or close if completed Master 3D is unsaved
  useEffect(() => {
    const handleBeforeUnload = (e) => {
      if (currentJob?.id && currentResults && !currentResults.saved_to_cloud) {
        e.preventDefault();
        e.returnValue = 'You have an unsaved Master 3D track. Save to cloud before leaving?';
        return e.returnValue;
      }
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [currentJob?.id, currentResults]);

  // Upload ONLY the 1 Master 3D file to Cloudflare R2
  const handleSaveToCloud = async (targetJobId = null) => {
    const jobId = targetJobId || currentJob?.id;
    if (!jobId) return false;
    setIsSavingToCloud(true);
    try {
      const res = await fetch(`/api/jobs/${jobId}/save_to_cloud`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setCloudSaveSuccess(true);
        if (setCurrentJob) {
          setCurrentJob(prev => {
            if (!prev) return prev;
            return {
              ...prev,
              results: {
                ...(prev.results || {}),
                saved_to_cloud: true,
                cloud_master_3d_url: data.cloud_url
              }
            };
          });
        }
        if (onRefreshJobs) onRefreshJobs();
        setTimeout(() => setCloudSaveSuccess(false), 4000);
        return true;
      } else {
        const err = await res.json().catch(() => ({}));
        alert(`Cloud upload failed: ${err.detail || 'Could not save to Cloudflare R2'}`);
        return false;
      }
    } catch (e) {
      console.error("Cloud save failed:", e);
      alert("Network error connecting to backend.");
      return false;
    } finally {
      setIsSavingToCloud(false);
    }
  };

  const executePendingAction = (action) => {
    if (!action) return;
    if (action === 'new_song') {
      handleStartNewSong();
    } else if (action === 'back') {
      onBackToLanding && onBackToLanding();
    } else if (action.type === 'switch_song') {
      setActiveJobId(action.jobId);
      setActiveTab('studio');
    }
    setPendingAction(null);
  };

  const requestStartNewSong = () => {
    handleStartNewSong();
  };

  const requestBackToLanding = () => {
    onBackToLanding && onBackToLanding();
  };

  const requestSwitchJob = (targetJobId) => {
    if (targetJobId === currentJob?.id) {
      setActiveTab('studio');
      return;
    }
    setActiveJobId(targetJobId);
    setActiveTab('studio');
  };

  // Reset to create a brand new song (shows upload dock again)
  const handleStartNewSong = () => {
    activeStemKeys.forEach(k => {
      const el = stemAudiosRef.current[k];
      if (el) {
        try {
          el.pause();
          el.src = '';
        } catch (e) { }
      }
    });
    if (audioRef.current) {
      try {
        audioRef.current.pause();
        audioRef.current.src = '';
      } catch (e) { }
    }
    if (previewAudioRef.current) {
      previewAudioRef.current.pause();
    }
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(0);
    if (onResetJob) {
      onResetJob();
    } else {
      if (setActiveJobId) setActiveJobId(null);
      if (setCurrentJob) setCurrentJob(null);
    }
    setAudioFile(null);
    setRawAudioFile(null);
    if (rawAudioUrl) URL.revokeObjectURL(rawAudioUrl);
    setRawAudioUrl('');
    setPreviewPlaying(false);
    setPreviewTime(0);
    setPreviewDuration(0);
    setYoutubeUrl('');
    setSpotifyUrl('');
    setSpotifyMeta(null);
    setActiveTab('studio');
  };

  // Full-song in-memory preloading: downloads all available stems into RAM Blobs for 0ms instant playback and seeking
  const [stemBlobUrls, setStemBlobUrls] = useState({});
  const [isFullyLoaded, setIsFullyLoaded] = useState(false);

  // Determine stem audio source URL
  const getStemSource = (trackId, cbOverride = null) => {
    if (!currentJob?.id) return '';
    const effectiveCb = cbOverride !== null ? cbOverride : cacheBuster;
    const cb = effectiveCb ? `?cb=${effectiveCb}` : '';

    // Direct Cloudflare R2 CDN URL for Master 3D if available (bypasses Colab tunnel, 50x faster)
    if (trackId === 'master' && currentResults?.cloud_master_3d_url) {
      return currentResults.cloud_master_3d_url;
    }

    switch (trackId) {
      case 'master_clean':
        return `/api/audio/${currentJob.id}/master_clean${cb}`;
      case 'vocal_arijit':
        return `/api/audio/${currentJob.id}/vocal_arijit${cb}`;
      case 'instrumental':
        return `/api/audio/${currentJob.id}/instrumental${cb}`;
      case 'vocal_original':
        return `/api/audio/${currentJob.id}/vocal_original${cb}`;
      case 'master':
      default:
        return `/api/audio/${currentJob.id}/master_mp3${cb}`;
    }
  };

  const getAudioSource = () => getStemSource(activeTrack);

  // Decoded samples of the master track for the live spectrum ring visualizer (cached once per song)
  const [decodedEntry, setDecodedEntry] = useState(null);
  const masterAudioSrc = currentJob?.id && currentResults ? (stemBlobUrls['master'] || getStemSource('master')) : '';

  // Concurrently pre-buffer all available stems (Master 3D, Solo vocal, Instrumental, Original) into RAM Blobs
  useEffect(() => {
    if (!currentJob?.id || !currentResults) {
      setStemBlobUrls((prev) => {
        Object.values(prev).forEach((u) => { try { URL.revokeObjectURL(u); } catch (e) {} });
        return {};
      });
      setIsFullyLoaded(false);
      return undefined;
    }

    let cancelled = false;
    const stemsToLoad = availableStems.map((s) => s.id);
    let loadedCount = 0;

    stemsToLoad.forEach((stemKey) => {
      const srcUrl = getStemSource(stemKey);
      if (!srcUrl) return;

      fetch(srcUrl)
        .then((r) => {
          if (!r.ok) throw new Error(`Fetch ${stemKey} failed: ${r.status}`);
          return r.blob();
        })
        .then((blob) => {
          if (cancelled) return;
          const blobUrl = URL.createObjectURL(blob);
          setStemBlobUrls((prev) => {
            if (prev[stemKey]) {
              try { URL.revokeObjectURL(prev[stemKey]); } catch (e) {}
            }
            return { ...prev, [stemKey]: blobUrl };
          });

          // Seamlessly update active HTML5 audio element to local in-memory blob without resetting playhead
          const el = stemAudiosRef.current[stemKey];
          if (el) {
            const wasPlay = !el.paused && !el.ended;
            const curTime = el.currentTime || 0;
            el.src = blobUrl;
            try { el.currentTime = curTime; } catch (e) {}
            if (wasPlay) {
              el.play().catch(() => {});
            }
          }

          loadedCount += 1;
          if (loadedCount >= stemsToLoad.length && !cancelled) {
            setIsFullyLoaded(true);
          }
        })
        .catch((err) => {
          console.warn(`Could not pre-buffer stem ${stemKey} into blob:`, err);
        });
    });

    return () => {
      cancelled = true;
    };
  }, [currentJob?.id, currentResults, isCloudOnly]);

  useEffect(() => {
    if (!masterAudioSrc) return undefined;
    let alive = true;
    decodeTrack(masterAudioSrc)
      .then((t) => { if (alive) setDecodedEntry({ src: masterAudioSrc, track: t }); })
      .catch(() => { });
    return () => { alive = false; };
  }, [masterAudioSrc]);
  const decoded = decodedEntry?.src === masterAudioSrc ? decodedEntry.track : null;
  const getPlayheadTime = useCallback(
    () => stemAudiosRef.current[activeTrack]?.currentTime || 0,
    [activeTrack],
  );

  // Voice ring: real spectrum while playing, a quiet breath while paused
  const ringAnalyser = useMemo(() => (decoded ? createAnalyser(decoded) : null), [decoded]);
  const isPlayingRef = useRef(isPlaying);
  useEffect(() => { isPlayingRef.current = isPlaying; }, [isPlaying]);
  const getRingBands = useCallback((t, n) => {
    const out = new Array(n);
    if (isPlayingRef.current && ringAnalyser) {
      const { bands } = ringAnalyser(getPlayheadTime(), 48);
      for (let i = 0; i < n; i++) {
        const u = Math.abs((i / n) * 2 - 1); // low notes at the top, highs at the bottom, mirrored
        out[i] = 0.04 + bands[Math.min(47, Math.floor(u * 47.99))] * 1.05;
      }
    } else {
      for (let i = 0; i < n; i++) out[i] = 0.07 + 0.04 * (0.5 + 0.5 * Math.sin(t * 1.4 + i * 0.3));
    }
    return out;
  }, [ringAnalyser, getPlayheadTime]);

  // Auto-preload active stem audio elements if RAM blob is not yet cached
  useEffect(() => {
    if (currentJob?.id && currentResults) {
      activeStemKeys.forEach(k => {
        if (stemBlobUrls[k]) return; // Protected: Already loaded into memory!
        const el = stemAudiosRef.current[k];
        if (el && !el.src.startsWith('blob:')) {
          const expectedSrc = getStemSource(k);
          if (expectedSrc && el.src !== expectedSrc && el.src !== window.location.origin + expectedSrc) {
            el.src = expectedSrc;
            el.preload = 'auto';
            el.load();
          }
        }
      });
    }
  }, [currentJob?.id, currentResults, activeStemKeys, stemBlobUrls]);

  // Instant 0ms latency stem switching without thread freezing, audio decoding lag or losing timestamp
  const selectTrack = (trackId) => {
    if (trackId === activeTrack) return;
    const oldAudio = stemAudiosRef.current[activeTrack];
    const newAudio = stemAudiosRef.current[trackId];

    const wasPlay = isPlaying || (oldAudio && !oldAudio.paused && !oldAudio.ended);
    const exactTime = oldAudio ? oldAudio.currentTime : currentTime;

    // Immediately pause old audio to free decoder and network bandwidth
    if (oldAudio) {
      try {
        oldAudio.pause();
      } catch (e) { }
    }

    setActiveTrack(trackId);

    if (newAudio) {
      audioRef.current = newAudio;
      // If RAM blob exists and isn't yet attached to the audio element, attach it immediately
      if (stemBlobUrls[trackId] && newAudio.src !== stemBlobUrls[trackId]) {
        newAudio.src = stemBlobUrls[trackId];
      }
      // Transfer exact current playhead position without reset
      if (exactTime > 0 && isFinite(exactTime)) {
        try {
          newAudio.currentTime = exactTime;
        } catch (e) { }
      }
      newAudio.muted = isMuted;
      newAudio.volume = isMuted ? 0 : volume;

      if (wasPlay) {
        newAudio.play().catch(() => { });
      }
    }
  };

  const handlePlayPause = async () => {
    const activeEl = stemAudiosRef.current[activeTrack] || audioRef.current;
    if (!activeEl) return;

    if (isPlaying || (!activeEl.paused && !activeEl.ended)) {
      // Pause active and all stems cleanly
      activeStemKeys.forEach(k => {
        const el = stemAudiosRef.current[k];
        if (el) {
          try { el.pause(); } catch (e) { }
        }
      });
      setIsPlaying(false);
      setIsAudioLoading(false);
    } else {
      try {
        setIsAudioLoading(true);
        const curTime = isSeeking ? seekTime : (activeEl.currentTime || currentTime || 0);

        // If active track had an error or was unready, reload its source
        if (activeEl.error || activeEl.readyState < 2 || !activeEl.src) {
          activeEl.src = getStemSource(activeTrack);
          activeEl.load();
        }

        activeEl.muted = isMuted;
        activeEl.volume = isMuted ? 0 : volume;
        if (Math.abs((activeEl.currentTime || 0) - curTime) > 0.05) {
          try { activeEl.currentTime = curTime; } catch (e) { }
        }
        await activeEl.play();
        setIsPlaying(true);
      } catch (err) {
        if (err.name !== 'AbortError') {
          console.warn("Audio playback issue:", err);
        }
        setIsPlaying(false);
      } finally {
        setIsAudioLoading(false);
      }
    }
  };

  const handleTimeUpdate = (e) => {
    if (isSeeking) return;
    const cur = e.target.currentTime;
    setCurrentTime(cur);
    if (e.target.duration && !isNaN(e.target.duration) && e.target.duration > 0) {
      setDuration(e.target.duration);
    }
  };

  // Scrubber drag handlers
  const handleSeekStart = () => {
    setIsSeeking(true);
  };

  const handleSeekChange = (e) => {
    const val = parseFloat(e.target.value);
    setSeekTime(val);
    setCurrentTime(val);
  };

  const handleSeekEnd = (e) => {
    const val = parseFloat(e.target.value);
    if (!isNaN(val)) {
      const activeEl = stemAudiosRef.current[activeTrack] || audioRef.current;
      if (activeEl) {
        try { activeEl.currentTime = val; } catch (err) { }
      }
    }
    setCurrentTime(val);
    setIsSeeking(false);
  };

  // Skip forward or backward by seconds
  const skipTime = (seconds) => {
    const activeEl = stemAudiosRef.current[activeTrack] || audioRef.current;
    const maxD = duration > 0 ? duration : (currentResults?.duration || 180);
    const target = Math.max(0, Math.min(maxD, ((activeEl ? activeEl.currentTime : currentTime) || 0) + seconds));
    if (activeEl) {
      try { activeEl.currentTime = target; } catch (err) { }
    }
    setCurrentTime(target);
  };

  const seekTo = (target) => {
    const activeEl = stemAudiosRef.current[activeTrack] || audioRef.current;
    if (activeEl) {
      try { activeEl.currentTime = target; } catch (err) { }
    }
    setCurrentTime(target);
  };

  // "Fix this part": re-sing a few seconds of the lead (optionally with the other engine)
  const [fixingPart, setFixingPart] = useState(null);   // {start, end} while busy
  const [fixMsg, setFixMsg] = useState('');
  // Seed-VC voice sample from this song's original vocal (only right if the singer sang the original)
  const [sampleMsg, setSampleMsg] = useState('');
  const [savingSample, setSavingSample] = useState(false);
  const useAsVoiceSample = async () => {
    const modelId = currentResults?.model_name || currentJob?.metadata?.model_name;
    if (!currentJob?.id || !modelId || modelId === 'raw') return;
    if (!window.confirm(`Use this song's ORIGINAL vocal as ${singerName}'s Seed-VC voice?\n\nOnly do this if ${singerName} really sang the original song.`)) return;
    setSavingSample(true);
    setSampleMsg('');
    try {
      const fd = new FormData();
      fd.append('model_id', modelId);
      const res = await fetch(`/api/jobs/${currentJob.id}/use_as_reference`, { method: 'POST', body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not save the voice sample');
      setSampleMsg(`Saved. Seed-VC can now sing as ${data.voice || singerName}.`);
    } catch (e) {
      setSampleMsg(e.message);
    } finally {
      setSavingSample(false);
    }
  };

  const fixPart = async (start, end, engine) => {
    if (!currentJob?.id || fixingPart) return;
    const a = Math.max(0, start);
    const b = Math.max(a + 0.5, end);
    setFixingPart({ start: a, end: b });
    setFixMsg('');
    try {
      const fd = new FormData();
      fd.append('start_sec', a.toFixed(2));
      fd.append('end_sec', b.toFixed(2));
      if (engine) fd.append('engine', engine);
      const res = await fetch(`/api/jobs/${currentJob.id}/rerender`, { method: 'POST', body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Re-singing failed');
      // the player keeps the songs in memory: fetch the new master and solo vocal again
      reloadStems(['master', 'master_clean', 'vocal_arijit'].filter((k) => availableStems.some((st) => st.id === k)));
      const how = data.resung_with === 'seedvc' ? 'Seed-VC' : data.resung_with === 'rvc' ? 'RVC' : (data.resung_with || 'new settings');
      setFixMsg(`Re-sang ${formatTime(a)}–${formatTime(b)} with ${how}. Press play to hear it.`);
      seekTo(Math.max(0, a - 1));
    } catch (e) {
      setFixMsg(e.message || 'Re-singing failed');
    } finally {
      setFixingPart(null);
    }
  };

  const handleSeek = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const pos = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const maxD = duration > 0 ? duration : (currentResults?.duration || 180);
    if (maxD) {
      const target = pos * maxD;
      const activeEl = stemAudiosRef.current[activeTrack] || audioRef.current;
      if (activeEl) {
        try { activeEl.currentTime = target; } catch (err) { }
      }
      setCurrentTime(target);
    }
  };

  const formatTime = (secs) => {
    if (!secs || isNaN(secs)) return '0:00';
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    return `${m}:${s < 10 ? '0' : ''}${s}`;
  };

  // Fetch Spotify track preview metadata
  useEffect(() => {
    if (!spotifyUrl || (!spotifyUrl.includes('spotify.com') && !spotifyUrl.startsWith('spotify:'))) {
      setSpotifyMeta(null);
      setIsFetchingSpotify(false);
      return;
    }

    const timer = setTimeout(async () => {
      setIsFetchingSpotify(true);
      try {
        const res = await fetch(`/api/spotify/info?url=${encodeURIComponent(spotifyUrl.trim())}`);
        if (res.ok) {
          const data = await res.json();
          if (data.status === 'success' && data.data) {
            setSpotifyMeta(data.data);
          }
        }
      } catch (err) {
        // Fallback gracefully
      } finally {
        setIsFetchingSpotify(false);
      }
    }, 400);

    return () => clearTimeout(timer);
  }, [spotifyUrl]);

  // Mic recording handlers
  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunksRef.current = [];
      const mr = new MediaRecorder(stream);
      mediaRecorderRef.current = mr;

      try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        analyser.smoothingTimeConstant = 0.75;
        ctx.createMediaStreamSource(stream).connect(analyser);
        recCtxRef.current = ctx;
        setRecAnalyser(analyser);
      } catch {
        setRecAnalyser(null);
      }

      if (rawAudioUrl) URL.revokeObjectURL(rawAudioUrl);
      setRawAudioFile(null);
      setRawAudioUrl('');
      setPreviewPlaying(false);
      setPreviewTime(0);
      setPreviewDuration(0);

      mr.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };

      mr.onstop = async () => {
        // MediaRecorder produces WebM/Ogg/MP4, not WAV: label it truthfully so players and ffmpeg read it right
        const mime = (mr.mimeType || 'audio/webm').split(';')[0];
        const ext = mime.includes('ogg') ? 'ogg' : mime.includes('mp4') ? 'm4a' : 'webm';
        const audioBlob = new Blob(audioChunksRef.current, { type: mime });
        const rawFile = new File([audioBlob], `vocal_recording_${Date.now()}.${ext}`, { type: mime });
        const rawUrl = URL.createObjectURL(rawFile);

        setRawAudioFile(rawFile);
        setRawAudioUrl(rawUrl);
        setAudioFile(rawFile);
        setMode('record');
        setIsRecording(false);
        stream.getTracks().forEach(t => t.stop());
        setRecAnalyser(null);
        recCtxRef.current?.close().catch(() => { });
        recCtxRef.current = null;

      };

      mr.start(100);
      setIsRecording(true);
      setRecordingSeconds(0);
      recordTimerRef.current = setInterval(() => {
        setRecordingSeconds(s => s + 1);
      }, 1000);
    } catch (err) {
      alert("Microphone access denied or unavailable: " + err.message);
    }
  };

  const stopRecording = () => {
    if (recordTimerRef.current) clearInterval(recordTimerRef.current);
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
    }
  };

  const handleFileUpload = async (file) => {
    if (!file) return;
    if (previewAudioRef.current) previewAudioRef.current.pause();
    setPreviewPlaying(false);
    setPreviewTime(0);

    const url = URL.createObjectURL(file);
    setRawAudioFile(file);
    setRawAudioUrl(url);
    setAudioFile(file);
  };

  const togglePreviewPlay = () => {
    const audio = previewAudioRef.current;
    if (!audio) return;
    if (previewPlaying) {
      audio.pause();
      setPreviewPlaying(false);
    } else {
      audio.play().catch(() => { });
      setPreviewPlaying(true);
    }
  };


  // New renders come back autotuned; older songs start with autotune off
  useEffect(() => {
    setAutotuneOn(Boolean(currentJob?.results?.autotune));
  }, [currentJob?.id]);

  /** Re-fetch the given stems into blobs and swap them in without moving the playhead. */
  const reloadStems = (keys) => {
    setAudioVersion((v) => v + 1);          // Reel Studio reloads the song too
    const cb = Date.now().toString();
    keys.forEach((key) => {
      fetch(getStemSource(key, cb))
        .then((r) => {
          if (!r.ok) throw new Error(`Fetch ${key} failed: ${r.status}`);
          return r.blob();
        })
        .then((blob) => {
          const blobUrl = URL.createObjectURL(blob);
          setStemBlobUrls((prev) => {
            if (prev[key]) {
              try { URL.revokeObjectURL(prev[key]); } catch (e) {}
            }
            return { ...prev, [key]: blobUrl };
          });
          const el = stemAudiosRef.current[key];
          if (el) {
            const wasPlay = !el.paused && !el.ended;
            const t = el.currentTime || 0;
            el.src = blobUrl;
            try { el.currentTime = t; } catch (e) {}
            if (wasPlay) el.play().catch(() => {});
          }
        })
        .catch((e) => console.warn(`Could not reload ${key}:`, e));
    });
  };

  const handleToggleAutotune = async () => {
    if (!currentJob?.id || isAutotuning) return;
    const next = !autotuneOn;
    setIsAutotuning(true);
    try {
      const fd = new FormData();
      fd.append('job_id', currentJob.id);
      fd.append('enabled', next);
      fd.append('vocal_gain_db', vocalGainDb);
      fd.append('inst_gain_db', instGainDb);
      fd.append('reverb_amount', hallReverb);
      fd.append('echo_amount', spatialDepth);
      const res = await fetch('/api/autotune', { method: 'POST', body: fd });
      if (res.ok) {
        setAutotuneOn(next);
        reloadStems(['master', 'vocal_arijit']);
      } else {
        const errJson = await res.json().catch(() => ({}));
        const timeoutNote = res.status === 504 ? "Request timed out on the tunnel connection (the song may be taking too long to process)." : "";
        alert(`Autotune failed: ${errJson.detail || timeoutNote || 'Server error while applying autotune'}`);
      }
    } catch (err) {
      console.error('Autotune failed:', err);
      alert('Network error while communicating with audio backend.');
    } finally {
      setIsAutotuning(false);
    }
  };

  const handleApplyRemix = async (overrideParams = null) => {
    if (!currentJob?.id) return;
    setIsRemixing(true);
    setRemixSuccessMsg('');
    const vGain = overrideParams && overrideParams.vocalGainDb !== undefined ? overrideParams.vocalGainDb : vocalGainDb;
    const iGain = overrideParams && overrideParams.instGainDb !== undefined ? overrideParams.instGainDb : instGainDb;
    const hReverb = overrideParams && overrideParams.hallReverb !== undefined ? overrideParams.hallReverb : hallReverb;
    const sDepth = overrideParams && overrideParams.spatialDepth !== undefined ? overrideParams.spatialDepth : spatialDepth;

    if (overrideParams) {
      if (overrideParams.vocalGainDb !== undefined) setVocalGainDb(overrideParams.vocalGainDb);
      if (overrideParams.instGainDb !== undefined) setInstGainDb(overrideParams.instGainDb);
      if (overrideParams.hallReverb !== undefined) setHallReverb(overrideParams.hallReverb);
      if (overrideParams.spatialDepth !== undefined) setSpatialDepth(overrideParams.spatialDepth);
    }

    try {
      const fd = new FormData();
      fd.append('job_id', currentJob.id);
      fd.append('vocal_gain_db', vGain);
      fd.append('inst_gain_db', iGain);
      fd.append('reverb_amount', hReverb);
      fd.append('echo_amount', sDepth);
      if (referenceSong) fd.append('master_reference_file', referenceSong);
      if (clearReference) fd.append('clear_master_reference', true);

      const res = await fetch('/api/remix', {
        method: 'POST',
        body: fd
      });
      if (res.ok) {
        setReferenceSong(null); // kept on the server for later remixes
        setClearReference(false);
        const wasPlay = isPlaying;
        const exactTime = currentTime;
        const newCb = Date.now().toString();
        setActiveTrack('master');

        // Only reload Master 3D; keep Solo vocal, Instrumental, and Original pristine in RAM
        const masterSrc = `/api/audio/${currentJob.id}/master_mp3?cb=${newCb}`;
        fetch(masterSrc)
          .then((r) => {
            if (!r.ok) throw new Error(`Fetch remixed master failed: ${r.status}`);
            return r.blob();
          })
          .then((blob) => {
            const blobUrl = URL.createObjectURL(blob);
            setStemBlobUrls((prev) => {
              if (prev['master']) {
                try { URL.revokeObjectURL(prev['master']); } catch (e) {}
              }
              return { ...prev, master: blobUrl };
            });
            const masterEl = stemAudiosRef.current['master'];
            if (masterEl) {
              masterEl.src = blobUrl;
              try { masterEl.currentTime = exactTime; } catch (e) {}
              if (wasPlay) {
                masterEl.muted = isMuted;
                masterEl.volume = isMuted ? 0 : volume;
                masterEl.play().catch(() => {});
              }
            }
          })
          .catch((e) => {
            console.warn("Could not load remixed master blob:", e);
            const masterEl = stemAudiosRef.current['master'];
            if (masterEl) {
              masterEl.src = masterSrc;
              masterEl.load();
              try { masterEl.currentTime = exactTime; } catch (e) {}
              if (wasPlay) masterEl.play().catch(() => {});
            }
          });

        setRemixSuccessMsg('✓ Remaster applied live!');
        setTimeout(() => setRemixSuccessMsg(''), 4000);
      } else {
        const errJson = await res.json().catch(() => ({}));
        alert(`Remaster failed: ${errJson.detail || 'Server error while applying remaster'}`);
      }
    } catch (err) {
      console.error("Remix failed:", err);
      alert("Network error while communicating with audio backend.");
    } finally {
      setIsRemixing(false);
    }
  };



  const handleConvertTrigger = (e) => {
    if (e) e.preventDefault();
    if (isSubmitting) return;

    // Set correct input mode
    if (ingestMethod === 'file') setMode('file');
    else if (ingestMethod === 'spotify') setMode('spotify');
    else if (ingestMethod === 'youtube') setMode('youtube');
    else if (ingestMethod === 'record') setMode('record');
    setOpenReelWhenDone(ingestMethod === 'instagram');

    onStartConversion(ingestMethod, { engine: selectedEngine, fixPitch, // quality helpers always run on their own: old-song restore, best engine per line, expression
      vintage: 'auto', expression: true, bothEngines: 'auto', plain: plainConversion, reelUrl: reelUrl.trim(), reelVideo });
  };

  // Check if current input method has a valid song selected
  const hasValidInput = Boolean(
    (ingestMethod === 'file' && audioFile) ||
    (ingestMethod === 'spotify' && spotifyUrl && spotifyUrl.trim()) ||
    (ingestMethod === 'youtube' && youtubeUrl && youtubeUrl.trim()) ||
    (ingestMethod === 'instagram' && (reelVideo || reelLinkOk)) ||
    (ingestMethod === 'record' && audioFile)
  );

  const maxDuration = duration > 0 ? duration : (currentResults?.duration || 180);
  const qa = currentResults?.analysis || {};
  const otherEngine = (currentResults?.engine === 'seedvc') ? 'rvc' : 'seedvc';

  const playhead = isSeeking ? seekTime : currentTime;
  const playPct = maxDuration > 0 ? Math.min(1, Math.max(0, playhead / maxDuration)) : 0;
  const activeStem = availableStems.find((st) => st.id === activeTrack) || availableStems[0] || STEMS[0];
  const ringSinger = SINGERS.find((sg) => singerName.toLowerCase().includes(sg.name.toLowerCase().split(' ')[0].toLowerCase()));
  const ringColor = hexToRgb(ringSinger?.color || '#a78bfa');
  const ringInitials = ringSinger?.initials || (selectedModel === 'raw' ? 'You' : singerName.slice(0, 2).toUpperCase());
  const isRecordedTake = Boolean(audioFile && audioFile.name?.startsWith('vocal_recording_'));

  // The song controls on the right of the player; Reel Studio shows the same block (inReel):
  // there "Listen to" picks which version of the song the reel uses.
  const stemToReelTrack = (id) => (id === 'master_clean' ? 'clean' : id === 'instrumental' ? 'instrumental' : id.startsWith('vocal') ? 'vocal' : 'master');
  const renderSongControls = (inReel = false) => (
      <div className="flex flex-col gap-3 min-h-0 min-w-0 lg:overflow-hidden">
        <div className="flex flex-col gap-2 flex-shrink-0">
          <span className="eyebrow !text-[10px] text-white/40">Listen to</span>
          <div className="seg w-fit max-w-full flex-wrap">
          {availableStems.map((stem) => (
            <button
              key={stem.id}
              type="button"
              onClick={() => (inReel ? setReelTrack(stemToReelTrack(stem.id)) : selectTrack(stem.id))}
              title={stem.hint}
              className="seg-item"
              data-active={inReel ? reelTrack === stemToReelTrack(stem.id) : activeTrack === stem.id}
              data-tone="gold"
            >
              {stem.id === 'vocal_arijit' ? `${singerName.split(' ')[0]} solo` : stem.label}
            </button>
          ))}
        </div>
          <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={handleToggleAutotune}
          disabled={isAutotuning || isCloudOnly}
          aria-pressed={autotuneOn}
          className={`btn btn-sm ${autotuneOn ? 'btn-outline-teal' : 'btn-secondary'}`}
          title={isCloudOnly
            ? "This song's vocal stem isn't on the server, so autotune can't be applied"
            : autotuneOn
              ? 'Autotune is on: in key, steady notes, vibrato on long notes. Click to hear the vocal without it.'
              : 'Apply soulful autotune to the vocal'}
        >
          {isAutotuning ? <span className="ring-loader !w-3.5 !h-3.5" /> : <Waves />}
          Autotune {autotuneOn ? 'on' : 'off'}
        </button>
            {isCloudSaved && (
          <span className="chip chip-gold !h-8 !text-[11px] gap-1.5 shrink-0" title="Master 3D is safely backed up to Cloudflare R2 cloud storage">
            <Cloud className="w-3.5 h-3.5 text-[#635bff]" /> Cloudflare R2 Master
          </span>
        )}
          </div>
        </div>

        <div className="panel-inset p-3 space-y-3 flex-shrink-0">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#635bff]" />
            <h4 className="text-sm font-semibold text-white" style={{ fontFamily: 'var(--font-sans)', letterSpacing: 0 }}>Acoustic rack</h4>
            {remixSuccessMsg && (
              <span className="chip chip-green animate-fadeIn"><Check className="w-3 h-3" /> Applied</span>
            )}
          </div>
          <div className="flex items-center gap-1.5 flex-wrap">
            <button
              type="button"
              onClick={() => handleApplyRemix({ vocalGainDb: 0, instGainDb: 0, hallReverb: 0, spatialDepth: 0 })}
              disabled={isRemixing}
              className="btn btn-outline-teal btn-sm"
              title="Re-create the Clean Natural mix (no reverb or delay)"
            >
              <Headphones /> Clean
            </button>
            <button
              type="button"
              onClick={() => handleApplyRemix({ vocalGainDb: 2.5, instGainDb: -4.5, hallReverb: 0.05, spatialDepth: 0.03 })}
              disabled={isRemixing}
              className="btn btn-outline-gold btn-sm"
              title="Lush hall reverb and 3D spatial depth enveloping the vocal over the mix"
            >
              <Sparkles /> 3D
            </button>
            <button type="button" onClick={() => handleApplyRemix()} disabled={isRemixing} className="btn btn-primary btn-sm" title="Apply the slider values to the master">
              {isRemixing ? <span className="ring-loader !w-3.5 !h-3.5" /> : <RefreshCw />} Apply
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-x-4 gap-y-2.5">
          {[
            { label: 'Lead vocal', val: vocalGainDb, set: setVocalGainDb, min: 0, max: 6, step: 0.2, fmt: (v) => `+${v} dB` },
            { label: 'Music level', val: instGainDb, set: setInstGainDb, min: -14, max: 0, step: 0.5, fmt: (v) => `${v} dB` },
            { label: 'Hall reverb', val: hallReverb, set: setHallReverb, min: 0, max: 0.25, step: 0.01, fmt: (v) => `${Math.round(v * 100)}%` },
            { label: 'Spatial depth', val: spatialDepth, set: setSpatialDepth, min: 0, max: 0.15, step: 0.01, fmt: (v) => `${Math.round(v * 100)}%` },
          ].map((k) => (
            <label key={k.label} className="block">
              <div className="flex justify-between text-[11px] mb-1">
                <span className="text-white/60">{k.label}</span>
                <span className="font-mono font-semibold text-[#635bff]">{k.fmt(k.val)}</span>
              </div>
              <FillRange value={k.val} min={k.min} max={k.max} step={k.step} onChange={(e) => k.set(parseFloat(e.target.value))} />
            </label>
          ))}
        </div>

        <div className="flex items-center justify-between gap-2 pt-2 border-t border-white/[0.06] text-[11px]">
          <span className="text-white/55" title="Optional: master your mix to sound like a finished song">Match a song</span>
          <div className="flex items-center gap-1.5">
            <label className="btn btn-secondary btn-sm cursor-pointer max-w-[200px]" title="Pick a finished song; Apply masters your mix to its loudness and tone">
              <Upload /> <span className="truncate">{referenceSong ? referenceSong.name : 'Choose song'}</span>
              <input type="file" accept="audio/*" className="hidden" onChange={(e) => { setReferenceSong(e.target.files?.[0] || null); setClearReference(false); }} />
            </label>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setReferenceSong(null); setClearReference(true); }}>
              {clearReference ? 'Removed on Apply' : 'Remove'}
            </button>
          </div>
        </div>
      </div>

    {/* Results of the quality helpers + Fix this part */}
    <div className="lg:flex-1 lg:min-h-0 lg:overflow-y-auto space-y-2 pr-1">
      <div className="flex flex-wrap items-center gap-1.5">
        {qa.old_song?.on && (
          <span className="chip chip-teal !h-8 !px-3" title={`Top end stopped at ${qa.old_song.rolloff_hz} Hz${qa.old_song.mono ? ', mono' : ''}`}>
            Old song restored{qa.old_song.speed_fixed ? ` · tape speed ${qa.old_song.tuning_cents > 0 ? '+' : ''}${qa.old_song.tuning_cents}¢ fixed` : ''}
          </span>
        )}
        {qa.best_engine?.lines > 0 && (
          <span className="chip !h-8 !px-3" title="Both engines sang the song; each line uses the one with clearer words, truer pitch and no cracks">
            Best engine per line · {qa.best_engine.alt_engine === 'seedvc' ? 'Seed-VC' : 'RVC'} on {qa.best_engine.from_alt} of {qa.best_engine.lines}
          </span>
        )}
        {qa.long_notes?.notes > 0 && (
          <span className="chip !h-8 !px-3" title="Long held notes sung again with extra quality steps">
            {qa.long_notes.notes} long notes polished
          </span>
        )}
        {qa.source_warning && (
          <span className="chip chip-rose !h-auto !py-1.5 !px-3 max-w-full whitespace-normal" title={qa.source_warning}>
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> {qa.source_warning}
          </span>
        )}
        {qa.range?.warning && (
          <span className="chip chip-rose !h-8 !px-3 max-w-full truncate" title={qa.range.warning}>
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> Song {qa.range.song} · voice {qa.range.voice}
          </span>
        )}
      </div>
      {fixMsg && <div className="text-[11px] text-white/55 animate-fadeIn">{fixMsg}</div>}
      {sysInfo?.seedvc_available && (currentResults?.model_name || '') !== 'raw' && (
        <button type="button" onClick={useAsVoiceSample} disabled={savingSample || isCloudOnly} className="btn btn-ghost btn-sm !px-2 !h-7 text-[11px]"
          title={`If ${singerName} sang the original of this song, use that vocal as the sample Seed-VC copies`}>
          {savingSample ? <span className="ring-loader !w-3 !h-3" /> : <Mic />} Use original vocal as {singerName}'s Seed-VC voice
        </button>
      )}
      {sampleMsg && <div className="text-[11px] text-white/55 animate-fadeIn">{sampleMsg}</div>}
    </div>

    {/* Export bar */}
    <div className="grid grid-cols-2 gap-1.5 pt-3 mt-auto border-t border-white/[0.06] flex-shrink-0 [&>div]:contents [&_.btn]:w-full [&_.chip]:w-full [&_.chip]:justify-center">
      <div className="flex items-center gap-1.5 flex-wrap">
        <button type="button" onClick={() => setShowComposerTools(true)} className="btn btn-outline-teal btn-sm" title="Stems, MIDI, key/BPM and section re-render">
          <Layers /> Stems · MIDI
        </button>
        {!inReel && (
        <button
          type="button"
          onClick={() => {
            Object.values(stemAudiosRef.current || {}).forEach((el) => { try { el?.pause(); } catch (e) { } });
            setIsPlaying(false);
            setShowReelStudio(true);
          }}
          className="btn btn-outline-gold btn-sm"
          title="Put this song on an Instagram reel or any video, then edit and export"
        >
          <Clapperboard /> Create reel
        </button>
        )}
      </div>
      <div className="flex items-center gap-1.5 flex-wrap">
        {currentResults.saved_to_cloud ? (
          <span className="chip chip-green !h-8 !px-3" title="The Master 3D mix is saved in cloud storage">
            <CheckCircle2 className="w-3.5 h-3.5" /> Saved to cloud
          </span>
        ) : (
          <button
            type="button"
            onClick={() => handleSaveToCloud()}
            disabled={isSavingToCloud}
            className="btn btn-outline-gold btn-sm"
            title="Save the Master 3D mix (~2.8 MB) to cloud storage"
          >
            {isSavingToCloud ? <span className="ring-loader !w-3.5 !h-3.5" /> : <Cloud />}
            {isSavingToCloud ? 'Saving…' : 'Save to cloud'}
          </button>
        )}
        <a
          href={currentResults.master_remastered_wav || `/api/audio/${currentJob.id}/master_wav`}
          download={`${currentResults.title || 'ReCover_Song'}_Master_3D.wav`}
          className="btn btn-secondary btn-sm"
        >
          <Download className="text-[#635bff]" /> Master WAV
        </a>
        <a
          href={currentResults.master_remastered_mp3 || `/api/audio/${currentJob.id}/master_mp3`}
          download={`${currentResults.title || 'ReCover_Song'}_Master_3D.mp3`}
          className="btn btn-secondary btn-sm"
        >
          <Download className="text-[#635bff]" /> Master MP3
        </a>
      </div>
    </div>
      </div>
  );

  return (
    <div className="flex flex-col md:flex-row min-h-[100dvh] md:h-screen w-full text-white overflow-x-clip md:overflow-hidden font-sans select-none">

      {/* HTML5 Audio Engine for Available Stems */}
      {activeStemKeys.map((stemKey) => (
        <audio
          key={stemKey}
          ref={(el) => {
            stemAudiosRef.current[stemKey] = el;
            if (stemKey === activeTrack) audioRef.current = el;
          }}
          src={stemBlobUrls[stemKey] || (currentJob?.id && currentResults ? getStemSource(stemKey) : undefined)}
          preload="auto"
          onTimeUpdate={stemKey === activeTrack ? handleTimeUpdate : undefined}
          onLoadedMetadata={stemKey === activeTrack ? handleTimeUpdate : undefined}
          onDurationChange={(e) => {
            if (stemKey === activeTrack && e.target.duration && !isNaN(e.target.duration) && e.target.duration > 0) {
              setDuration(e.target.duration);
            }
          }}
          onWaiting={() => {
            if (stemKey === activeTrack) setIsAudioLoading(true);
          }}
          onPlaying={() => {
            if (stemKey === activeTrack) {
              setIsAudioLoading(false);
              setIsPlaying(true);
            }
          }}
          onCanPlay={() => {
            if (stemKey === activeTrack) setIsAudioLoading(false);
          }}
          onCanPlayThrough={() => {
            if (stemKey === activeTrack) setIsAudioLoading(false);
          }}
          onPlay={() => {
            if (stemKey === activeTrack) setIsPlaying(true);
          }}
          onPause={() => {
            if (stemKey === activeTrack) {
              setIsAudioLoading(false);
              setIsPlaying(false);
            }
          }}
          onEnded={() => {
            if (stemKey === activeTrack) {
              setIsAudioLoading(false);
              setIsPlaying(false);
            }
          }}
          onError={() => {
            if (stemKey === activeTrack) {
              setIsAudioLoading(false);
              setIsPlaying(false);
            }
          }}
        />
      ))}

      {/* =========================================================================
          MOBILE TOP BAR
         ========================================================================= */}
      <header className="md:hidden sticky top-0 z-30 flex items-center justify-between gap-2 px-3 h-14 bg-[#f6f9fc]/90 backdrop-blur-xl border-b border-white/[0.06]">
        <div className="flex items-center gap-1 min-w-0">
          <button type="button" onClick={() => setMobileNavOpen(true)} className="btn btn-ghost btn-sm btn-icon" title="Menu" aria-label="Open menu">
            <Menu />
          </button>
          <button type="button" onClick={onBackToLanding} className="flex items-center gap-2 cursor-pointer min-w-0" title="Back to the home page">
            <BrandMark size={28} />
            <BrandName className="text-lg" />
          </button>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <div className="seg">
            {[
              { id: 'studio', icon: Compass, label: 'Studio' },
              { id: 'my-songs', icon: Music2, label: 'My Songs' },
            ].map(({ id, icon: Icon, label }) => (
              <button key={id} type="button" className="seg-item !px-2.5" data-active={activeTab === id} data-tone="gold" onClick={() => setActiveTab(id)} title={label} aria-label={label}>
                <Icon />
              </button>
            ))}
          </div>
          <button type="button" onClick={requestStartNewSong} className="btn btn-primary btn-sm btn-icon" title="New song" aria-label="New song">
            <PlusCircle />
          </button>
        </div>
      </header>

      {mobileNavOpen && (
        <div className="md:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-sm animate-fadeIn" onClick={() => setMobileNavOpen(false)} />
      )}

      {/* =========================================================================
          SIDEBAR (slide-in drawer on mobile)
         ========================================================================= */}
      <aside className={`fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] overflow-y-auto transition-transform duration-300 ${mobileNavOpen ? 'translate-x-0' : '-translate-x-full'} md:static md:z-20 md:translate-x-0 md:w-60 lg:w-64 md:overflow-visible bg-[#f6f3ff] md:bg-[#ffffff]/40 backdrop-blur-xl border-r border-[#ffffff]/70 flex flex-col justify-between gap-5 p-4 flex-shrink-0`}>
        <div className="space-y-5">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={onBackToLanding}
              className="flex items-center gap-2.5 px-2 pt-1 cursor-pointer select-none group"
              title="Back to the home page"
            >
              <BrandMark size={32} />
              <BrandName className="text-xl" />
            </button>
            <button type="button" onClick={() => setMobileNavOpen(false)} className="md:!hidden btn btn-ghost btn-sm btn-icon" title="Close menu" aria-label="Close menu">
              <X />
            </button>
          </div>

          <button type="button" onClick={() => { setMobileNavOpen(false); requestStartNewSong(); }} className="btn btn-primary w-full">
            <PlusCircle /> New song
          </button>

          <nav>
            <div className="px-3 pb-2 eyebrow !text-[10px] text-white/35">Workspace</div>
            <div className="relative space-y-1">
              <span className="nav-pill" style={{ transform: `translateY(${activeTab === 'my-songs' ? 44 : 0}px)` }} aria-hidden="true" />
              {[
                { id: 'studio', label: 'Studio', icon: Compass },
                { id: 'my-songs', label: 'My Songs', icon: Music2, count: cloudSavedJobs.length },
              ].map(({ id, label, icon: Icon, count }) => {
                const on = activeTab === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => { setActiveTab(id); setMobileNavOpen(false); }}
                    className={`relative w-full flex items-center justify-between gap-3 pl-7 pr-3 h-10 rounded-full text-sm transition-colors duration-300 cursor-pointer ${on ? 'text-white font-semibold' : 'text-white/60 hover:text-white'}`}
                  >
                    <span className="flex items-center gap-3">
                      <Icon className={`w-4 h-4 transition-transform duration-300 ${on ? 'text-[#635bff] scale-110' : ''}`} />
                      {label}
                    </span>
                    {count > 0 && <span className="chip chip-gold !h-5 !px-2 !text-[10px]">{count}</span>}
                  </button>
                );
              })}
            </div>
          </nav>


          {/* Now playing mini card */}
          {currentResults && (
            <div className="panel-inset p-3 flex items-center gap-3 animate-fadeIn">
              <div className={`vinyl w-10 h-10 shrink-0 ${isPlaying ? 'is-playing' : ''}`}>
                <div className="vinyl-label bg-[#635bff]">
                  {currentResults.thumbnail && <img src={currentResults.thumbnail} alt="" className="w-full h-full object-cover" />}
                </div>
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold text-white truncate">{cleanTitle(currentResults.title, 'Studio Audio Project')}</div>
                <div className="text-[10px] text-white/45 truncate">{singerName}</div>
              </div>
              <span className={`eq-loader text-[#635bff] ${isPlaying ? '' : 'is-paused'}`}><span /><span /><span /></span>
            </div>
          )}
        </div>

        {/* Signed-in user: picture, name and a log-out door */}
        {auth?.user ? (
          <div className="panel-inset px-2.5 py-2 flex items-center gap-2.5">
            <span className="w-9 h-9 shrink-0 rounded-full overflow-hidden grid place-items-center bg-gradient-to-br from-[#635bff] to-[#e5468f] text-sm font-semibold text-[#ffffff]">
              {auth.user.picture
                ? <img src={auth.user.picture} alt="" referrerPolicy="no-referrer" className="w-full h-full object-cover" />
                : (auth.user.name || auth.user.email || '?').charAt(0).toUpperCase()}
            </span>
            <span className="min-w-0 flex-1 text-sm font-semibold text-white truncate" title={auth.user.email}>{auth.user.name || 'Signed in'}</span>
            <button
              type="button"
              onClick={auth.signOut}
              className="w-9 h-9 shrink-0 rounded-full grid place-items-center text-[#e11d48] hover:bg-[#e11d48]/10 transition-colors cursor-pointer"
              title="Log out"
              aria-label="Log out"
            >
              <DoorOpen className="w-[18px] h-[18px]" />
            </button>
          </div>
        ) : auth?.enabled && onLogin ? (
          <button type="button" onClick={onLogin} className="btn btn-secondary w-full text-xs">
            Log in with Google
          </button>
        ) : null}
      </aside>

      {/* =========================================================================
          MAIN WORKSPACE (fixed to viewport height)
         ========================================================================= */}
      <main className="flex-1 min-w-0 flex flex-col bg-transparent md:h-screen overflow-x-clip md:overflow-hidden relative select-none">
        <div className="hero-grid absolute inset-0 pointer-events-none" />
        <div className="aurora pointer-events-none absolute -top-48 right-[-15%] w-[900px] h-[560px] opacity-60" />

        <div className="relative flex-1 md:h-full md:max-h-screen md:overflow-hidden p-3 sm:p-4 lg:p-5 flex flex-col">

          {/* ===================================================== MY SONGS */}
          {activeTab === 'my-songs' && (
            <div className="max-w-6xl w-full mx-auto md:h-full flex flex-col md:overflow-hidden gap-4 animate-fadeIn">
              <div className="flex items-end justify-between gap-3 flex-shrink-0 pt-2">
                <div>
                  <div className="eyebrow text-white/40">Library</div>
                  <h3 className="mt-1 text-2xl sm:text-3xl font-bold text-white tracking-tight">
                    My <span className="font-accent text-[#635bff]">songs</span>
                  </h3>
                </div>
                <span className="chip chip-gold">{cloudSavedJobs.length} {cloudSavedJobs.length === 1 ? 'track' : 'tracks'}</span>
              </div>

              {cloudSavedJobs.length === 0 ? (
                <div className="panel p-8 sm:p-14 text-center my-auto">
                  <div className="vinyl w-20 h-20 mx-auto is-playing">
                    <div className="vinyl-label bg-gradient-to-br from-[#635bff] to-[#00a99a]" />
                  </div>
                  <p className="mt-6 text-lg font-semibold text-white">No saved cloud songs yet</p>
                  <p className="mt-1 text-sm text-white/50 max-w-sm mx-auto">Songs saved to Cloudflare R2 will appear here automatically. Master 3D tracks are preserved in cloud storage.</p>
                  <button type="button" onClick={requestStartNewSong} className="btn btn-primary mt-6">
                    <PlusCircle /> Create a song
                  </button>
                </div>
              ) : (
                <div className="panel md:flex-1 md:min-h-0 flex flex-col overflow-hidden">
                  <div className="grid grid-cols-12 px-3 sm:px-5 py-3 text-[10px] font-mono text-white/35 uppercase tracking-[0.18em] border-b border-white/[0.06] flex-shrink-0">
                    <div className="col-span-1 text-center">#</div>
                    <div className="col-span-8 md:col-span-6">Track</div>
                    <div className="hidden md:block col-span-3">Voice</div>
                    <div className="col-span-3 md:col-span-2 text-right">Actions</div>
                  </div>

                  <div className="divide-y divide-white/[0.05] md:overflow-y-auto md:flex-1">
                    {cloudSavedJobs.map((j, idx) => {
                      const r = j.results || {};
                      const s = r.singer || j.metadata?.singer_name || 'Arijit Singh';
                      const isSelected = (currentJob?.id === j.id);
                      const displayTitle = cleanTitle(r.title || j.metadata?.title || 'Studio Audio Project');
                      const singer = SINGERS.find((x) => s.toLowerCase().includes(x.name.toLowerCase().split(' ')[0])) || null;
                      const tone = singer?.color || '#a78bfa';

                      return (
                        <div
                          key={j.id}
                          onClick={() => requestSwitchJob(j.id)}
                          className={`grid grid-cols-12 items-center px-3 sm:px-5 py-3 transition-colors duration-200 cursor-pointer group ${isSelected ? 'bg-white/[0.06]' : 'hover:bg-white/[0.03]'}`}
                        >
                          <div className="col-span-1 flex items-center justify-center">
                            {isSelected && isPlaying ? (
                              <span className="eq-loader text-[#635bff]"><span /><span /><span /></span>
                            ) : (
                              <>
                                <span className="text-xs font-mono text-white/35 group-hover:hidden">{String(idx + 1).padStart(2, '0')}</span>
                                <Play className="w-3.5 h-3.5 text-white hidden group-hover:block fill-current" />
                              </>
                            )}
                          </div>

                          <div className="col-span-8 md:col-span-6 flex items-center gap-2.5 sm:gap-3.5 min-w-0 pr-2 sm:pr-4">
                            <div className={`vinyl w-10 h-10 shrink-0 ${isSelected && isPlaying ? 'is-playing' : ''}`}>
                              <div className="vinyl-label" style={{ background: tone }}>
                                {r.thumbnail && <img src={r.thumbnail} alt="" className="w-full h-full object-cover" />}
                              </div>
                            </div>
                            <div className="min-w-0">
                              <h4 className={`text-sm font-semibold truncate ${isSelected ? 'text-[#635bff]' : 'text-white'}`} style={{ fontFamily: 'var(--font-sans)', letterSpacing: 0 }}>
                                {displayTitle}
                              </h4>
                              <div className="flex items-center gap-2 text-[11px] text-white/45 font-mono">
                                <span>{formatTime(r.duration || 180)}</span>
                                <span className="text-white/20">·</span>
                                <span className="text-[#635bff] flex items-center gap-1"><Cloud className="w-3 h-3 inline" /> Master 3D</span>
                                {isSelected && <><span className="text-white/20">·</span><span className="text-[#00a99a]">playing</span></>}
                              </div>
                            </div>
                          </div>

                          <div className="hidden md:flex col-span-3 items-center gap-2 min-w-0">
                            <span className="w-6 h-6 rounded-full grid place-items-center text-[9px] font-bold shrink-0" style={{ background: `${tone}22`, color: tone, border: `1px solid ${tone}55` }}>
                              {singer?.initials || s.slice(0, 2).toUpperCase()}
                            </span>
                            <span className="text-xs text-white/75 truncate">{s}</span>
                          </div>

                          <div className="col-span-3 md:col-span-2 flex items-center justify-end gap-1 sm:gap-1.5">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                requestSwitchJob(j.id);
                              }}
                              className="btn btn-secondary btn-sm"
                            >
                              <Play className="fill-current" />
                              <span className="hidden md:inline">Open</span>
                            </button>
                            <button
                              type="button"
                              onClick={(e) => onDeleteJob && onDeleteJob(j.id, e)}
                              className="btn btn-ghost btn-sm btn-icon hover:!text-rose-300"
                              title="Delete song"
                            >
                              <Trash2 />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ===================================================== STUDIO */}
          {activeTab === 'studio' && (
            <div className="w-full md:h-full flex flex-col gap-3 md:overflow-hidden animate-fadeIn">

              {/* Rendering: live pipeline status */}
              {(isSubmitting || (activeJobId && (currentJob?.status === 'processing' || currentJob?.status === 'queued'))) && currentJob && (
                <div className="animate-fadeIn my-auto max-w-4xl w-full mx-auto">
                  <ProcessingStatus job={currentJob} selectedModel={selectedModel} onReset={onResetJob} />
                </div>
              )}

              {/* ------------------------------------------------- PLAYER */}
              {currentResults && (
                <div className="panel rim-glow p-3 sm:p-5 md:flex-1 md:min-h-0 flex flex-col gap-3 overflow-hidden animate-fadeIn">

                  {/* Header: disc + title + badges */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 flex-shrink-0">
                    <div className="flex items-center gap-4 min-w-0">
                      <div className={`vinyl w-14 h-14 sm:w-16 sm:h-16 shrink-0 ${isPlaying ? 'is-playing' : ''}`}>
                        <div className="vinyl-label bg-gradient-to-br from-[#635bff] to-[#e5468f]">
                          {currentResults.thumbnail
                            ? <img src={currentResults.thumbnail} alt="" className="w-full h-full object-cover" />
                            : <Music2 className="w-6 h-6 text-[#ffffff]" />}
                        </div>
                      </div>
                      <div className="min-w-0">
                        <h3 className="text-lg sm:text-2xl font-bold text-white tracking-tight truncate leading-tight">
                          {cleanTitle(currentResults.title, 'Studio Audio Project')}
                        </h3>
                        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-semibold text-[#635bff]">{singerName}</span>
                          <span className="text-white/20">·</span>
                          <span className="text-white/50">3D spatial master</span>
                          {currentResults.engine && (
                            <>
                              <span className="text-white/20">·</span>
                              <span className={`chip !h-5 !px-2 !text-[10px] ${currentResults.engine === 'seedvc' ? 'chip-teal' : 'chip-gold'}`} title={currentResults.engine_reason || ''}>
                                Sung with {currentResults.engine === 'seedvc' ? 'Seed-VC' : currentResults.engine === 'rvc' ? 'RVC v2' : (currentResults.engine_label || currentResults.engine)}
                              </span>
                              {currentResults.settings?.engine === 'seedvc' && currentResults.engine !== 'seedvc' && (
                                <span className="chip chip-rose !h-5 !px-2 !text-[10px]">Seed-VC wasn't ready, RVC used</span>
                              )}
                            </>
                          )}
                          <span className="text-white/20">·</span>
                          <span className="font-mono text-white/45">{formatTime(maxDuration)}</span>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="md:flex-1 md:min-h-0 grid lg:grid-cols-[minmax(0,1fr)_360px] xl:grid-cols-[minmax(0,1fr)_400px] gap-4">
                    {/* LEFT: the player and its play controls */}
                    <div className="flex flex-col gap-3 min-h-0 min-w-0">
                  {/* Stage: live aura + 3D orb, real waveform, scrubber */}
                  <div className="flex-1 min-h-[320px] md:min-h-0 flex">
                    <div className={`panel-inset player-stage ${isPlaying ? 'is-live' : ''} p-3 sm:p-4 flex flex-col gap-3 min-h-0 flex-1 min-w-0`}>
                      <div className="stage-mesh" aria-hidden="true"><GradientMesh paused={!isPlaying} /></div>
                      <div className="flex items-center justify-between gap-3 flex-shrink-0">
                        <div />
                        <div className="flex items-center gap-3 shrink-0">
                          <span className="font-mono text-xs text-white/50 tabular-nums">
                            <span className="text-[#635bff] font-semibold text-sm">{formatTime(playhead)}</span> / {formatTime(maxDuration)}
                          </span>
                          <div className="hidden sm:flex items-center gap-2 pl-3 border-l border-white/10 w-32">
                            <button
                              type="button"
                              onClick={() => {
                                const nextMuted = !isMuted;
                                setIsMuted(nextMuted);
                                const activeEl = stemAudiosRef.current[activeTrack];
                                if (activeEl) {
                                  activeEl.muted = nextMuted;
                                  activeEl.volume = nextMuted ? 0 : volume;
                                }
                              }}
                              className="text-white/60 hover:text-white transition-colors cursor-pointer"
                              title={isMuted ? 'Unmute' : 'Mute'}
                            >
                              {isMuted ? <VolumeX className="w-4 h-4 text-rose-400" /> : <Volume2 className="w-4 h-4" />}
                            </button>
                            <FillRange
                              value={isMuted ? 0 : volume}
                              min={0}
                              max={1}
                              step={0.05}
                              color="rgba(10,37,64,0.75)"
                              onChange={(e) => {
                                const v = parseFloat(e.target.value);
                                setVolume(v);
                                setIsMuted(false);
                                const activeEl = stemAudiosRef.current[activeTrack];
                                if (activeEl) {
                                  activeEl.muted = false;
                                  activeEl.volume = v;
                                }
                              }}
                            />
                          </div>
                        </div>
                      </div>

                      {/* Voice ring driven by the real audio at the playhead */}
                      <div className={`relative grid place-items-center overflow-hidden transition-[height,max-height] duration-300 ${showAcousticPanel
                        ? 'h-44 sm:h-52 md:h-auto md:flex-1 md:min-h-[140px] md:max-h-[240px]'
                        : 'h-64 sm:h-80 md:h-auto md:flex-1 md:min-h-[150px]'}`}>
                        <ClassicSpectrum className="h-full" color={ringColor} getBands={getRingBands} paused={!isPlaying} />
                      </div>

                      {/* Real waveform of the track (click to seek) */}
                      <div
                        onClick={handleSeek}
                        onMouseMove={(e) => {
                          if (!maxDuration) return;
                          const rect = e.currentTarget.getBoundingClientRect();
                          const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                          setHoverTime(ratio * maxDuration);
                          setHoverX(e.clientX - rect.left);
                        }}
                        onMouseLeave={() => setHoverTime(null)}
                        className={`relative ${showAcousticPanel ? 'h-8' : 'h-12'} flex-shrink-0 w-full flex items-center gap-[1px] sm:gap-[2px] px-1 wave-reveal cursor-pointer group rounded-xl bg-[#f6f9fc] border border-white/[0.06] transition-[height] duration-300`}
                        title="Click to seek"
                      >
                        {duration > 0 && (
                          <div
                            className="absolute top-0 bottom-0 w-[2px] rounded-full bg-[#635bff] shadow-[0_0_14px_#635bff] z-20 pointer-events-none transition-[left] duration-200 ease-linear"
                            style={{ left: `${playPct * 100}%` }}
                          />
                        )}
                        {hoverTime !== null && (
                          <div
                            className="absolute -top-1 px-2 py-0.5 rounded-md bg-[#f6f9fc] border border-white/15 text-[11px] font-mono text-[#635bff] pointer-events-none z-30 -translate-x-1/2 -translate-y-full shadow-xl"
                            style={{ left: `${hoverX}px` }}
                          >
                            {formatTime(hoverTime)}
                          </div>
                        )}
                        {(decoded?.peaks || WAVE.map((h) => h / 100)).map((v, idx, arr) => {
                          const pos = idx / (arr.length - 1);
                          const played = pos <= playPct;
                          const near = isPlaying && Math.abs(pos - playPct) * arr.length < 3;
                          return (
                            <div key={idx} className="flex-1 h-full flex items-center justify-center">
                              <span
                                style={{ height: `${Math.max(8, v * 90)}%` }}
                                className={`wave-bar w-full max-w-[3px] rounded-full transition-[background-color,transform] duration-200 ${near ? 'wave-bar-hot' : ''} ${played
                                  ? 'bg-gradient-to-t from-[#635bff] to-[#8f88ff]'
                                  : decoded ? 'bg-white/20 group-hover:bg-white/30' : 'bg-white/[0.07]'}`}
                              />
                            </div>
                          );
                        })}
                      </div>

                      {/* Scrubber */}
                      <div className="flex-shrink-0">
                        <input
                          type="range"
                          min="0"
                          max={duration > 0 ? duration : (currentResults?.duration || 100)}
                          step="0.05"
                          value={playhead}
                          onMouseDown={handleSeekStart}
                          onTouchStart={handleSeekStart}
                          onChange={handleSeekChange}
                          onMouseUp={handleSeekEnd}
                          onTouchEnd={handleSeekEnd}
                          className="lyra-range w-full cursor-pointer"
                          style={{ background: `linear-gradient(90deg, #635bff ${playPct * 100}%, rgba(10,37,64,0.1) ${playPct * 100}%)` }}
                        />
                        <div className="mt-1.5 flex justify-between items-center text-[10px] font-mono text-white/40">
                          <span>{formatTime(playhead)}</span>
                          {isFullyLoaded && (
                            <span className="text-[#00a99a] flex items-center gap-1 font-mono text-[9px] opacity-80" title="Audio is 100% pre-buffered in browser memory. Instant 0ms seeking.">
                              <span className="w-1.5 h-1.5 rounded-full bg-[#00a99a]" /> 100% Loaded in RAM
                            </span>
                          )}
                          {duration > 0 && <span>-{formatTime(Math.max(0, duration - playhead))}</span>}
                        </div>
                      </div>
                    </div>
                  </div>

                      <div className="flex justify-center flex-shrink-0">
                        <div className="dock">
                      <button type="button" onClick={() => skipTime(-10)} className="btn btn-ghost btn-icon" title="Back 10 seconds">
                        <RotateCcw />
                      </button>
                      <button
                        type="button"
                        onClick={handlePlayPause}
                        disabled={isAudioLoading}
                        className={`relative w-14 h-14 rounded-full grid place-items-center text-[#ffffff] cursor-pointer transition-transform hover:scale-105 active:scale-95 disabled:cursor-wait ${isPlaying ? 'play-burst' : ''}`}
                        style={{ background: 'linear-gradient(160deg, #8f88ff, #635bff 55%, #4338ca)', boxShadow: '0 1px 0 rgba(255,255,255,0.35) inset, 0 12px 30px -8px rgba(99,91,255,0.7)' }}
                        title={isAudioLoading ? 'Buffering…' : isPlaying ? 'Pause' : 'Play'}
                      >
                        {isAudioLoading ? (
                          <span className="ring-loader !w-6 !h-6 !border-[2.5px] !border-[#ffffff]/30 !border-t-[#ffffff]" />
                        ) : isPlaying ? (
                          <Pause key="pause" className="icon-swap w-6 h-6 fill-current" />
                        ) : (
                          <Play key="play" className="icon-swap w-6 h-6 fill-current ml-0.5" />
                        )}
                      </button>
                      <button type="button" onClick={() => skipTime(10)} className="btn btn-ghost btn-icon" title="Forward 10 seconds">
                        <RotateCw />
                      </button>
                    </div>
                      </div>
                    </div>

                    {/* RIGHT: every control, always visible */}
                    {renderSongControls()}
                  </div>
                </div>
              )}

              {/* Error */}
              {errorMsg && (
                <div className="flex-shrink-0 px-4 py-3 rounded-2xl bg-[#fff1f2] border border-[#fecdd3] text-[#9f1239] text-sm font-medium flex items-center justify-between gap-3 animate-fadeIn shadow-[0_10px_24px_-18px_rgba(225,29,72,0.6)]">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <AlertCircle className="w-4 h-4 text-[#e11d48] flex-shrink-0" />
                    <span className="break-words leading-relaxed">{errorMsg}</span>
                  </div>
                  {/(blocked|bot|helper|sign in to confirm)/i.test(errorMsg) && !helperStatus?.online && (
                    <button type="button" onClick={() => setShowHelper(true)} className="btn btn-outline-gold btn-sm shrink-0">
                      Use my computer
                    </button>
                  )}
                  {setErrorMsg && (
                    <button
                      type="button"
                      onClick={() => setErrorMsg('')}
                      className="p-1 rounded-lg text-[#e11d48] hover:bg-[#ffe4e6] transition-colors shrink-0"
                      title="Dismiss error"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  )}
                </div>
              )}

              {/* ------------------------------------------------- CREATE DOCK */}
              {(!currentResults && !activeJobId) && (
                <div className="panel rim-glow p-3 sm:p-5 lg:p-6 md:flex-1 md:min-h-0 flex flex-col gap-4 md:overflow-y-auto animate-fadeIn">

                  {/* Title + mode switch (the whole form fits one screen; Convert is always visible) */}
                  <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 flex-shrink-0">
                    <div>
                      <div className="eyebrow text-white/40">New song</div>
                      <h3 className="mt-1 text-xl sm:text-2xl font-bold text-white tracking-tight">
                        {creationCategory === 'sang_by_me'
                          ? <>Your <span className="font-accent text-[#635bff]">vocal take</span></>
                          : <>AI <span className="font-accent text-[#00a99a]">song cover</span></>}
                      </h3>
                      <p className="text-xs text-white/50 mt-0.5">
                        {creationCategory === 'sang_by_me' ? 'Record or upload yourself — ReCover tunes, cleans and masters it.' : 'Separate any song and re-sing the lead in another voice.'}
                      </p>
                    </div>
                    <div className="seg self-start lg:self-auto">
                      <button
                        type="button"
                        className="seg-item"
                        data-active={creationCategory === 'sang_by_me'}
                        data-tone="gold"
                        onClick={() => {
                          setCreationCategory('sang_by_me');
                          if (ingestMethod === 'spotify' || ingestMethod === 'youtube' || ingestMethod === 'instagram') {
                            setIngestMethod('record');
                          }
                        }}
                      >
                        <Mic /> Vocal take
                      </button>
                      <button
                        type="button"
                        className="seg-item"
                        data-active={creationCategory === 'cover'}
                        data-tone="teal"
                        onClick={() => {
                          setCreationCategory('cover');
                          if (ingestMethod === 'record') {
                            setIngestMethod('file');
                          }
                        }}
                      >
                        <Sparkles /> AI cover
                      </button>
                    </div>
                  </div>

                  <div className="grid lg:grid-cols-[1.15fr_1fr] gap-4 md:flex-1 md:min-h-0">
                    {/* LEFT: source */}
                    <div className="flex flex-col gap-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="eyebrow text-white/45"><span className="text-[#635bff]">01</span> Source</span>
                        <div className="seg">
                          {(creationCategory === 'sang_by_me'
                            ? [
                                { id: 'record', label: 'Record', icon: Mic },
                                { id: 'file', label: 'Upload', icon: Upload },
                              ]
                            : [
                                { id: 'file', label: 'Upload', icon: Upload },
                                { id: 'spotify', label: 'Spotify', icon: LinkIcon },
                                { id: 'youtube', label: 'YouTube', icon: Disc },
                                { id: 'instagram', label: 'Reel', icon: Clapperboard },
                              ]
                          ).map((tab) => {
                            const Icon = tab.icon;
                            return (
                              <button
                                key={tab.id}
                                type="button"
                                className="seg-item"
                                data-active={ingestMethod === tab.id}
                                onClick={() => {
                                  if (previewAudioRef.current) previewAudioRef.current.pause();
                                  setPreviewPlaying(false);
                                  setIngestMethod(tab.id);
                                }}
                              >
                                <Icon /> {tab.label}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      {/* Shared preview audio element for recording or uploaded audio */}
                      <audio
                        ref={previewAudioRef}
                        src={rawAudioUrl}
                        onTimeUpdate={(e) => setPreviewTime(e.target.currentTime)}
                        onLoadedMetadata={(e) => {
                          const el = e.target;
                          if (Number.isFinite(el.duration)) {
                            setPreviewDuration(el.duration);
                            return;
                          }
                          // Recorded WebM has no duration header: seek past the end once so the browser measures it
                          const onDuration = () => {
                            if (!Number.isFinite(el.duration)) return;
                            el.removeEventListener('durationchange', onDuration);
                            setPreviewDuration(el.duration);
                            el.currentTime = 0;
                          };
                          el.addEventListener('durationchange', onDuration);
                          el.currentTime = 1e101;
                        }}
                        onEnded={() => setPreviewPlaying(false)}
                        onPause={() => setPreviewPlaying(false)}
                        onPlay={() => setPreviewPlaying(true)}
                      />

                      <div className="flex-1 min-h-[220px] flex flex-col">
                        {/* Upload */}
                        {ingestMethod === 'file' && (
                          <>
                            <input
                              ref={fileInputRef}
                              type="file"
                              accept="audio/*"
                              className="hidden"
                              onChange={(e) => {
                                if (e.target.files && e.target.files[0]) {
                                  handleFileUpload(e.target.files[0]);
                                }
                              }}
                            />
                            {audioFile && !isRecordedTake ? (
                              <div className="flex-1 panel-inset p-4 flex flex-col justify-center gap-4 animate-fadeIn">
                                <div className="flex items-center gap-3.5 min-w-0">
                                  <div className="w-12 h-12 rounded-2xl grid place-items-center shrink-0 bg-emerald-500/10 text-emerald-300 border border-emerald-500/25">
                                    <FileAudio className="w-5 h-5" />
                                  </div>
                                  <div className="min-w-0 flex-1">
                                    <div className="text-sm font-semibold text-white truncate">{rawAudioFile?.name || audioFile.name}</div>
                                    <div className="text-[11px] font-mono text-white/45">
                                      {((rawAudioFile || audioFile).size / (1024 * 1024)).toFixed(2)} MB
                                    </div>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      if (previewAudioRef.current) previewAudioRef.current.pause();
                                      setPreviewPlaying(false);
                                      setAudioFile(null);
                                      setRawAudioFile(null);
                                      setRawAudioUrl(null);
                                      fileInputRef.current?.click();
                                    }}
                                    className="btn btn-secondary btn-sm"
                                  >
                                    Change
                                  </button>
                                </div>
                                <p className="text-[11px] text-white/45 font-mono flex items-center gap-1.5"><span className="w-1.5 h-1.5 rounded-full bg-[#635bff]" /> Autotune is applied when you convert</p>
                                <PreviewPlayer
                                  playing={previewPlaying}
                                  onToggle={togglePreviewPlay}
                                  time={previewTime}
                                  duration={previewDuration}
                                  formatTime={formatTime}
                                  onSeek={(e) => {
                                    const val = parseFloat(e.target.value);
                                    setPreviewTime(val);
                                    if (previewAudioRef.current) previewAudioRef.current.currentTime = val;
                                  }}
                                />
                              </div>
                            ) : (
                              <div
                                onDragOver={(e) => { e.preventDefault(); setDragActive(true); }}
                                onDragLeave={() => setDragActive(false)}
                                onDrop={(e) => {
                                  e.preventDefault();
                                  setDragActive(false);
                                  if (e.dataTransfer.files && e.dataTransfer.files[0]) {
                                    handleFileUpload(e.dataTransfer.files[0]);
                                  }
                                }}
                                onClick={() => fileInputRef.current?.click()}
                                className={`flex-1 rounded-2xl border-2 border-dashed p-6 flex flex-col items-center justify-center gap-3 text-center cursor-pointer transition-all duration-300 ${dragActive
                                  ? 'border-[#635bff] bg-[#635bff]/[0.07] scale-[0.99]'
                                  : 'border-white/12 hover:border-white/25 bg-white/[0.015] hover:bg-white/[0.03]'}`}
                              >
                                <DropArt active={dragActive} />
                                <div>
                                  <div className="text-sm sm:text-base font-semibold text-white">
                                    {dragActive ? 'Drop it here' : creationCategory === 'sang_by_me' ? 'Drop your vocal, or click to browse' : 'Drop a song, or click to browse'}
                                  </div>
                                  <p className="text-xs text-white/45 mt-1">WAV, MP3, FLAC, M4A or OGG · up to 100 MB · auto-tuned on upload</p>
                                </div>
                              </div>
                            )}
                          </>
                        )}

                        {/* Instagram reel link: convert its sound, then edit the reel with the new song */}
                        {ingestMethod === 'instagram' && (
                          <div className="flex-1 panel-inset p-4 flex flex-col justify-center gap-3 animate-fadeIn">
                            <div className="flex items-center gap-3">
                              <span className="w-10 h-10 rounded-xl grid place-items-center border bg-[#d62976]/10 border-[#d62976]/25 text-[#d62976]">
                                <Clapperboard className="w-4 h-4" />
                              </span>
                              <div>
                                <div className="text-sm font-semibold text-white">Instagram reel link</div>
                                <div className="text-[11px] text-white/45">ReCover re-sings the reel's song, then opens the video editor with it.</div>
                              </div>
                            </div>
                            <div className="field">
                              <input type="url" placeholder="https://www.instagram.com/reel/…" value={reelUrl} onChange={(e) => setReelUrl(e.target.value)} />
                              {reelUrl && (
                                <button type="button" onClick={() => setReelUrl('')} className="text-white/40 hover:text-white cursor-pointer" title="Clear"><X className="w-4 h-4" /></button>
                              )}
                            </div>
                            {reelUrl && !reelLinkOk && (
                              <span className="text-[11px] text-[#e11d48]">
                                {/instagram\.com\/direct\//i.test(reelUrl)
                                  ? "That's a chat link (instagram.com/direct/...). Open the reel itself, tap Share → Copy link."
                                  : 'Paste a reel or post link, like instagram.com/reel/...'}
                              </span>
                            )}
                            <div className="flex items-center gap-2 text-[11px] text-white/45">
                              <span className="h-px flex-1 bg-[#0a2540]/10" /> or <span className="h-px flex-1 bg-[#0a2540]/10" />
                            </div>
                            <label className="flex items-center gap-3 rounded-xl border border-dashed border-[#0a2540]/15 bg-[#ffffff]/70 px-3 py-2.5 cursor-pointer hover:border-[#d62976]/50">
                              <Upload className="w-4 h-4 text-[#d62976] shrink-0" />
                              <span className="min-w-0 flex-1 text-xs">
                                <span className="block font-semibold text-white truncate">{reelVideo ? reelVideo.name : 'Upload the reel video'}</span>
                                <span className="block text-white/45">{reelVideo ? `${(reelVideo.size / 1e6).toFixed(1)} MB · used instead of the link` : 'Saved the reel? MP4 or MOV, under 100 MB. Always works.'}</span>
                              </span>
                              {reelVideo && (
                                <button type="button" onClick={(e) => { e.preventDefault(); setReelVideo(null); }} className="text-white/40 hover:text-white" title="Remove"><X className="w-4 h-4" /></button>
                              )}
                              <input type="file" accept="video/*,.mp4,.mov,.webm" className="hidden" onChange={(e) => { setReelVideo(e.target.files?.[0] || null); e.target.value = ''; }} />
                            </label>
                            {helperStatus?.online ? (
                              <span className="self-start chip chip-green"><CheckCircle2 className="w-3 h-3" /> Downloads through your computer ({helperStatus.helper?.name || 'helper'})</span>
                            ) : (
                              <button type="button" onClick={() => setShowHelper(true)} className="self-start text-[11px] text-white/40 hover:text-white underline underline-offset-2 cursor-pointer"
                                title="Instagram often blocks downloads from cloud servers; the helper downloads on your computer instead">
                                Instagram blocking downloads? Download through your computer
                              </button>
                            )}
                          </div>
                        )}

                        {/* Spotify / YouTube link */}
                        {(ingestMethod === 'spotify' || ingestMethod === 'youtube') && (
                          <div className="flex-1 panel-inset p-4 flex flex-col justify-center gap-3 animate-fadeIn">
                            <div className="flex items-center gap-3">
                              <span className={`w-10 h-10 rounded-xl grid place-items-center border ${ingestMethod === 'spotify' ? 'bg-green-500/10 border-green-500/25 text-green-400' : 'bg-red-500/10 border-red-500/25 text-red-400'}`}>
                                {ingestMethod === 'spotify' ? <LinkIcon className="w-4 h-4" /> : <Disc className="w-4 h-4" />}
                              </span>
                              <div>
                                <div className="text-sm font-semibold text-white">{ingestMethod === 'spotify' ? 'Spotify track link' : 'YouTube video link'}</div>
                                <div className="text-[11px] text-white/45">ReCover fetches the audio and separates the vocal.</div>
                              </div>
                            </div>
                            <div className="field">
                              <input
                                type="url"
                                placeholder={ingestMethod === 'spotify' ? 'https://open.spotify.com/track/…' : 'https://www.youtube.com/watch?v=…'}
                                value={ingestMethod === 'spotify' ? spotifyUrl : youtubeUrl}
                                onChange={(e) => (ingestMethod === 'spotify' ? setSpotifyUrl(e.target.value) : setYoutubeUrl(e.target.value))}
                              />
                              {(ingestMethod === 'spotify' ? spotifyUrl : youtubeUrl) && (
                                <button
                                  type="button"
                                  onClick={() => (ingestMethod === 'spotify' ? setSpotifyUrl('') : setYoutubeUrl(''))}
                                  className="text-white/40 hover:text-white cursor-pointer"
                                  title="Clear"
                                >
                                  <X className="w-4 h-4" />
                                </button>
                              )}
                            </div>

                            {helperStatus?.online ? (
                              <span className="self-start chip chip-green" title="The ReCover download helper on your computer downloads these links">
                                <CheckCircle2 className="w-3 h-3" /> Downloads through your computer ({helperStatus.helper?.name || 'helper'})
                              </span>
                            ) : (
                              <button
                                type="button"
                                onClick={() => setShowHelper(true)}
                                className="self-start text-[11px] text-white/40 hover:text-white underline underline-offset-2 cursor-pointer"
                                title="YouTube blocks downloads from cloud servers; the helper downloads on your computer instead"
                              >
                                YouTube blocking downloads? Download through your computer
                              </button>
                            )}

                            {ingestMethod === 'spotify' && isFetchingSpotify && (
                              <div className="text-[11px] text-white/55 flex items-center gap-2 font-mono">
                                <span className="eq-loader text-green-400 !h-3"><span /><span /><span /></span> Looking up the track…
                              </div>
                            )}
                            {ingestMethod === 'spotify' && spotifyMeta && (
                              <div className="flex items-center gap-3 p-2.5 rounded-xl bg-white/[0.04] border border-white/10 animate-fadeIn">
                                {spotifyMeta.thumbnail && <img src={spotifyMeta.thumbnail} alt="" className="w-10 h-10 rounded-lg object-cover" />}
                                <div className="flex-1 min-w-0">
                                  <div className="text-sm font-semibold text-white truncate">{spotifyMeta.title}</div>
                                  <div className="text-[11px] text-white/55 truncate">{spotifyMeta.artist}</div>
                                </div>
                                <span className="chip chip-green">Matched</span>
                              </div>
                            )}
                          </div>
                        )}

                        {/* Record */}
                        {ingestMethod === 'record' && (
                          <div className="flex-1 panel-inset p-4 sm:p-5 flex flex-col justify-center gap-4 animate-fadeIn">
                            <div className="flex flex-wrap sm:flex-nowrap items-center gap-3 sm:gap-4">
                              <div className={`rec-orb w-14 h-14 shrink-0 ${isRecording ? 'is-live' : ''}`}>
                                <div className={`w-14 h-14 rounded-full grid place-items-center border transition-colors ${isRecording
                                  ? 'bg-rose-500/20 border-rose-400/60 text-rose-300'
                                  : isRecordedTake
                                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                                    : 'bg-[#635bff]/10 border-[#635bff]/35 text-[#635bff]'}`}>
                                  <Mic className="w-6 h-6" />
                                </div>
                              </div>
                              <div className="min-w-0 flex-1">
                                <div className="text-sm sm:text-base font-semibold text-white flex items-center gap-2">
                                  {isRecording ? (
                                    <><span className="rec-dot" /> Recording <span className="font-mono text-rose-300">{formatTime(recordingSeconds)}</span></>
                                  ) : isRecordedTake ? (
                                    <>Take ready <span className="text-xs font-mono font-normal text-white/45">{recordingSeconds ? `${recordingSeconds}s` : formatTime(previewDuration)}</span></>
                                  ) : 'Sing into your microphone'}
                                </div>
                                <p className="text-xs text-white/45 mt-0.5">
                                  {isRecording
                                    ? 'Sing clearly — stop when you are done.'
                                    : isRecordedTake
                                        ? 'Your take, untouched. Autotune is applied when you convert.'
                                        : 'Headphones help keep the backing track out of your take.'}
                                </p>
                              </div>
                              {isRecording ? (
                                <button type="button" onClick={stopRecording} className="btn btn-danger">
                                  <Square className="fill-current" /> Stop
                                </button>
                              ) : isRecordedTake ? (
                                <button type="button" onClick={startRecording} className="btn btn-secondary btn-sm">
                                  <RotateCcw /> Re-record
                                </button>
                              ) : (
                                <button type="button" onClick={startRecording} className="btn btn-primary">
                                  <span className="w-2 h-2 rounded-full bg-rose-600" /> Record
                                </button>
                              )}
                            </div>

                            {isRecording && <LiveMeter analyser={recAnalyser} className="w-full h-16" />}

                            {!isRecording && isRecordedTake && (
                              <div className="space-y-3 animate-fadeIn">
                                <PreviewPlayer
                                  playing={previewPlaying}
                                  onToggle={togglePreviewPlay}
                                  time={previewTime}
                                  duration={previewDuration || recordingSeconds}
                                  formatTime={formatTime}
                                  onSeek={(e) => {
                                    const val = parseFloat(e.target.value);
                                    setPreviewTime(val);
                                    if (previewAudioRef.current) previewAudioRef.current.currentTime = val;
                                  }}
                                />
                              </div>
                            )}

                            {!isRecording && !isRecordedTake && <LiveMeter analyser={null} className="w-full h-10 opacity-40" />}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* RIGHT: voice + engine */}
                    <div className="flex flex-col gap-4">
                      <div>
                        <span className="eyebrow text-white/45"><span className="text-[#635bff]">02</span> Voice</span>
                        <div className="mt-2.5 grid grid-cols-2 gap-2">
                          {creationCategory === 'sang_by_me' && (
                            <button type="button" onClick={() => setSelectedModel('raw')} className="option-card" data-active={selectedModel === 'raw'} style={{ '--accent': '#a78bfa' }}>
                              <span className="w-9 h-9 rounded-full grid place-items-center shrink-0 bg-[#a78bfa]/15 text-[#c4b5fd] border border-[#a78bfa]/40"><User className="w-4 h-4" /></span>
                              <span className="min-w-0">
                                <span className="block text-sm font-semibold truncate">My voice</span>
                                <span className="block text-[11px] text-white/45 truncate">In tune · no model</span>
                              </span>
                            </button>
                          )}
                          {SINGERS.map((sg) => (
                            <button key={sg.id} type="button" onClick={() => setSelectedModel(sg.id)} className="option-card" data-active={selectedModel === sg.id} style={{ '--accent': sg.color }}>
                              <span className="w-9 h-9 rounded-full grid place-items-center shrink-0 text-[11px] font-bold" style={{ background: `${sg.color}1f`, color: sg.color, border: `1px solid ${sg.color}66` }}>
                                {sg.initials}
                              </span>
                              <span className="min-w-0">
                                <span className="block text-sm font-semibold truncate">{sg.name}</span>
                                <span className="block text-[11px] text-white/45 truncate">{sg.vibe}</span>
                              </span>
                              {selectedModel === sg.id && <Check className="w-4 h-4 ml-auto shrink-0" style={{ color: sg.color }} />}
                            </button>
                          ))}
                          {creationCategory !== 'sang_by_me' && personalVoices.map((v) => (
                            <button key={v.id} type="button" onClick={() => setSelectedModel(v.id)} className="option-card" data-active={selectedModel === v.id} style={{ '--accent': '#a78bfa' }}>
                              <span className="w-9 h-9 rounded-full grid place-items-center shrink-0 text-[11px] font-bold bg-[#a78bfa]/15 text-[#7c5ce0] border border-[#a78bfa]/50">
                                {(v.name || '?').slice(0, 2).toUpperCase()}
                              </span>
                              <span className="min-w-0">
                                <span className="block text-sm font-semibold truncate">{v.name}</span>
                                <span className="block text-[11px] text-white/45 truncate">{v.seedvc_ready || v.is_ready ? 'Your voice' : 'Not trained yet'}</span>
                              </span>
                              {selectedModel === v.id && <Check className="w-4 h-4 ml-auto shrink-0 text-[#7c5ce0]" />}
                            </button>
                          ))}
                          {creationCategory !== 'sang_by_me' && engineInfo?.seedvc_installed && (
                            <button type="button" onClick={createVoice} className="option-card border-dashed !border-[#a78bfa]/50" title="Train Seed-VC on your own singing, then convert songs into your voice">
                              <span className="w-9 h-9 rounded-full grid place-items-center shrink-0 bg-[#a78bfa]/10 text-[#7c5ce0] border border-dashed border-[#a78bfa]/60"><PlusCircle className="w-4 h-4" /></span>
                              <span className="min-w-0">
                                <span className="block text-sm font-semibold truncate">Your voice</span>
                                <span className="block text-[11px] text-white/45 truncate">Train on your singing</span>
                              </span>
                            </button>
                          )}
                        </div>
                      </div>

                      <div>
                        <span className="eyebrow text-white/45"><span className="text-[#635bff]">03</span> Engine & pitch</span>
                        <div className="mt-2.5 grid grid-cols-2 gap-2">
                          {[
                            { id: 'rvc', name: 'RVC v2', sub: 'Tight pitch · 48 kHz', icon: Zap, color: GOLD },
                            { id: 'seedvc', name: 'Seed-VC', sub: 'Clear lyrics · 44.1 kHz', icon: Waves, color: TEAL },
                          ].map((en) => {
                            const blocked = (en.id === 'seedvc' && selectedModel !== 'raw' && seedvcState !== 'ready' && seedvcState !== 'unknown')
                              || (en.id === 'rvc' && !rvcReady);
                            const trainable = blocked && en.id === 'seedvc' && seedvcState === 'no_sample';
                            const training = en.id === 'seedvc' && seedvcTraining?.running;
                            const note = training ? `Training… ${seedvcTraining.progress || 0}%`
                              : !blocked ? en.sub
                                : en.id === 'rvc' ? 'No RVC model for this voice'
                                : seedvcState === 'installing' ? 'Installing… ready in a few minutes'
                                  : seedvcState === 'missing' ? 'Not installed'
                                    : 'Not trained yet · Train →';
                            return (
                            <button key={en.id} type="button" onClick={() => (trainable || training ? setShowSeedvcTrainer(true) : !blocked && setSelectedEngine(en.id))} disabled={blocked && !trainable}
                              className={`option-card ${blocked ? 'opacity-60 !cursor-not-allowed' : ''}`} data-active={selectedEngine === en.id} style={{ '--accent': en.color }}
                              title={blocked ? (seedvcState === 'no_sample'
                                ? 'Train Seed-VC on this singer\'s songs (a YouTube playlist) so it can sing as them'
                                : 'Seed-VC is not installed on this server yet') : undefined}>
                              <span className="w-9 h-9 rounded-xl grid place-items-center shrink-0" style={{ background: `${en.color}1a`, color: en.color, border: `1px solid ${en.color}55` }}>
                                <en.icon className="w-4 h-4" />
                              </span>
                              <span className="min-w-0">
                                <span className="block text-sm font-semibold">{en.name}</span>
                                <span className={`block text-[11px] truncate ${training ? 'text-[#00a99a] font-medium' : blocked ? 'text-[#e11d48] font-medium' : 'text-white/45'}`}>
                                  {blocked && seedvcState === 'installing' && <span className="ring-loader !w-2.5 !h-2.5 !border inline-block align-[-1px] mr-1" />}
                                  {note}
                                </span>
                              </span>
                            </button>
                            );
                          })}
                        </div>
                        {engineInfo?.seedvc_installed && selectedModel !== 'raw' && seedvcState === 'ready' && !seedvcTraining?.running && (
                          <button type="button" onClick={() => setShowSeedvcTrainer(true)} className="mt-1.5 text-[11px] text-white/45 hover:text-[#00a99a] underline">
                            {seedvcTraining?.trained ? 'Seed-VC trained on this voice · train again' : 'Train Seed-VC on this voice for a closer likeness'}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setFixPitch(!fixPitch)}
                          className="mt-2 w-full option-card !py-3"
                          aria-pressed={fixPitch}
                        >
                          <span className="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-white/[0.05] border border-white/10 text-[#635bff]">
                            <Music2 className="w-4 h-4" />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block text-sm font-semibold text-white">Fix pitch & auto-tune</span>
                            <span className="block text-[11px] text-white/45">{fixPitch ? 'Melody locked to the detected key' : 'Keep the raw, as-sung pitch'}</span>
                          </span>
                          <span className="switch" data-on={fixPitch} />
                        </button>
                        <button
                          type="button"
                          onClick={() => setPlainConversion(!plainConversion)}
                          className="mt-2 w-full option-card !py-3"
                          aria-pressed={plainConversion}
                        >
                          <span className="w-9 h-9 rounded-xl grid place-items-center shrink-0 bg-white/[0.05] border border-white/10 text-[#00a99a]">
                            <Sliders className="w-4 h-4" />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block text-sm font-semibold text-white">Plain conversion</span>
                            <span className="block text-[11px] text-white/45">{plainConversion ? 'Voice model only, no extras (to compare)' : 'Off: soft-part shaping, polish and engine mixing on'}</span>
                          </span>
                          <span className="switch" data-on={plainConversion} />
                        </button>

                      </div>

                    </div>
                  </div>

                  {/* Render */}
                  <button
                    type="button"
                    onClick={handleConvertTrigger}
                    disabled={isSubmitting || !hasValidInput}
                    className={`btn btn-lg w-full flex-shrink-0 ${isSubmitting || !hasValidInput ? 'btn-secondary' : 'btn-primary shine-btn'}`}
                  >
                    {isSubmitting ? (
                      <><span className="eq-loader"><span /><span /><span /><span /></span> Converting…</>
                    ) : (
                      <>
                        <Sparkles /> Convert song
                        <ArrowRight />
                      </>
                    )}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </main>

      <SeedVCTrainer
        open={showSeedvcTrainer}
        onClose={() => { setShowSeedvcTrainer(false); reloadSeedvcTraining(); fetch('/api/engines').then((r) => (r.ok ? r.json() : null)).then((d) => d && setEngineInfo(d)).catch(() => {}); }}
        modelId={selectedModel}
        singerName={voiceName}
        isPersonal={isPersonal}
        onDeleted={() => { setShowSeedvcTrainer(false); setSelectedModel('arijit_singh'); onVoicesChanged?.(); }}
      />

      {/* Save-to-cloud confirmation */}
      {showCloudModal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-md flex items-center justify-center p-4 animate-fadeIn">
          <div className="panel rim-glow p-6 sm:p-7 max-w-md w-full space-y-5 overflow-hidden animate-scaleIn">
            <div className="absolute -top-16 -left-16 w-40 h-40 bg-[#635bff]/15 rounded-full blur-3xl pointer-events-none" />
            <button
              type="button"
              onClick={() => {
                setShowCloudModal(false);
                setPendingAction(null);
              }}
              className="absolute top-4 right-4 btn btn-ghost btn-sm btn-icon"
              title="Close"
            >
              <X />
            </button>

            <div className="relative w-12 h-12 rounded-2xl bg-[#635bff]/12 border border-[#635bff]/35 grid place-items-center mx-auto text-[#635bff]">
              <Cloud className="w-6 h-6" />
            </div>

            <div className="relative text-center space-y-1.5">
              <h3 className="text-lg font-bold text-white tracking-tight">Save this master first?</h3>
              <p className="text-sm text-white/55">
                You're leaving <span className="text-[#635bff] font-medium">"{cleanTitle(currentResults?.title, 'Current track')}"</span>.
              </p>
            </div>

            <ul className="relative panel-inset p-3.5 space-y-2 text-xs text-white/65">
              <li className="flex gap-2"><span className="w-1.5 h-1.5 rounded-full bg-[#635bff] mt-1.5 shrink-0" /> Master 3D is uploaded directly to Cloudflare R2 cloud storage.</li>
              <li className="flex gap-2"><span className="w-1.5 h-1.5 rounded-full bg-[#00a99a] mt-1.5 shrink-0" /> Unsaved songs are removed immediately to keep your Mac disk free.</li>
            </ul>

            <div className="relative space-y-2">
              <button
                type="button"
                disabled={isSavingToCloud}
                onClick={async () => {
                  const success = await handleSaveToCloud();
                  if (success) {
                    setShowCloudModal(false);
                    executePendingAction(pendingAction);
                  }
                }}
                className="btn btn-primary w-full"
              >
                {isSavingToCloud ? <><span className="ring-loader" /> Saving…</> : <><Cloud /> Save to cloud</>}
              </button>
              <button
                type="button"
                disabled={isSavingToCloud}
                onClick={async () => {
                  setShowCloudModal(false);
                  if (currentJob?.id) {
                    try {
                      await fetch(`/api/jobs/${currentJob.id}`, { method: 'DELETE' });
                    } catch (e) { }
                  }
                  executePendingAction(pendingAction);
                }}
                className="btn btn-secondary w-full"
              >
                Don't save — discard local audio
              </button>
              <button
                type="button"
                disabled={isSavingToCloud}
                onClick={() => {
                  setShowCloudModal(false);
                  setPendingAction(null);
                }}
                className="btn btn-ghost w-full"
              >
                Stay in the studio
              </button>
            </div>
          </div>
        </div>
      )}

      <DownloadHelper open={showHelper} onClose={() => setShowHelper(false)} />


      <ReelStudio
        open={showReelStudio}
        onClose={() => setShowReelStudio(false)}
        job={currentJob}
        reelId={currentResults?.reel_id || ''}
        songTrack={reelTrack}
        audioVersion={audioVersion}
        songPanel={currentResults && showReelStudio ? renderSongControls(true) : null}
        onOpenHelper={() => setShowHelper(true)}
        helperOnline={!!helperStatus?.online}
      />

      <ComposerTools
        open={showComposerTools}
        onClose={() => setShowComposerTools(false)}
        job={currentJob}
        onRerendered={() => reloadStems(['master', 'master_clean', 'vocal_arijit'].filter((k) => availableStems.some((st) => st.id === k)))}
      />
    </div>
  );
}
