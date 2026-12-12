// Paste into the DevTools console on any busuu.com page while logged in.
// Exports your Busuu vocabulary list (the Review > Vocabulary tab) as
// busuu_vocab_<lang>.json, with translations resolved to plain text.
(async () => {
  const LANG = 'ja', IFACE = 'en';
  const r = await fetch(`https://api.busuu.com/vocabulary/all/${LANG}?translations=${LANG},${IFACE}`,
                        { credentials: 'include' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const { data } = await r.json();
  const tm = data.translation_map || {};
  const t = (key) => tm[key] || {};

  const out = data.vocabulary.map((v) => {
    const e = data.entity_map[v.entity_id] || {};
    const phrase = t(e.phrase), example = t(e.keyphrase);
    return {
      id: v.entity_id,
      strength: v.strength,          // 0-1 weak, 2-3 medium, 4 strong (as shown on the site)
      saved: v.saved,                // "favourite"
      phrase: phrase[LANG]?.value ?? '',          // e.g. "ようふくや / 洋服屋 / youfukuya"
      phrase_kanji: phrase[LANG]?.phonetic ?? '',
      en: phrase[IFACE]?.value ?? '',
      audio: phrase[LANG]?.audio ?? '',
      image: e.image_urls?.S ?? e.image ?? '',
      example_kana: example[LANG]?.value ?? '',
      example_kanji: example[LANG]?.phonetic ?? '', // Busuu stores the kanji form in "phonetic"
      example_en: example[IFACE]?.value ?? '',
      example_audio: example[LANG]?.audio ?? '',
    };
  });

  const a = Object.assign(document.createElement('a'), {
    href: URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' })),
    download: `busuu_vocab_${LANG}.json`,
  });
  a.click();
  console.log(`Exported ${out.length} words`);
})();
