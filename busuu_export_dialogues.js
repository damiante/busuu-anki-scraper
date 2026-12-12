// Paste into the DevTools console on any busuu.com page while logged in.
// Exports the dialogues from lessons you have COMPLETED, with lesson titles,
// as a compact JSON file (busuu_dialogues_<lang>.json).
(async () => {
  const LANG = 'ja', IFACE = 'en';
  const API = 'https://api.busuu.com';
  const get = async (path) => {
    const r = await fetch(API + path, { credentials: 'include' });
    if (!r.ok) throw new Error(`${r.status} ${path}`);
    return r.json();
  };

  // 1. Completed dialogue activities from your progress.
  const prog = await get(`/api/v2/progress/${LANG}`);
  const ids = Object.entries(prog.progress[LANG] || {})
    .filter(([, v]) => v.component_type === 'dialogue' && v.status === 1)
    .map(([k]) => k);

  // 2. Course structure for level / lesson / unit titles (same call the Learn page makes).
  const pack = (await get(`/api/course-pack/course_pack_${LANG}_complete` +
    `?translations=${LANG},${IFACE}&interface_language=${IFACE}&lang1=${LANG}&content_version=3.0`)).data;
  const ptm = pack.translation_map || {};
  const tr = (k) => ptm[k]?.[IFACE]?.value ?? '';
  const where = {};
  const walk = (o, ctx) => {
    if (Array.isArray(o)) return o.forEach((x) => walk(x, ctx));
    if (!o || typeof o !== 'object') return;
    if (o.class === 'pack_level') ctx = { ...ctx, level: o.id.replace(/^pack_level_\w+?_/, '').toUpperCase() };
    if (o.class === 'objective') ctx = { ...ctx, lesson: tr(o.content?.title) };
    if (o.class === 'unit') ctx = { ...ctx, unit: tr(o.content?.title) };
    if (o.class === 'activity' && o.id) where[o.id] = ctx;
    for (const k in o) if (k !== 'content') walk(o[k], ctx);
  };
  walk(pack.course_pack ?? pack, {});

  // 3. Each dialogue, resolved to plain text.
  const out = [];
  for (const id of ids) {
    const j = await get(`/api/v2/component/${id}?language=${LANG}&translations=${IFACE},${LANG}&depth=3`);
    const tm = j.translation_map || {};
    const d = (j.structure || []).find((e) => e.type === 'dialogue');
    if (!d) continue;
    const chars = Object.fromEntries(Object.entries(d.content.characters || {}).map(
      ([cid, c]) => [cid, tm[c.name]?.[IFACE]?.value ?? c.name?.[IFACE]?.value ?? c.role ?? '']));
    out.push({
      id,
      ...(where[id] || {}),
      intro: tm[d.content.intro]?.[IFACE]?.value ?? '',
      lines: d.content.script.map((s) => {
        const l = tm[s.line] || {};
        return {
          speaker: chars[s.character_id] ?? '',
          kana: l[LANG]?.value ?? '',
          kanji: l[LANG]?.phonetic ?? '',   // Busuu stores the kanji form in "phonetic"
          en: l[IFACE]?.value ?? '',
          audio: l[LANG]?.audio ?? '',
        };
      }),
    });
    await new Promise((r) => setTimeout(r, 200)); // be gentle
  }

  const a = Object.assign(document.createElement('a'), {
    href: URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' })),
    download: `busuu_dialogues_${LANG}.json`,
  });
  a.click();
  console.log(`Exported ${out.length} dialogues, ${out.reduce((n, d) => n + d.lines.length, 0)} lines`);
})();
