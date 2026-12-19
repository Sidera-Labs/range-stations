// Background "code rain" used on every range page. Stops for people who prefer reduced motion.
// Also remembers the page language (English/Spanish) so the missions and sign-in pages match (this browser only).
try { localStorage.setItem('range_lang', document.documentElement.lang === 'es' ? 'es' : 'en'); } catch (e) {}
(() => {
  const cv = document.getElementById('rain'); if (!cv) return;
  const cx = cv.getContext('2d'); let cols = [], fs = 16;
  function size() { cv.width = innerWidth; cv.height = innerHeight; cols = Array(Math.ceil(cv.width / fs)).fill(0).map(() => Math.random() * cv.height / fs | 0); }
  function rain() {
    cx.fillStyle = 'rgba(4,7,13,.12)'; cx.fillRect(0, 0, cv.width, cv.height); cx.font = fs + 'px monospace';
    cols.forEach((y, i) => { cx.fillStyle = i % 7 ? '#1fb86a' : '#2ef2ff'; cx.fillText('0123456789ABCDEF'[Math.random() * 16 | 0], i * fs, y * fs); cols[i] = y * fs > cv.height && Math.random() > .97 ? 0 : y + 1; });
  }
  size(); addEventListener('resize', size);
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) setInterval(rain, 70);
})();
