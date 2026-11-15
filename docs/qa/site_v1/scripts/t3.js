const { chromium } = require('playwright');
const F = require('./fmt.js');
const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
const snap = require('/home/user/clash_royale_meta_tracker/site/dist/data/snapshot.json');
const BASE = 'http://127.0.0.1:4321';
const KEYS = ['card', 'usage', 'delta', 'wr_rel', 'winrate', 'games_wr', 'appearances', 'mirror_rate', 'evo_share', 'hero_share', 'signal'];
const nameToId = Object.fromEntries(Object.entries(snap.cards).map(([id, c]) => [c.name, Number(id)]));
const grab = (page) => page.evaluate(() => ({
  url: location.pathname + location.search,
  seg: document.querySelector('[data-control=segment]').value, win: document.querySelector('[data-control=window]').value,
  caption: document.querySelector('[data-caption]').innerText,
  facts: Object.fromEntries([...document.querySelectorAll('[data-fact]')].map((d) => [d.dataset.fact, d.innerText])),
  aria: [...document.querySelectorAll('th[data-sort-key]')].map((th) => th.dataset.sortKey + ':' + th.getAttribute('aria-sort')).filter((s) => !s.endsWith('none')),
  headers: [...document.querySelectorAll('th[data-sort-key]')].map((th) => th.innerText.trim()),
  rows: [...document.querySelectorAll('[data-card-table] tbody tr')].map((tr) => [...tr.children].map((td) => ({ main: [...td.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim() || (td.querySelector('a')?.textContent ?? ''), detail: td.querySelector('.detail')?.textContent ?? '', note: td.querySelector('.note')?.textContent ?? '', color: getComputedStyle(td).color, bg: getComputedStyle(td).backgroundColor }))),
}));
const problems = []; const notes = [];
function expectCells(view, rows) {
  const W = snap.segments[view.seg].windows[view.win];
  const byId = Object.fromEntries(W.cards.map((c) => [c.card_id, c]));
  if (rows.length !== W.cards.filter((c) => c.appearances > 0).length) problems.push(`${view.seg}/${view.win}: ${rows.length} lignes ≠ ${W.cards.filter((c) => c.appearances > 0).length}`);
  let checked = 0;
  for (const r of rows) {
    const c = byId[nameToId[r[0].main]]; if (!c) { problems.push('carte inconnue ' + r[0].main); continue; }
    const hid = c.display.winrate === 'hidden';
    const exp = [
      null,
      c.display.usage === 'shown' ? [F.pct(c.usage), F.ci(c.usage_ci)] : ['—', ''],
      [F.pts(c.delta), ''],
      hid ? ['—', 'n = ' + F.int(c.games_wr)] : [F.pts(c.wr_rel), F.ptsci(c.wr_rel_ci)],
      hid ? ['—', 'n = ' + F.int(c.games_wr)] : [F.pct(c.winrate), F.ci(c.winrate_ci)],
      [F.int(c.games_wr), ''], [F.int(c.appearances), ''], [F.pct(c.mirror_rate), ''], [F.pct(c.evo_share), ''], [F.pct(c.hero_share), ''],
    ];
    for (let i = 1; i < exp.length; i++) {
      checked++;
      if (F.norm(r[i].main) !== exp[i][0] || F.norm(r[i].detail) !== exp[i][1]) problems.push(`${view.seg}/${view.win} ${r[0].main} col ${KEYS[i]}: site «${F.norm(r[i].main)} ${F.norm(r[i].detail)}» ≠ snapshot «${exp[i].join(' ')}»`);
    }
    // marques M38
    const lc = c.display.winrate === 'low_confidence';
    if (lc !== /faible confiance/.test(r[3].note)) problems.push(`${view.seg}/${view.win} ${r[0].main}: marque faible confiance écart = «${r[3].note}», display=${c.display.winrate}`);
    if (lc !== /faible confiance/.test(r[4].note)) problems.push(`${view.seg}/${view.win} ${r[0].main}: marque faible confiance brut`);
    if (!hid && (c.ref_stratified === false) !== /référence globale/.test(r[3].note)) problems.push(`${view.seg}/${view.win} ${r[0].main}: mention référence globale = «${r[3].note}» ref_stratified=${c.ref_stratified}`);
    if (c.display.usage !== 'shown' && !/volume insuffisant \(n = /.test(r[1].note)) problems.push(`${view.seg}/${view.win} ${r[0].main}: usage insuffisant sans mention`);
    // seuils indépendants (M38) relus sur les effectifs
    const T = snap.thresholds;
    if ((c.games_wr < T.WINRATE_MIN_GAMES) !== (r[4].main === '—')) problems.push(`${view.seg}/${view.win} ${r[0].main}: games_wr=${c.games_wr} mais winrate «${r[4].main}»`);
    if ((c.games_wr < T.WINRATE_MIN_GAMES) !== (r[3].main === '—')) problems.push(`${view.seg}/${view.win} ${r[0].main}: games_wr=${c.games_wr} mais écart «${r[3].main}»`);
    if ((c.games_wr >= T.WINRATE_MIN_GAMES && c.games_wr < T.WINRATE_CONFIDENT_GAMES) !== /faible confiance/.test(r[3].note)) problems.push(`${view.seg}/${view.win} ${r[0].main}: games_wr=${c.games_wr} note «${r[3].note}»`);
    if ((W.totals.decks < T.USAGE_MIN_DECKS) !== (r[1].main === '—')) problems.push(`${view.seg}/${view.win} ${r[0].main}: decks=${W.totals.decks} usage «${r[1].main}»`);
    const cols = new Set(r.map((x) => x.color)); for (const col of cols) if (!['rgb(27, 31, 36)', 'rgb(74, 83, 97)'].includes(col)) problems.push(`couleur inattendue ${col}`);
  }
  return checked;
}
function checkSort(view, key, order, rows) {
  const W = snap.segments[view.seg].windows[view.win];
  const byId = Object.fromEntries(W.cards.map((c) => [c.card_id, c]));
  const idx = KEYS.indexOf(key);
  const isEmpty = (r) => idx !== 0 && (r[idx].main === '' || r[idx].main === '—');
  const flags = rows.map(isEmpty);
  const firstEmpty = flags.indexOf(true);
  if (firstEmpty >= 0 && flags.slice(firstEmpty).includes(false)) problems.push(`TRI ${view.seg}/${view.win} ${key} ${order}: valeur vide avant une valeur pleine (${rows.map((r) => r[idx].main).join(' | ')})`);
  const vals = rows.filter((r) => !isEmpty(r)).map((r) => {
    const c = byId[nameToId[r[0].main]];
    if (key === 'card') return r[0].main;
    if (key === 'signal') { const zs = snap.signals.filter((s) => s.card_id === c.card_id && String(s.segment) === view.seg).map((s) => Math.abs(s.z ?? 0)); return zs; }
    return c[key];
  });
  if (key === 'signal') return; // vérifié à part
  for (let i = 1; i < vals.length; i++) {
    const cmp = key === 'card' ? vals[i - 1].localeCompare(vals[i], 'en') : vals[i - 1] - vals[i];
    if (order === 'asc' ? cmp > 0 : cmp < 0) { problems.push(`TRI ${view.seg}/${view.win} ${key} ${order}: ${vals[i - 1]} puis ${vals[i]}`); break; }
  }
}
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.route(/clashroyale/, (r) => r.abort());
  const errors = []; page.on('console', (m) => { if (m.type() === 'error' && !/ERR_FAILED/.test(m.text())) errors.push(m.text()); }); page.on('pageerror', (e) => errors.push('PAGEERROR ' + e.message));
  await page.goto(BASE + '/cartes'); await page.waitForTimeout(200);
  let g = await grab(page);
  notes.push('défaut: ' + JSON.stringify({ url: g.url, seg: g.seg, win: g.win, aria: g.aria, caption: g.caption, facts: g.facts, headers: g.headers }));
  let cells = 0, sorts = 0;
  for (const seg of ['100', '500', '1000']) for (const win of snap.windows) {
    await page.selectOption('[data-control=segment]', seg); await page.selectOption('[data-control=window]', win); await page.waitForTimeout(30);
    g = await grab(page);
    const view = { seg, win };
    const u = new URL(BASE + g.url);
    const expSeg = seg === '1000' ? null : seg, expWin = win === '7' ? null : win;
    if (u.searchParams.get('segment') !== expSeg || u.searchParams.get('window') !== expWin) problems.push(`URL ${g.url} pour ${seg}/${win}`);
    cells += expectCells(view, g.rows);
    // en-tête
    const W = snap.segments[seg].windows[win];
    const expRef = W.reference.display === 'hidden' ? null : `${F.pct(W.reference.ref_wr)} ${F.ci(W.reference.ref_wr_ci)} (n = ${F.int(W.reference.ref_wr_n)}${W.reference.display === 'low_confidence' ? ', faible confiance' : ''})`;
    if (F.norm(g.facts.decks) !== F.int(W.totals.decks)) problems.push(`decks en-tête ${seg}/${win}: ${g.facts.decks}`);
    if (expRef && F.norm(g.facts.reference) !== expRef) problems.push(`référence en-tête ${seg}/${win}: «${F.norm(g.facts.reference)}» ≠ «${expRef}»`);
    if (!F.norm(g.facts.unranked).startsWith(F.pct(W.totals.unranked_share))) problems.push(`unranked ${seg}/${win}: ${g.facts.unranked}`);
    notes.push(`en-tête ${seg}/${win}: decks=${F.norm(g.facts.decks)} | ${F.norm(g.facts.status)} | réf ${F.norm(g.facts.reference)} | ${F.norm(g.facts.unranked)}`);
    if (['100/1', '100/7', '1000/7', '500/season', '1000/1'].includes(`${seg}/${win}`)) {
      for (const key of KEYS) for (const click of [1, 2]) {
        await page.click(`th[data-sort-key=${key}] button`); await page.waitForTimeout(20);
        const s = await grab(page);
        const su = new URL(BASE + s.url);
        const order = s.aria[0]?.split(':')[1] === 'ascending' ? 'asc' : 'desc';
        if (s.aria.length !== 1 || !s.aria[0].startsWith(key + ':')) problems.push(`aria-sort ${key}: ${s.aria}`);
        const isDefault = key === 'usage' && order === 'desc';
        if (!isDefault && (su.searchParams.get('sort') !== key || su.searchParams.get('order') !== order)) problems.push(`URL tri ${s.url} attendu ${key}/${order}`);
        checkSort(view, key, order, s.rows); sorts++;
        // rejouabilité : recharger l'URL dans une nouvelle page
        if (click === 2 && ['wr_rel', 'card', 'signal', 'delta'].includes(key)) {
          const p2 = await ctx.newPage(); await p2.route(/clashroyale/, (r) => r.abort());
          await p2.goto(BASE + s.url); await p2.waitForTimeout(150);
          const s2 = await grab(p2);
          if (JSON.stringify(s2.rows.map((r) => r.map((c) => c.main + c.detail + c.note))) !== JSON.stringify(s.rows.map((r) => r.map((c) => c.main + c.detail + c.note))) || s2.url !== s.url || s2.seg !== s.seg || s2.win !== s.win || String(s2.aria) !== String(s.aria) || JSON.stringify(s2.facts) !== JSON.stringify(s.facts) || s2.caption !== s.caption) problems.push(`REJEU différent pour ${s.url}`);
          await p2.close();
        }
      }
      if (`${seg}/${win}` === '100/7') { await page.click('th[data-sort-key=wr_rel] button'); await page.click('th[data-sort-key=wr_rel] button'); await page.waitForTimeout(30); await page.screenshot({ path: OUT + 's2_tri_wr_rel_asc_top100_7j_bureau.png', fullPage: true }); const s = await grab(page); notes.push('tri wr_rel asc 100/7 → ' + s.url + ' : ' + s.rows.map((r) => F.norm(r[3].main)).join(' | ')); }
    }
  }
  notes.push(`cellules numériques comparées au snapshot: ${cells}; tris contrôlés: ${sorts}`);
  // URL directes
  for (const q of ['?segment=100&window=7', '?segment=100&window=7&sort=usage&order=desc', '?sort=wr_rel', '?sort=wr_rel&order=asc', '?segment=42&window=99&sort=foo&order=up', '?signal=RISING', '?segment=500&signal=FALLING', '?segment=100&signal=ANOMALY', '?signal=rising', '?window=season&sort=delta']) {
    await page.goto(BASE + '/cartes' + q); await page.waitForTimeout(200);
    const s = await grab(page);
    const filt = await page.evaluate(() => { const f = document.querySelector('[data-signal-filter]'); return f.hidden ? null : f.innerText; });
    const empty = await page.evaluate(() => !document.querySelector('[data-empty]').hidden);
    notes.push(`URL ${q} → url=${s.url} seg=${s.seg} win=${s.win} tri=${s.aria} lignes=${s.rows.length} filtre=${filt} vide=${empty} 1re=${s.rows[0]?.[0].main}`);
  }
  // S1 : listes complètes vs S2 filtrée
  await page.goto(BASE + '/'); await page.waitForTimeout(100);
  const links = await page.evaluate(() => [...document.querySelectorAll('a[href*="signal="]')].map((a) => [a.getAttribute('href'), a.innerText]));
  for (const [href, text] of links) {
    await page.goto(BASE + href); await page.waitForTimeout(200);
    const filt = await page.evaluate(() => document.querySelector('[data-signal-filter]').innerText);
    const n = (await grab(page)).rows.length;
    notes.push(`S1 lien «${text}» ${href} → S2 ${n} ligne(s) ; ${filt}`);
  }
  console.log(JSON.stringify({ problems, notes, errors }, null, 1));
  await browser.close();
})();
