import React, { Suspense, lazy, useEffect } from 'react';
import { X, Cloud, Music2, ShieldCheck, Check } from 'lucide-react';
import LyraLogo from './LyraLogo';
import GradientMesh from './landing/GradientMesh';

const VoiceOrb = lazy(() => import('./three/VoiceOrb'));

function GoogleLogo() {
  return (
    <svg viewBox="0 0 48 48" className="w-5 h-5" aria-hidden="true">
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.9 1.2 8 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}

export default function LoginModal({ auth, open, onClose }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  // Close as soon as the Google sign-in completes
  useEffect(() => {
    if (open && auth.user) onClose();
  }, [open, auth.user, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-[#f1efff]/60 backdrop-blur-xl animate-fadeIn"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="login-title"
    >
      <div
        className="login-card relative w-full max-w-3xl overflow-hidden rounded-[2rem] grid md:grid-cols-[1fr_1.1fr] animate-scaleIn"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={onClose}
          className="absolute top-4 right-4 z-10 btn btn-secondary btn-sm btn-icon"
          aria-label="Close"
        >
          <X />
        </button>

        {/* Flowing gradient side */}
        <div className="relative h-48 md:h-auto md:min-h-[460px] overflow-hidden">
          <div className="absolute inset-0"><GradientMesh /></div>
          <div className="absolute inset-0 bg-gradient-to-t from-[#0a2540]/35 via-transparent to-transparent" />
          {/* the living voice orb floats over the gradient */}
          <div className="absolute inset-x-0 top-6 bottom-6 md:bottom-28 pointer-events-none">
            <div className="absolute inset-[12%] rounded-full bg-[#ffffff]/25 blur-3xl" />
            <Suspense fallback={null}>
              <VoiceOrb className="absolute inset-0" scale={0.8} active colorA="#ffffff" colorB="#635bff" interactive={false} />
            </Suspense>
          </div>
          <div className="relative h-full flex flex-col justify-between p-6 sm:p-8">
            <div className="flex items-center gap-2.5">
              <LyraLogo />
              <span className="text-base font-bold uppercase tracking-[0.22em] text-[#0a2540]" style={{ fontFamily: 'var(--font-display)' }}>Lyra</span>
            </div>
            <div className="hidden md:block space-y-2">
              {['Tune your take', 'Sing it as a legend', 'Keep every song'].map((t, i) => (
                <div key={t} className="login-chip" style={{ animationDelay: `${250 + i * 140}ms` }}>
                  <span className="w-5 h-5 rounded-full grid place-items-center bg-[#ffffff] text-[#635bff]"><Check className="w-3 h-3" strokeWidth={3} /></span>
                  {t}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Sign-in */}
        <div className="p-8 sm:p-10 flex flex-col justify-center gap-6 bg-[#ffffff]/85 backdrop-blur-xl">
          <div>
            <div className="eyebrow text-[#635bff]">Welcome</div>
            <h2 id="login-title" className="mt-2 text-3xl font-bold text-white tracking-tight" style={{ fontFamily: 'var(--font-display)' }}>
              Log in to Lyra
            </h2>
            <p className="mt-2 text-sm text-white/55">Sign in with your Google account to open the studio and keep your songs.</p>
          </div>

          <ul className="space-y-2.5 text-sm text-white/70">
            <li className="flex items-center gap-3"><span className="w-8 h-8 rounded-full grid place-items-center bg-[#635bff]/10"><Music2 className="w-4 h-4 text-[#635bff]" /></span> All your songs in My Songs</li>
            <li className="flex items-center gap-3"><span className="w-8 h-8 rounded-full grid place-items-center bg-[#00a99a]/10"><Cloud className="w-4 h-4 text-[#00a99a]" /></span> Stored in Cloudflare, on any device</li>
            <li className="flex items-center gap-3"><span className="w-8 h-8 rounded-full grid place-items-center bg-[#e5468f]/10"><ShieldCheck className="w-4 h-4 text-[#e5468f]" /></span> We only see your name, email and photo</li>
          </ul>

          {auth.enabled ? (
            <div className="flex flex-col items-center gap-2">
              <button
                type="button"
                onClick={auth.signIn}
                disabled={auth.signingIn}
                className="google-btn w-full h-12 rounded-full font-semibold text-sm flex items-center justify-center gap-3 cursor-pointer disabled:opacity-60 disabled:cursor-wait"
              >
                <GoogleLogo />
                {auth.signingIn ? 'Signing in…' : 'Continue with Google'}
              </button>
              {auth.error ? <p className="text-xs text-rose-600 text-center">{auth.error}</p> : null}
            </div>
          ) : (
            <p className="text-sm text-amber-700 rounded-2xl border border-amber-300/60 bg-amber-50 p-3">
              Google sign-in isn't set up on this server yet. Add the Firebase and Cloudflare D1 settings to backend/.env.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
