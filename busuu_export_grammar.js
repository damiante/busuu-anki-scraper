// Paste into the DevTools console on any busuu.com page while logged in.
// Uses your existing session cookies (no token handling) and downloads raw JSON.
(async () => {
  const LANG = 'ja';          // learning language
  const IFACE = 'en';         // translation language
  const url = `https://api.busuu.com/api/v2/component/grammar_review_${LANG}` +
              `?language=${LANG}&translations=${IFACE}&depth=3`;
  const r = await fetch(url, { credentials: 'include' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const blob = new Blob([await r.text()], { type: 'application/json' });
  const a = Object.assign(document.createElement('a'), {
    href: URL.createObjectURL(blob),
    download: `busuu_grammar_${LANG}.json`,
  });
  a.click();
  console.log('Downloaded', a.download);
})();
