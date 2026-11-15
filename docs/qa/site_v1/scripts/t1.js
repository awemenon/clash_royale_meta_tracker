const { chromium } = require('playwright');
const fs = require('fs');
const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
const SUPERCELL = "This content is not affiliated with, endorsed, sponsored, or specifically approved by Supercell and Supercell is not responsible for it. For more information see Supercell's Fan Content Policy: www.supercell.com/fan-content-policy.";
const FAN = "Site de fan non officiel et non commercial : gratuit, sans publicité, sans compte ni paiement. Clash Royale est une marque de Supercell. Données : API officielle Clash Royale, via le proxy RoyaleAPI.";
(async () => {
  const browser = await chromium.launch();
  const res = [];
  for (const [label, base] of [['collect', 'http://127.0.0.1:4321'], ['j0', 'http://127.0.0.1:4322']]) {
    // crawl: all pages from links
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    const ext = {}; const errors = []; const local = new Set();
    await page.route('**/*', (route) => {
      const u = new URL(route.request().url());
      if (u.hostname !== '127.0.0.1') { ext[u.hostname] = ext[u.hostname] || new Set(); ext[u.hostname].add(route.request().resourceType()); return route.abort(); }
      local.add(route.request().resourceType() + ' ' + u.pathname.replace(/\d{8}/, '{id}'));
      return route.continue();
    });
    page.on('console', (m) => { if (m.type() === 'error' && !/ERR_FAILED/.test(m.text())) errors.push(page.url() + ' :: ' + m.text()); });
    page.on('pageerror', (e) => errors.push(page.url() + ' :: PAGEERROR ' + e.message));
    const todo = ['/']; const seen = new Set(); const bad = []; let cookies = 0, forms = 0, storage = 0;
    while (todo.length) {
      const p = todo.shift(); if (seen.has(p)) continue; seen.add(p);
      const r = await page.goto(base + p, { waitUntil: 'load' });
      if (!r || r.status() !== 200) { bad.push(p + ' status ' + (r && r.status())); continue; }
      await page.waitForTimeout(50);
      const info = await page.evaluate(() => ({
        footer: document.querySelector('footer')?.innerText ?? '',
        fresh: document.querySelector('p.freshness')?.innerText ?? '',
        banners: [...document.querySelectorAll('.banner')].filter((b) => !b.hidden).map((b) => b.innerText),
        lang: document.documentElement.lang, title: document.title,
        h1: document.querySelectorAll('h1').length,
        forms: document.querySelectorAll('form,input[type=password],input[type=email]').length,
        iframes: document.querySelectorAll('iframe').length,
        scripts: [...document.querySelectorAll('script[src]')].map((s) => s.src),
        links: [...document.querySelectorAll('a[href]')].map((a) => a.getAttribute('href')),
        ls: localStorage.length + sessionStorage.length,
        hscroll: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      }));
      const norm = (t) => t.replace(/\s+/g, ' ');
      if (!norm(info.footer).includes(SUPERCELL)) bad.push(p + ' footer Supercell KO');
      if (!norm(info.footer).includes(FAN)) bad.push(p + ' footer fan KO: ' + norm(info.footer));
      if (!/^Données jusqu'au \d\d\/\d\d\/\d{4} 23:59 UTC · calculées le .* UTC · dernière collecte .* UTC · source : /.test(info.fresh)) bad.push(p + ' fraîcheur KO: ' + info.fresh);
      if (info.lang !== 'fr') bad.push(p + ' lang');
      if (info.h1 !== 1) bad.push(p + ' h1=' + info.h1);
      if (info.hscroll) bad.push(p + ' hscroll desktop');
      forms += info.forms + info.iframes; storage += info.ls;
      if (p === '/' ) res.push({ label, fresh: info.fresh, banners: info.banners, title: info.title });
      for (const h of info.links) { if (h.startsWith('/')) { const q = h.split('#')[0].split('?')[0]; if (!seen.has(q)) todo.push(q); } }
    }
    cookies = (await ctx.cookies()).length;
    res.push({ label, pages: seen.size, bad, errors, external: Object.fromEntries(Object.entries(ext).map(([k, v]) => [k, [...v]])), localKinds: [...local].sort(), cookies, forms, storage,
      pageKinds: [...new Set([...seen].map((s) => s.replace(/\d{8}/, '{id}').replace(/\d{4}-\d{2}/, '{saison}')))] });
    await ctx.close();
  }
  console.log(JSON.stringify(res, null, 1));
  await browser.close();
})();
