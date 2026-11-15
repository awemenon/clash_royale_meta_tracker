const { chromium } = require('playwright'); const fs = require('fs');
const axe = fs.readFileSync(__dirname + '/lh/node_modules/axe-core/axe.min.js', 'utf8');
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 360, height: 740 } }); const page = await ctx.newPage(); await page.route(/clashroyale/, (r) => r.abort());
  for (const u of ['4321/', '4321/cartes', '4321/cartes?segment=100&window=1&sort=wr_rel&order=asc', '4321/cartes/26000021', '4321/cartes/26000000/saison/2026-10', '4321/methode', '4321/mentions', '4322/', '4322/cartes/26000021', '4325/', '4323/']) {
    await page.goto('http://127.0.0.1:' + u); await page.waitForTimeout(250); if (u.includes('26000')) await page.evaluate(() => document.querySelectorAll('details').forEach((d) => d.open = true));
    await page.evaluate(axe); const r = await page.evaluate(() => axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }));
    console.log(u, '| violations:', r.violations.map((v) => `${v.id}[${v.impact}]×${v.nodes.length} ${v.nodes[0].target} ${(v.nodes[0].any[0]?.message ?? '').slice(0, 110)}`).join(' ; ') || 'aucune', '| passes', r.passes.length, '| incomplets:', r.incomplete.map((v) => v.id + '×' + v.nodes.length).join(','));
  } await b.close(); })();
