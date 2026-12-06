import React, { useEffect, useState } from 'react';
import { BrandMark, BrandName } from './BrandLogo';
import AccountMenu from './AccountMenu';

export default function Header({ currentView = 'landing', onViewChange, auth, onLogin, onOpenSongs, onSection, onPage, sitePage = '' }) {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);
  const handleNavigation = (sectionId) => {
    if (sectionId === 'pricing' && onPage) { onPage('pricing'); return; }
    if (onSection) { onSection(sectionId); return; }
    if (currentView !== 'landing') {
      if (onViewChange) onViewChange('landing');
      setTimeout(() => {
        if (sectionId) {
          const el = document.getElementById(sectionId);
          if (el) el.scrollIntoView({ behavior: 'smooth' });
        } else {
          window.scrollTo({ top: 0, behavior: 'smooth' });
        }
      }, 100);
    } else {
      if (sectionId) {
        const el = document.getElementById(sectionId);
        if (el) el.scrollIntoView({ behavior: 'smooth' });
      } else {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    }
  };

  return (
    <header className={`fixed top-0 left-0 right-0 z-50 transition-all duration-300 ${currentView !== 'landing' ? 'header-scrolled' : scrolled ? 'header-gradient' : 'bg-transparent'}`}>
      <div className="max-w-7xl mx-auto px-6 h-16 sm:h-[4.5rem] flex items-center justify-between relative">
        
        {/* Brand logo */}
        <div 
          onClick={() => handleNavigation('hero')}
          className="flex items-center gap-3 cursor-pointer select-none group"
        >
          <BrandMark size={34} />
          <BrandName className="text-[1.35rem]" />
        </div>

        {/* Center Nav Links */}
        <nav className="hidden lg:flex items-center gap-1 text-sm font-semibold text-white absolute left-1/2 -translate-x-1/2 isolate">
          {[
            ['guide', 'How to use'],
            ['benchmarks', 'Benchmarks'],
            ['myvoice', 'Vocal Take'],
            ['reels', 'Reels'],
            ['models', 'Voices'],
            ['faq', 'FAQ'],
            ['pricing', 'Pricing'],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => handleNavigation(id)}
              className={`nav-link cursor-pointer ${id === 'pricing' && sitePage === 'pricing' ? 'nav-active' : ''}`}
            >
              {label}
            </button>
          ))}
        </nav>

        {/* Right Action */}
        <div className="flex items-center gap-3">
          {auth?.user ? (
            <AccountMenu user={auth.user} onSignOut={auth.signOut} onOpenSongs={onOpenSongs} />
          ) : auth && !auth.loading ? (
            <button type="button" onClick={onLogin} className="btn btn-secondary">
              Log in
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => onViewChange && onViewChange('studio')}
            className="btn btn-primary"
          >
            Open Studio
          </button>
        </div>

      </div>
    </header>
  );
}
