// Remember the language of the last learning page someone read (English or Spanish), so the missions,
// sign-in and event pages open in the same language. Only stored in this browser.
try { localStorage.setItem('range_lang', document.documentElement.lang === 'es' ? 'es' : 'en'); } catch (e) {}
