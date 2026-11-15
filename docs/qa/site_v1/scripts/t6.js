const { chromium } = require('playwright');
const F = require('./fmt.js');
const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
const snap = require('/home/user/clash_royale_meta_tracker/site/dist/data/snapshot.json');
const BASE = 'http://127.0.0.1:4321';
// tirage pseudo-aléatoire reproductible (graine 20261115)
let seed = 20261115; const rnd = (n) => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return seed % n; };
const ids = Object.keys(snap.cards).map(Number); const segs = ['100', '500', '1000']; const wins = snap.windows;
const cellTxt = `(td) => ([...td.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim() + ' ' + [...td.querySelectorAll('.detail')].map(x=>x.textContent).join(' ')).trim()`;
const rows = [];
(async () => {
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage(); await page.route(/clashroyale/, (r) => r.abort());
  // S2 : 8 nombres
  const s2cols = [['usage', 1, (c) => [c.usage, c.usage_ci]], ['delta', 2, (c) => c.delta], ['wr_rel', 3, (c) => [c.wr_rel, c.wr_rel_ci]], ['winrate', 4, (c) => [c.winrate, c.winrate_ci]], ['games_wr', 5, (c) => c.games_wr], ['appearances', 6, (c) => c.appearances], ['mirror_rate', 7, (c) => c.mirror_rate], ['evo_share', 8, (c) => c.evo_share], ['hero_share', 9, (c) => c.hero_share]];
  for (let k = 0; k < 8; k++) {
    const seg = segs[rnd(3)], win = wins[rnd(5)]; const W = snap.segments[seg].windows[win]; const c = W.cards[rnd(W.cards.length)]; const col = s2cols[rnd(s2cols.length)];
    await page.goto(`${BASE}/cartes?segment=${seg}&window=${win}`); await page.waitForTimeout(200);
    const name = snap.cards[c.card_id].name;
    const txt = await page.evaluate(([name, i, src]) => { const f = eval(src); const tr = [...document.querySelectorAll('[data-card-table] tbody tr')].find((r) => r.cells[0].innerText.trim() === name); return f(tr.cells[i]); }, [name, col[1], cellTxt]);
    rows.push(['S2 /cartes?segment=' + seg + '&window=' + win, name, `segments.${seg}.windows.${win}.cards[${c.card_id}].${col[0]}${Array.isArray(col[2](c)) ? ' (+ _ci)' : ''}`, F.norm(txt), JSON.stringify(col[2](c)), `display: usage=${c.display.usage}, winrate=${c.display.winrate}`]);
  }
  // S3 : 7 nombres
  const s3cols = [['usage', 1, (c) => [c.usage, c.usage_ci]], ['wr_rel', 2, (c) => [c.wr_rel, c.wr_rel_ci]], ['ref_c', 3, (c) => c.ref_c], ['winrate', 4, (c) => [c.winrate, c.winrate_ci]], ['winrate_in', 5, (c) => [c.winrate_in, c.winrate_in_ci, 'g_in=' + c.g_in]], ['appearances / decks', 6, (c, W) => [c.appearances, W.totals.decks]], ['games_wr', 7, (c) => c.games_wr], ['delta', 8, (c) => c.delta], ['wr_rel_delta', 9, (c) => c.wr_rel_delta]];
  for (let k = 0; k < 7; k++) {
    const seg = segs[rnd(3)], wi = rnd(5), win = wins[wi]; const W = snap.segments[seg].windows[win]; const c = W.cards[rnd(W.cards.length)]; const col = s3cols[rnd(s3cols.length)];
    await page.goto(`${BASE}/cartes/${c.card_id}`);
    const txt = await page.evaluate(([seg, wi, i, src]) => { const f = eval(src); return f(document.getElementById('cap-' + seg).closest('table').tBodies[0].rows[wi].cells[i]); }, [seg, wi, col[1], cellTxt]);
    rows.push([`S3 /cartes/${c.card_id} (Top ${seg}, ${win})`, snap.cards[c.card_id].name, `segments.${seg}.windows.${win}.cards[${c.card_id}].${col[0]}`, F.norm(txt), JSON.stringify(col[2](c, W)), `display: usage=${c.display.usage}, winrate=${c.display.winrate}, winrate_in=${c.display.winrate_in}`]);
  }
  // S1 : 5 nombres (2 signaux, 2 cartes du top, 1 référence)
  await page.goto(BASE + '/'); await page.waitForTimeout(100);
  const lis = await page.evaluate(() => [...document.querySelectorAll('ul.signals li')].map((li) => [li.querySelector('.card a').innerText, ...[...li.querySelectorAll('div.small')].map((d) => d.innerText)]));
  for (let k = 0; k < 2; k++) { const i = rnd(lis.length); const li = lis[i]; const m = /Top (\d+) · (\d+) j/.exec(F.norm(li[1])); const s = snap.signals.find((x) => snap.cards[x.card_id].name === li[0] && String(x.segment) === m[1] && String(x.window) === m[2]);
    if (k === 0) rows.push(['S1 / (signal ' + s.type + ')', li[0], `signals[${s.type}, ${s.segment}, ${s.window} j].u0, u1, delta, a1, n1`, F.norm(li[1]), JSON.stringify([s.u0, s.u1, s.delta, s.a1, s.n1]), '']);
    else rows.push(['S1 / (signal ' + s.type + ')', li[0], `signals[${s.type}, ${s.segment}, ${s.window} j].wr_rel (+ _ci), winrate (+ _ci)`, F.norm(li[2]), JSON.stringify([s.wr_rel, s.wr_rel_ci, s.winrate, s.winrate_ci, 'games_wr=' + s.games_wr]), '']); }
  for (let k = 0; k < 2; k++) { const seg = segs[rnd(3)]; const r = rnd(10); const col = [['usage', 1, (c) => [c.usage, c.usage_ci]], ['wr_rel', 2, (c) => [c.wr_rel, c.wr_rel_ci]], ['winrate', 3, (c) => [c.winrate, c.winrate_ci]]][rnd(3)];
    const got = await page.evaluate(([seg, r, i, src]) => { const f = eval(src); const tr = document.querySelector(`[data-top-cards] [data-segment="${seg}"] tbody`).rows[r]; return [tr.cells[0].innerText.trim(), f(tr.cells[i])]; }, [seg, r, col[1], cellTxt]);
    const c = snap.segments[seg].windows['7'].cards.find((x) => snap.cards[x.card_id].name === got[0]);
    rows.push([`S1 / (top cartes, Top ${seg}, 7 j, rang ${r + 1})`, got[0], `segments.${seg}.windows.7.cards[${c.card_id}].${col[0]} (+ _ci)`, F.norm(got[1]), JSON.stringify(col[2](c)), `display: winrate=${c.display.winrate}`]); }
  { const seg = segs[rnd(3)]; const txt = await page.evaluate((seg) => document.querySelector(`[data-top-cards] [data-segment="${seg}"] p.small`).innerText, seg); const W = snap.segments[seg].windows['7'];
    rows.push([`S1 / (référence, Top ${seg}, 7 j)`, '(segment)', `segments.${seg}.windows.7.reference.ref_wr, ref_wr_ci, ref_wr_n ; totals.unranked_share`, F.norm(txt), JSON.stringify([W.reference.ref_wr, W.reference.ref_wr_ci, W.reference.ref_wr_n, W.totals.unranked_share]), '']); }
  rows.forEach((r, i) => console.log(`| ${i + 1} | ${r.slice(0, 5).map((x) => String(x).replace(/\|/g, '/')).join(' | ')} | ${r[5]} |`));
  await browser.close();
})();
