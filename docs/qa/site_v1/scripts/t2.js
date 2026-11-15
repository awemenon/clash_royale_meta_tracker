const { chromium } = require('playwright');
const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
const vis = (page) => page.evaluate(() => ({
  banners: [...document.querySelectorAll('.banner')].map((b) => ({ t: b.innerText || b.textContent.trim(), hidden: b.hidden, disp: getComputedStyle(b).display, role: b.getAttribute('role') })),
  fresh: document.querySelector('p.freshness')?.innerText,
  signalItems: document.querySelectorAll('ul.signals li').length,
  signalTexts: [...document.querySelectorAll('section[aria-labelledby^="signaux-"]')].map((s) => s.innerText.replace(/\s+/g, ' ').slice(0, 90)),
}));
(async () => {
  const browser = await chromium.launch();
  const out = {};
  // A. horloge simulée sur le build par défaut (computed_at = 2026-11-21T03:52:00Z)
  const T0 = Date.parse('2026-11-21T03:52:00Z');
  for (const [name, off] of [['-1h(avant calcul)', -3600e3], ['29h', 29 * 3600e3], ['30h pile', 30 * 3600e3], ['30h+1s', 30 * 3600e3 + 1000], ['31h', 31 * 3600e3], ['10 jours', 240 * 3600e3]]) {
    const ctx = await browser.newContext({ viewport: { width: 360, height: 740 } });
    const page = await ctx.newPage();
    await page.route(/clashroyale/, (r) => r.abort());
    await page.clock.setFixedTime(new Date(T0 + off));
    const per = {};
    for (const p of ['/', '/cartes', '/cartes/26000021', '/methode', '/mentions']) {
      await page.goto('http://127.0.0.1:4321' + p); await page.waitForTimeout(80);
      const v = await vis(page);
      per[p] = v.banners.filter((b) => /retard/.test(b.t)).map((b) => `hidden=${b.hidden} display=${b.disp}`).join('|');
    }
    out['horloge ' + name] = per;
    if (name === '31h') await page.goto('http://127.0.0.1:4321/'), await page.waitForTimeout(80), await page.screenshot({ path: OUT + 's1_retard_31h_360.png' });
    if (name === '29h') await page.goto('http://127.0.0.1:4321/'), await page.waitForTimeout(80), await page.screenshot({ path: OUT + 's1_29h_360.png' });
    await ctx.close();
  }
  // B. horloge réelle, builds avec computed_at = maintenant − 31 h / − 29 h
  for (const [name, port] of [['build h31', 4325], ['build h29', 4326], ['build computed_at=null', 4327], ['j0 (horloge +10 j)', 4322]]) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    await page.route(/clashroyale/, (r) => r.abort());
    if (/j0/.test(name)) await page.clock.setFixedTime(new Date('2026-11-25T00:00:00Z'));
    await page.goto(`http://127.0.0.1:${port}/`); await page.waitForTimeout(80);
    out[name] = await vis(page);
    if (port === 4325) await page.screenshot({ path: OUT + 's1_retard_31h_bureau.png' });
    await ctx.close();
  }
  // C. jour invalide
  for (const [name, port] of [['invalide (signals=[])', 4323], ['invalide (signals laissés)', 4324]]) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    await page.route(/clashroyale/, (r) => r.abort());
    const per = {};
    for (const p of ['/', '/cartes', '/cartes/26000021', '/methode', '/mentions']) {
      await page.goto(`http://127.0.0.1:${port}${p}`); await page.waitForTimeout(150);
      const v = await vis(page);
      per[p] = { banner: v.banners.filter((b) => /incomplet/.test(b.t)).map((b) => b.t + ` hidden=${b.hidden}`) };
      if (p === '/') { per[p].signalItems = v.signalItems; per[p].signalTexts = v.signalTexts; await page.screenshot({ path: OUT + (port === 4323 ? 's1_jour_invalide_bureau.png' : 's1_jour_invalide_signaux_laisses.png'), fullPage: false }); }
      if (p === '/cartes') per[p].signalCells = await page.evaluate(() => [...document.querySelectorAll('[data-card-table] tbody tr')].map((tr) => tr.lastElementChild.innerText.trim()).filter(Boolean));
      if (p === '/cartes/26000021') per[p].hist = await page.evaluate(() => [...document.querySelectorAll('#historique ~ * tbody tr, section[aria-labelledby=historique] tbody tr')].map((tr) => tr.innerText.replace(/\s+/g, ' ')));
    }
    out[name] = per;
    await ctx.close();
  }
  // D. sans JS
  { const ctx = await browser.newContext({ javaScriptEnabled: false }); const page = await ctx.newPage(); await page.route(/clashroyale/, (r) => r.abort());
    await page.goto('http://127.0.0.1:4325/'); const v = await vis(page); out['sans JS, build h31'] = { banners: v.banners, fresh: v.fresh }; await ctx.close(); }
  console.log(JSON.stringify(out, null, 1));
  await browser.close();
})();
