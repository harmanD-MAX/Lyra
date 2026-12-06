/**
 * Every tab bar (.seg) gets a pill that slides to the active tab (.seg-item[data-active="true"]).
 * Works for all tab bars without changing their React code: new bars and tab changes are picked
 * up by a MutationObserver, and sizes are kept right with a ResizeObserver.
 */
const bars = new Map(); // .seg element -> { pill, ro }

function place(seg) {
  const entry = bars.get(seg);
  if (!entry) return;
  const active = seg.querySelector(':scope > .seg-item[data-active="true"]');
  const { pill } = entry;
  if (!active) { pill.style.opacity = '0'; return; }
  pill.style.opacity = '1';
  pill.style.width = `${active.offsetWidth}px`;
  pill.style.transform = `translateX(${active.offsetLeft}px)`;
  pill.style.top = `${active.offsetTop}px`;
  pill.style.height = `${active.offsetHeight}px`;
  pill.style.bottom = 'auto';
  const tone = active.getAttribute('data-tone');
  if (tone) pill.setAttribute('data-tone', tone); else pill.removeAttribute('data-tone');
}

function attach(seg) {
  if (bars.has(seg)) return;
  const pill = document.createElement('span');
  pill.className = 'seg-pill';
  pill.setAttribute('aria-hidden', 'true');
  pill.style.transition = 'none';  // first placement without sliding in from the left
  seg.prepend(pill);
  const ro = new ResizeObserver(() => place(seg));
  ro.observe(seg);
  bars.set(seg, { pill, ro });
  place(seg);
  requestAnimationFrame(() => { pill.style.transition = ''; });
}

function scan() {
  document.querySelectorAll('.seg').forEach(attach);
  for (const [seg, { ro }] of bars) {
    if (!seg.isConnected) { ro.disconnect(); bars.delete(seg); } else place(seg);
  }
}

export function startSegPills() {
  if (typeof window === 'undefined' || !('MutationObserver' in window)) return;
  let queued = false;
  const mo = new MutationObserver(() => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; scan(); });
  });
  mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-active'] });
  scan();
}
