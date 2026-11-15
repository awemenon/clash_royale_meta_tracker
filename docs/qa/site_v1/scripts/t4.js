const { chromium } = require('playwright');
const F = require('./fmt.js');
const FX = '/home/user/clash_royale_meta_tracker/site/test/fixtures/collect/';
const snap = require('/home/user/clash_royale_meta_tracker/site/dist/data/snapshot.json');
const series = { '2026-11': require(FX + 'site/series-2026-11.json'), '2026-10': require(FX + 'site/series-2026-10.json') };
const BASE = 'http://127.0.0.1:4321';
const T = snap.thresholds;
const problems = []; const notes = []; const stats = { s3WindowCells: 0, s3DayCells: 0, relPoints: 0, relHiddenDays: 0, usagePoints: 0, u7Vertices: 0, u7Null: 0, charts: 0, absentRowsCompleteWindow: 0 };
const cellJs = `(td) => ({ main: [...td.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim(), detail: [...td.querySelectorAll('.detail')].map(x=>x.textContent).join(' '), note: [...td.querySelectorAll('.note')].map(x=>x.textContent).join(' '), color: getComputedStyle(td).color })`;
const eq = (where, got, exp) => { if (F.norm(got) !== exp) problems.push(`${where}: site «${F.norm(got)}» ≠ attendu «${exp}»`); };
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await page.route(/clashroyale/, (r) => r.abort());
  const errors = []; page.on('console', (m) => { if (m.type() === 'error' && !/ERR_FAILED/.test(m.text())) errors.push(m.text()); }); page.on('pageerror', (e) => errors.push('PAGEERROR ' + e.message));
  const ids = Object.keys(snap.cards).map(Number);
  for (const id of ids) for (const season of ['2026-11', '2026-10']) {
    const url = season === snap.season_id ? `/cartes/${id}` : `/cartes/${id}/saison/${season}`;
    await page.goto(BASE + url);
    const data = await page.evaluate((cellSrc) => {
      const cell = eval(cellSrc);
      const out = { h1: document.querySelector('h1').innerText, img: [...document.querySelectorAll('h1 img')].map((i) => i.alt), segs: {}, seasons: [...document.querySelectorAll('nav.seasons a')].map((a) => a.innerText + (a.getAttribute('aria-current') ? '*' : '')) };
      for (const seg of ['100', '500', '1000']) {
        const cap = document.getElementById('cap-' + seg);
        const wt = cap.closest('table');
        const dt = document.getElementById('data-' + seg)?.closest('table');
        const fig = (p) => { const f = document.getElementById(`${p}-${seg}-cap`)?.closest('figure'); if (!f) return null; const svg = f.querySelector('svg');
          return { role: svg.getAttribute('role'), title: svg.querySelector('title')?.textContent, desc: svg.querySelector('desc')?.textContent, zero: [...svg.querySelectorAll('line.zero')].map((l) => +l.getAttribute('y1')),
            series: Object.fromEntries([...svg.querySelectorAll('g.series')].map((g) => [g.getAttribute('class').replace('series series-', ''), { circles: [...g.querySelectorAll('circle')].map((c) => [+c.getAttribute('cx'), +c.getAttribute('cy')]), d: g.querySelector('path')?.getAttribute('d') ?? '', stroke: g.querySelector('path') ? getComputedStyle(g.querySelector('path')).stroke : null, fill: g.querySelector('circle') ? getComputedStyle(g.querySelector('circle')).fill : null }])),
            bands: [...svg.querySelectorAll('path.band')].map((b) => b.getAttribute('d')), markers: [...svg.querySelectorAll('g.marker line')].map((l) => +l.getAttribute('x1')), ylabels: [...svg.querySelectorAll('g.axis-label')][0] ? [...[...svg.querySelectorAll('g.axis-label')][0].querySelectorAll('text')].map((t) => t.textContent) : [], empty: svg.textContent.includes('Aucun point affichable') }; };
        out.segs[seg] = {
          refLine: cap.closest('section').querySelector('p.small').innerText,
          win: [...wt.tBodies[0].rows].map((tr) => [...tr.cells].map(cell)),
          days: dt ? [...dt.tBodies[0].rows].map((tr) => [...tr.cells].map(cell)) : null,
          u: fig('u'), r: fig('r'),
        };
      }
      out.hist = [...document.querySelectorAll('section[aria-labelledby=historique] tbody tr')].map((tr) => [...tr.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()));
      out.histEmpty = document.querySelector('section[aria-labelledby=historique] > p')?.innerText ?? null;
      return out;
    }, cellJs);
    if (F.norm(data.h1) !== snap.cards[id].name) problems.push(`${url} h1 ${data.h1}`);
    for (const seg of ['100', '500', '1000']) {
      const D = data.segs[seg];
      // tableau segment × fenêtre (identique sur les pages de saison passée)
      snap.windows.forEach((w, i) => {
        const W = snap.segments[seg].windows[w]; const c = W.cards.find((x) => x.card_id === id); const r = D.win[i];
        const where = `${url} ${seg}/${w}`;
        if (!c) { if (!/aucune apparition/.test(r[1].main)) problems.push(where + ' carte absente mais ligne remplie'); return; }
        const hid = c.games_wr < T.WINRATE_MIN_GAMES; const hidIn = c.g_in < T.WINRATE_MIN_GAMES;
        if ((c.display.winrate === 'hidden') !== hid) problems.push(where + ' display.winrate incohérent avec games_wr');
        eq(where + ' usage', r[1].main + ' ' + r[1].detail, W.totals.decks >= T.USAGE_MIN_DECKS ? `${F.pct(c.usage)} ${F.ci(c.usage_ci)}` : '—');
        eq(where + ' écart', r[2].main + ' ' + r[2].detail, hid ? `— n = ${F.int(c.games_wr)}` : `${F.pts(c.wr_rel)} ${F.ptsci(c.wr_rel_ci)}`);
        eq(where + ' ref_c', r[3].main, hid ? '—' : F.pct(c.ref_c));
        if (!hid && (c.ref_stratified === false) !== /référence globale/.test(r[3].note + r[2].note)) problems.push(where + ' mention référence globale');
        eq(where + ' winrate', r[4].main + ' ' + r[4].detail, hid ? `— n = ${F.int(c.games_wr)}` : `${F.pct(c.winrate)} ${F.ci(c.winrate_ci)}`);
        eq(where + ' winrate_in', r[5].main + ' ' + r[5].detail, hidIn ? `— n = ${F.int(c.g_in)}` : `${F.pct(c.winrate_in)} ${F.ci(c.winrate_in_ci)}`);
        eq(where + ' n', r[6].main, `${F.int(c.appearances)} / ${F.int(W.totals.decks)}`);
        eq(where + ' games', r[7].main, F.int(c.games_wr));
        eq(where + ' delta', r[8].main, F.pts(c.delta));
        eq(where + ' wr_rel_delta', r[9].main, F.pts(c.wr_rel_delta));
        stats.s3WindowCells += 9;
        for (const x of r) if (!['rgb(27, 31, 36)', 'rgb(74, 83, 97)'].includes(x.color)) problems.push(where + ' couleur ' + x.color);
      });
      // séries et courbes
      const ser = series[season]; const days = ser.days; const n = days.length;
      const rows = new Map(ser.cards.filter((c) => c.card_id === id && String(c.segment) === seg).map((c) => [c.day, c]));
      const tot = new Map(ser.totals.filter((t) => String(t.segment) === seg).map((t) => [t.day, t]));
      const xOf = (i) => Number((56 + i * (322 / Math.max(1, n - 1))).toFixed(1));
      const idxOf = (x) => { const i = days.findIndex((_, k) => Math.abs(xOf(k) - x) < 0.06); if (i < 0) problems.push(`${url} ${seg} abscisse ${x} sans jour`); return i; };
      if (!D.u || !D.r) { problems.push(`${url} ${seg} courbe absente`); continue; }
      stats.charts += 2;
      if (D.u.role !== 'img' || !D.u.title || !D.u.desc || D.r.role !== 'img') problems.push(`${url} ${seg} svg sans role/titre`);
      if (D.r.zero.length !== 1) problems.push(`${url} ${seg} ligne 0 absente de la courbe d'écart`);
      if (D.u.zero.length !== 0) problems.push(`${url} ${seg} ligne 0 sur la courbe d'usage`);
      // (b) écart : points seulement si jour valide et games_wr ≥ seuil
      const expRel = days.map((d, i) => { const r = rows.get(d.day); return !!r && d.valid && r.games_wr >= T.WINRATE_MIN_GAMES && r.wr_rel !== null; });
      const gotRel = new Set(D.r.series.rel.circles.map(([x]) => idxOf(x)));
      days.forEach((d, i) => { const r = rows.get(d.day);
        if (gotRel.has(i) && (!r || r.games_wr < T.WINRATE_MIN_GAMES)) problems.push(`${url} ${seg} ${d.day}: POINT D'ÉCART TRACÉ avec games_wr=${r?.games_wr}`);
        if (gotRel.has(i) !== expRel[i]) problems.push(`${url} ${seg} ${d.day}: point d'écart ${gotRel.has(i)} attendu ${expRel[i]} (valid=${d.valid}, games_wr=${r?.games_wr})`);
        if (r && r.games_wr < T.WINRATE_MIN_GAMES) stats.relHiddenDays++; });
      stats.relPoints += gotRel.size;
      // signe autour de 0
      for (const [x, y] of D.r.series.rel.circles) { const r = rows.get(days[idxOf(x)].day); if (r.wr_rel > 0.001 && !(y < D.r.zero[0])) problems.push(`${url} ${seg} point d'écart positif sous la ligne 0`); if (r.wr_rel < -0.001 && !(y > D.r.zero[0])) problems.push(`${url} ${seg} point négatif au-dessus de 0`); }
      // sommets de ligne/bande = mêmes jours
      const verts = (d) => new Set([...d.matchAll(/[ML]([\d.]+) [\d.]+/g)].map((m) => idxOf(+m[1])));
      const relLine = verts(D.r.series.rel.d); for (const i of relLine) if (!gotRel.has(i)) problems.push(`${url} ${seg} ligne d'écart passe par un jour non affichable ${days[i].day}`);
      for (const b of D.r.bands) for (const i of verts(b)) if (!gotRel.has(i)) problems.push(`${url} ${seg} bande d'écart sur jour non affichable ${days[i].day}`);
      // (a) usage
      const expU = days.map((d) => { const r = rows.get(d.day); return !!r && d.valid && r.decks >= T.USAGE_MIN_DECKS; });
      const gotU = new Set(D.u.series.usage.circles.map(([x]) => idxOf(x)));
      days.forEach((d, i) => { if (gotU.has(i) !== expU[i]) problems.push(`${url} ${seg} ${d.day}: point d'usage ${gotU.has(i)} attendu ${expU[i]}`); });
      stats.usagePoints += gotU.size;
      for (const b of D.u.bands) for (const i of verts(b)) if (!gotU.has(i)) problems.push(`${url} ${seg} bande d'usage sur jour non affichable`);
      // usage 7 j : seulement fenêtre complète (calcul indépendant M35)
      const complete = days.map((d, i) => { if (i < 6) return false; let inv = 0; for (let k = i - 6; k <= i; k++) { const t = tot.get(days[k].day); if (!days[k].valid) { inv++; continue; } if (!t || !(t.decks > 0)) return false; } return inv <= T.WINDOW_MAX_INVALID_DAYS['7']; });
      const got7 = verts(D.u.series.usage7?.d ?? '');
      days.forEach((d, i) => { const r = rows.get(d.day);
        if (got7.has(i) && !complete[i]) problems.push(`${url} ${seg} ${d.day}: POINT 7 j TRACÉ pour une fenêtre incomplète`);
        if (!got7.has(i) && complete[i]) { if (!r) stats.absentRowsCompleteWindow++; else problems.push(`${url} ${seg} ${d.day}: fenêtre 7 j complète (calcul QA) mais pas de point (usage_7=${r.usage_7})`); }
        if (got7.has(i)) stats.u7Vertices++; else stats.u7Null++; });
      // sommets isolés de la ligne 7 j (invisibles : pas de cercle sur la série en tirets)
      const iso = [...got7].filter((i) => !got7.has(i - 1) && !got7.has(i + 1)); if (iso.length) problems.push(`${url} ${seg}: point 7 j isolé donc invisible (${iso.map((i) => days[i].day)})`);
      // repères reset
      const expM = days.flatMap((d, i) => d.partial_day ? [i] : []); const gotM = D.u.markers.map(idxOf);
      if (String(expM) !== String(gotM)) problems.push(`${url} ${seg} repères reset ${gotM} ≠ ${expM}`);
      // tableau des jours
      if (D.days.length !== n) problems.push(`${url} ${seg} tableau des jours ${D.days.length} ≠ ${n}`);
      days.forEach((d, i) => { const r = rows.get(d.day); const row = D.days[i]; const where = `${url} ${seg} ${d.day}`;
        if (!r) return;
        const hid = r.games_wr < T.WINRATE_MIN_GAMES;
        eq(where + ' usage j', row[1].main + ' ' + row[1].detail, r.decks >= T.USAGE_MIN_DECKS ? `${F.pct(r.usage)} ${F.ci(r.usage_ci)}` : '—');
        eq(where + ' usage7', (row[2].main + ' ' + row[2].detail), r.usage_7 == null ? '—' : `${F.pct(r.usage_7)} ${F.ci(r.usage_7_ci)}`);
        eq(where + ' écart j', row[3].main + ' ' + row[3].detail, hid ? `— n = ${F.int(r.games_wr)}` : `${F.pts(r.wr_rel)} ${F.ptsci(r.wr_rel_ci)}`);
        eq(where + ' winrate j', row[4].main + ' ' + row[4].detail, hid ? `— n = ${F.int(r.games_wr)}` : `${F.pct(r.winrate)} ${F.ci(r.winrate_ci)}`);
        eq(where + ' games j', row[5].main, F.int(r.games_wr)); eq(where + ' decks j', row[6].main, F.int(r.decks));
        stats.s3DayCells += 6; });
      for (const k of ['usage', 'usage7', 'rel']) { const s = (k === 'rel' ? D.r : D.u).series[k]; if (s) notes.push(`couleur ${k}: trait ${s.stroke} point ${s.fill}`); }
    }
    if (id === 26000021 && season === '2026-11') notes.push('S3 Hog Rider: saisons=' + data.seasons + ' ; réf=' + F.norm(data.segs['1000'].refLine) + ' ; desc écart=' + data.segs['1000'].r.desc + ' ; ylabels=' + data.segs['1000'].r.ylabels.map(F.norm) + ' ; hist=' + JSON.stringify(data.hist));
    if (id === 26000000 && season === '2026-11') notes.push('S3 Knight hist vide: ' + data.histEmpty + ' ; Top100 desc écart: ' + data.segs['100'].r.desc + ' ; empty=' + data.segs['100'].r.empty + ' ; usage desc: ' + data.segs['100'].u.desc);
    // historique : signaux de la carte dans les snapshots des 14 derniers jours
    if (season === '2026-11') {
      const exp = ['2026-11-20', '2026-11-17', '2026-11-12'].flatMap((d) => require(FX + `snapshots/${d}.json`).signals.filter((s) => s.card_id === id).map((s) => d));
      if (exp.length !== data.hist.length) problems.push(`${url} historique ${data.hist.length} lignes ≠ ${exp.length}`);
    }
  }
  const uniq = [...new Set(notes)];
  console.log(JSON.stringify({ problems: problems.slice(0, 60), nProblems: problems.length, stats, notes: uniq, errors }, null, 1));
  await browser.close();
})();
