const { chromium } = require('playwright');
const F = require('./fmt.js');
const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
const snap = require('/home/user/clash_royale_meta_tracker/site/dist/data/snapshot.json');
const BASE = 'http://127.0.0.1:4321';
const T = snap.thresholds; const problems = []; const notes = [];
const eq = (where, got, exp) => { if (F.norm(got) !== exp) problems.push(`${where}: site «${F.norm(got)}» ≠ attendu «${exp}»`); };
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage(); await page.route(/clashroyale/, (r) => r.abort());
  await page.goto(BASE + '/'); await page.waitForTimeout(100);
  const s1 = await page.evaluate(() => ({
    lists: [...document.querySelectorAll('section[aria-labelledby^="signaux-"]')].map((s) => ({ h: s.querySelector('h3').innerText, items: [...s.querySelectorAll('ul.signals li')].map((li) => ({ name: li.querySelector('.card a').innerText, badge: !!li.querySelector('.badge'), lines: [...li.querySelectorAll('div.small')].map((d) => d.innerText), colors: [...new Set([...li.querySelectorAll('*')].map((e) => getComputedStyle(e).color))], bg: getComputedStyle(li).backgroundColor })), more: [...s.querySelectorAll('p.small a')].map((a) => a.innerText), empty: s.querySelector(':scope > p:not(.small)')?.innerText ?? null })),
    tops: [...document.querySelectorAll('[data-top-cards] [data-segment]')].map((d) => ({ seg: d.dataset.segment, hidden: d.hidden, ref: d.querySelector('p.small').innerText, head: [...d.querySelectorAll('thead th')].map((t) => t.innerText), rows: [...d.querySelectorAll('tbody tr')].map((tr) => [...tr.children].map((td) => ({ main: [...td.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim() || (td.querySelector('a')?.textContent ?? ''), detail: td.querySelector('.detail')?.textContent ?? '', note: td.querySelector('.note')?.textContent ?? '', color: getComputedStyle(td).color }))) })),
    h2: [...document.querySelectorAll('h2')].map((h) => h.innerText),
  }));
  const names = Object.fromEntries(Object.entries(snap.cards).map(([id, c]) => [c.name, Number(id)]));
  for (const type of ['RISING', 'FALLING', 'ANOMALY']) {
    const L = s1.lists.find((l) => l.h.includes(type));
    const all = snap.signals.filter((s) => s.type === type).sort((a, b) => Math.abs(b.z) - Math.abs(a.z));
    const exp = all.slice(0, T.SITE_SIGNALS_MAX);
    if (L.items.length !== exp.length) problems.push(`${type}: ${L.items.length} lignes ≠ ${exp.length}`);
    L.items.forEach((it, i) => { const s = exp[i]; const where = `S1 ${type} #${i + 1}`;
      if (names[it.name] !== s.card_id) problems.push(`${where}: carte ${it.name} ≠ ${snap.cards[s.card_id].name} (ordre |z|)`);
      eq(where + ' ligne 1', it.lines[0], `Top ${s.segment} · ${s.window} j · ${F.pct(s.u0)} → ${F.pct(s.u1)} · ${F.pts(s.delta)} · n = ${F.int(s.a1)} / ${F.int(s.n1)}`);
      const hid = s.games_wr == null || s.games_wr < T.WINRATE_MIN_GAMES;
      const l2 = F.norm(it.lines[1]);
      if (hid) { if (!/^Écart à la référence : — .*winrate brut : —/.test(l2)) problems.push(`${where}: contexte attendu vide, lu «${l2}»`); }
      else { const e = `Écart à la référence : ${F.pts(s.wr_rel)} ${F.ptsci(s.wr_rel_ci)}`; const r = `winrate brut : ${F.pct(s.winrate)} ${F.ci(s.winrate_ci)}`; if (!l2.startsWith(e) || !l2.includes(r) || l2.indexOf('Écart') > l2.indexOf('winrate brut')) problems.push(`${where}: «${l2}» ≠ «${e} … ${r}»`); }
      if (it.badge !== !!s.top100_lead) problems.push(`${where}: badge ${it.badge} ≠ top100_lead ${s.top100_lead}`);
      notes.push(`${where}: ${it.name}${it.badge ? ' [Top 100 d\'abord]' : ''} | ${F.norm(it.lines[0])} | ${l2} | z=${s.z} | couleurs=${it.colors} fond=${it.bg}`);
    });
    notes.push(`S1 ${type}: titre «${F.norm(L.h)}», liens «${L.more.join(' ; ')}», total snapshot ${all.length}`);
  }
  for (const tp of s1.tops) {
    const W = snap.segments[tp.seg].windows[String(T.SITE_DEFAULT_WINDOW)];
    const exp = [...W.cards].sort((a, b) => b.usage - a.usage || snap.cards[a.card_id].name.localeCompare(snap.cards[b.card_id].name)).slice(0, T.SITE_TOP_CARDS);
    if (tp.rows.length !== exp.length) problems.push(`top ${tp.seg}: ${tp.rows.length} lignes`);
    tp.rows.forEach((r, i) => { const c = exp[i]; const where = `S1 top ${tp.seg} #${i + 1} ${r[0].main}`;
      if (names[r[0].main] !== c.card_id) problems.push(`${where}: attendu ${snap.cards[c.card_id].name}`);
      const hid = c.games_wr < T.WINRATE_MIN_GAMES;
      eq(where + ' usage', r[1].main + ' ' + r[1].detail, `${F.pct(c.usage)} ${F.ci(c.usage_ci)}`);
      eq(where + ' écart', r[2].main + ' ' + r[2].detail, hid ? `— n = ${F.int(c.games_wr)}` : `${F.pts(c.wr_rel)} ${F.ptsci(c.wr_rel_ci)}`);
      eq(where + ' winrate', r[3].main + ' ' + r[3].detail, hid ? `— n = ${F.int(c.games_wr)}` : `${F.pct(c.winrate)} ${F.ci(c.winrate_ci)}`);
      if (!hid && (c.ref_stratified === false) !== /référence globale/.test(r[2].note)) problems.push(`${where}: mention «référence globale» = «${r[2].note}» alors que ref_stratified=${c.ref_stratified}`);
      if (!hid && (c.games_wr < T.WINRATE_CONFIDENT_GAMES) !== /faible confiance/.test(r[2].note)) problems.push(`${where}: faible confiance «${r[2].note}» games=${c.games_wr}`);
    });
    eq(`S1 réf ${tp.seg}`, tp.ref, `Référence du segment : ${F.pct(W.reference.ref_wr)} ${F.ci(W.reference.ref_wr_ci)} (n = ${F.int(W.reference.ref_wr_n)}) · ${F.pct(W.totals.unranked_share)} des decks face à un adversaire hors segment`);
    notes.push(`S1 top ${tp.seg} hidden=${tp.hidden} colonnes=${tp.head.join(' | ')} réf=${F.norm(tp.ref)}`);
  }
  // sélecteur de segment S1 + URL
  await page.selectOption('[data-segment-select]', '100'); await page.waitForTimeout(50);
  const u1 = page.url(); const vis1 = await page.evaluate(() => [...document.querySelectorAll('[data-top-cards] [data-segment]')].filter((d) => !d.hidden).map((d) => d.dataset.segment));
  await page.reload(); await page.waitForTimeout(100);
  const vis2 = await page.evaluate(() => [[...document.querySelectorAll('[data-top-cards] [data-segment]')].filter((d) => !d.hidden).map((d) => d.dataset.segment), document.querySelector('[data-segment-select]').value]);
  notes.push(`S1 sélecteur → ${u1} visible=${vis1} ; après rechargement visible=${vis2[0]} select=${vis2[1]}`);
  await page.goto(BASE + '/?segment=9999'); await page.waitForTimeout(80);
  notes.push('S1 ?segment=9999 → ' + await page.evaluate(() => [...document.querySelectorAll('[data-top-cards] [data-segment]')].filter((d) => !d.hidden).map((d) => d.dataset.segment) + ' select=' + document.querySelector('[data-segment-select]').value));
  // audit flèches / couleurs / mots de tendance sur toutes les pages (collect + j0)
  const arrowRe = /[▲▼◆↑↓↗↘⬆⬇△▽→←↕]/g; const wordRe = /\b(monte|chute|hausse|baisse|grimpe|recule|progresse|en hausse|en baisse)\b/gi;
  for (const [label, base, pages] of [['collect', BASE, ['/', '/cartes', '/cartes?segment=100&window=1', '/cartes/26000021', '/cartes/26000000', '/cartes/26000000/saison/2026-10', '/methode', '/mentions']], ['j0', 'http://127.0.0.1:4322', ['/', '/cartes', '/cartes/26000021', '/methode', '/mentions']]]) for (const p of pages) {
    await page.goto(base + p); await page.waitForTimeout(150);
    const a = await page.evaluate(([aSrc, wSrc]) => {
      const aRe = new RegExp(aSrc, 'g'), wRe = new RegExp(wSrc, 'gi'); const hits = []; const pseudo = new Set(); const colors = {};
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n; (n = walker.nextNode());) { const t = n.textContent; const el = n.parentElement; if (!t.trim() || el.closest('script,style')) continue;
        const cs = getComputedStyle(el); const key = cs.color; colors[key] = colors[key] || new Set(); colors[key].add(el.closest('[class]')?.className?.baseVal ?? el.closest('[class]')?.className ?? el.tagName);
        for (const m of [...t.matchAll(aRe), ...t.matchAll(wRe)]) hits.push(m[0] + ' @ ' + (el.closest('ul.signals, section[aria-labelledby^="signaux-"], section[aria-labelledby=historique]') ? 'bloc signaux' : el.closest('td:last-child') && el.closest('[data-card-table]') ? 'colonne Signal du jour' : el.closest('main') ? `HORS SIGNAL <${el.tagName.toLowerCase()}> «${t.trim().slice(0, 60)}»` : 'hors main')); }
      for (const el of document.querySelectorAll('*')) for (const ps of ['::before', '::after']) { const c = getComputedStyle(el, ps).content; if (c && c !== 'none' && c !== 'normal') pseudo.add(`${el.tagName.toLowerCase()}${ps} ${c}`); }
      const bgs = new Set([...document.querySelectorAll('main *')].map((e) => getComputedStyle(e).backgroundColor).filter((c) => c !== 'rgba(0, 0, 0, 0)'));
      return { hits: [...new Set(hits)], pseudo: [...pseudo], colors: Object.fromEntries(Object.entries(colors).map(([k, v]) => [k, [...v].slice(0, 6)])), bgs: [...bgs] };
    }, [arrowRe.source, wordRe.source]);
    notes.push(`AUDIT ${label} ${p}: ${JSON.stringify(a)}`);
  }
  // S4 : seuils
  await page.goto(BASE + '/methode');
  const th = await page.evaluate(() => [...document.querySelectorAll('td[data-threshold]')].map((td) => [td.dataset.threshold, td.innerText]));
  const show = (v) => (v !== null && typeof v === 'object') ? JSON.stringify(v) : String(v);
  const keys = Object.keys(T); let okT = 0;
  for (const k of keys) { const row = th.find((x) => x[0] === k); if (!row) problems.push('S4 seuil absent ' + k); else if (row[1] !== show(T[k])) problems.push(`S4 ${k}: site «${row[1]}» ≠ snapshot «${show(T[k])}»`); else okT++; }
  for (const [k] of th) if (!(k in T)) problems.push('S4 seuil en trop ' + k);
  notes.push(`S4: ${okT}/${keys.length} seuils identiques au snapshot ; ${th.length} lignes affichées`);
  notes.push('S4 texte: ' + await page.evaluate(() => [...document.querySelectorAll('main h2')].map((h) => h.innerText).join(' | ')));
  notes.push('S4 prose seuils: ' + F.norm(await page.evaluate(() => [...document.querySelectorAll('main li, main p')].map((e) => e.innerText).filter((t) => /MIN|CAP|Z|REF_/.test(t)).join(' // '))).slice(0, 2500));
  notes.push('S4 facts: ' + F.norm(await page.evaluate(() => document.querySelector('dl.facts').innerText)));
  console.log(JSON.stringify({ problems, notes }, null, 1));
  await browser.close();
})();
