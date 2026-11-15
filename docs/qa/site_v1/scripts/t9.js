const { chromium } = require('playwright'); const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 360, height: 740 }, deviceScaleFactor: 2 }); const page = await ctx.newPage(); await page.route(/clashroyale/, (r) => r.abort());
  await page.goto('http://127.0.0.1:4322/cartes'); await page.waitForTimeout(200);
  console.log('J0 S2:', await page.evaluate(() => document.querySelector('dl.facts').innerText.replace(/\s+/g, ' ') + ' || 1re ligne: ' + document.querySelector('[data-card-table] tbody tr').innerText.replace(/\s+/g, ' ')));
  await page.goto('http://127.0.0.1:4322/cartes/26000021'); console.log('J0 S3 fenêtres Top1000:', await page.evaluate(() => [...document.getElementById('cap-1000').closest('table').tBodies[0].rows].map((r) => r.innerText.replace(/\s+/g, ' ')).join(' ## ')));
  console.log('J0 S3 desc:', await page.evaluate(() => [...document.querySelectorAll('svg desc')].map((d) => d.textContent).join(' ## ')));
  await page.goto('http://127.0.0.1:4321/cartes/26000021'); await page.locator('#courbes-1000').scrollIntoViewIfNeeded(); await page.locator('section[aria-labelledby=courbes-1000] .charts').screenshot({ path: OUT + 's3_courbes_top1000_360.png' });
  await page.locator('section[aria-labelledby=courbes-100] .charts').screenshot({ path: OUT + 's3_courbes_top100_360.png' });
  await page.goto('http://127.0.0.1:4321/cartes/26000021/saison/2026-10'); await page.locator('section[aria-labelledby=courbes-1000] .charts').screenshot({ path: OUT + 's3_courbes_saison_2026-10_top1000_360.png' });
  // navigation : retour arrière après changement de vue S2 ; double clic rapide ; lien inexistant
  await page.goto('http://127.0.0.1:4321/'); await page.goto('http://127.0.0.1:4321/cartes'); await page.waitForTimeout(150); await page.selectOption('[data-control=segment]', '100'); await page.selectOption('[data-control=window]', '3'); await page.goBack(); console.log('retour arrière après 2 changements de vue →', page.url());
  const r = await page.goto('http://127.0.0.1:4321/cartes/99999999'); console.log('carte inconnue →', r.status());
  // snapshot.json indisponible : la vue par défaut reste
  const p2 = await ctx.newPage(); await p2.route(/clashroyale/, (r) => r.abort()); await p2.route('**/data/snapshot.json', (r) => r.abort()); const errs = []; p2.on('pageerror', (e) => errs.push(e.message));
  await p2.goto('http://127.0.0.1:4321/cartes?segment=100'); await p2.waitForTimeout(300); console.log('snapshot.json en échec, URL ?segment=100 → select=', await p2.evaluate(() => document.querySelector('[data-control=segment]').value + ' légende=' + document.querySelector('[data-caption]').innerText), 'erreurs:', errs);
  await b.close(); })();
