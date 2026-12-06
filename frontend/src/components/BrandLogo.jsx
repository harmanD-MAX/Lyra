import React, { useId } from 'react';

/**
 * ReCover brand mark: a gradient tile with a looping "re" arrow wrapped around a sound wave,
 * i.e. a song sung again. The arrow turns once when its group is hovered.
 */
export function BrandMark({ size = 32, className = '' }) {
  const id = useId().replace(/:/g, '');
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" className={`flex-shrink-0 ${className}`} aria-hidden="true">
      <defs>
        <linearGradient id={`rc-${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#635bff" />
          <stop offset="0.55" stopColor="#e5468f" />
          <stop offset="1" stopColor="#ff8a4c" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#rc-${id})`} />
      <g className="brand-loop" style={{ transformOrigin: '16px 16px' }}>
        <path d="M22.1 8.7 A9.5 9.5 0 1 1 12.75 7.07" fill="none" stroke="#ffffff" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M15.7 6.1 L13.5 9.4 L11.9 4.8 Z" fill="#ffffff" stroke="#ffffff" strokeWidth="1" strokeLinejoin="round" />
      </g>
      <rect x="11.6" y="13.5" width="2.2" height="5" rx="1.1" fill="#ffffff" />
      <rect x="14.9" y="11.4" width="2.2" height="9.2" rx="1.1" fill="#ffffff" />
      <rect x="18.2" y="13" width="2.2" height="6" rx="1.1" fill="#ffffff" />
    </svg>
  );
}

/** "ReCover" word mark: "Re" in the brand gradient, "Cover" in ink. */
export function BrandName({ className = '' }) {
  return (
    <span className={`font-bold tracking-[-0.02em] ${className}`} style={{ fontFamily: 'var(--font-display)' }}>
      <span className="bg-gradient-to-r from-[#4f46e5] to-[#db2777] bg-clip-text text-transparent">Re</span>
      <span className="text-[#0a2540]">Cover</span>
    </span>
  );
}

export default function BrandLogo({ size = 32, className = '', nameClass = 'text-xl' }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <BrandMark size={size} />
      <BrandName className={nameClass} />
    </span>
  );
}
