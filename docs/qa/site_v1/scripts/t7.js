const { chromium } = require('playwright');
const OUT = '/home/user/clash_royale_meta_tracker/docs/qa/site_v1/';
(async () => {
  const browser = await chromium.launch(); const res = [];
  const shots = [['s1', '/', 4321], ['s2', '/cartes', 4321], ['s3', '/cartes/26000021', 4321], ['s4', '/methode', 4321], ['s5', '/mentions', 4321], ['s2_top100_1j', '/cartes?segment=100&window=1', 4321], ['s3_saison_2026-10', '/cartes/26000021/saison/2026-10', 4321], ['j0_s1', '/', 4322], ['j0_s2', '/cartes', 4322], ['j0_s3', '/cartes/26000021', 4322]];
  for (const [vw, vh, tag] of [[360, 740, '360'], [1280, 900, 'bureau'], [320, 640, '320']]) {
    const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: tag === '360' ? 2 : 1, hasTouch: tag !== 'bureau', isMobile: tag !== 'bureau' });
    const page = await ctx.newPage(); await page.route(/clashroyale/, (r) => r.abort());
    for (const [name, p, port] of shots) {
      await page.goto(`http://127.0.0.1:${port}${p}`); await page.waitForTimeout(250);
      if (name === 's3' ) await page.evaluate(() => document.querySelector('details').open = true);
      const m = await page.evaluate(() => {
        const vw = document.documentElement.clientWidth;
        const over = [...document.querySelectorAll('body *')].filter((e) => { if (e.closest('.table-scroll') || e.closest('.skip')) return false; const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > vw + 1 || r.left < -1); }).map((e) => e.tagName.toLowerCase() + '.' + (e.className?.baseVal ?? e.className) + ' ' + Math.round(e.getBoundingClientRect().right));
        const small = new Set(); for (const e of document.querySelectorAll('body *')) { if (!e.childNodes.length || ![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue; const fs = parseFloat(getComputedStyle(e).fontSize); if (fs < 12) small.add(e.tagName.toLowerCase() + '.' + (e.className?.baseVal ?? e.className) + ' ' + fs + 'px'); }
        const svgText = [...document.querySelectorAll('svg text')].slice(0, 1).map((t) => Math.round(t.getBoundingClientRect().height * 10) / 10);
        const taps = [...document.querySelectorAll('a, button, select, summary')].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.height < 24 || r.width < 24); }).map((e) => e.tagName.toLowerCase() + ' «' + e.innerText.trim().slice(0, 20) + '» ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height));
        const scrollers = [...document.querySelectorAll('.table-scroll')].map((d) => d.scrollWidth + '/' + d.clientWidth);
        const sticky = (() => { const t = document.querySelector('[data-card-table]'); if (!t) return null; const sc = t.closest('.table-scroll'); sc.scrollLeft = 300; const r = t.tBodies[0].rows[0].cells[0].getBoundingClientRect(), s = sc.getBoundingClientRect(); const ok = Math.abs(r.left - s.left) < 3; sc.scrollLeft = 0; return ok + ' largeur 1re col ' + Math.round(r.width); })();
        return { docW: document.documentElement.scrollWidth, vw, over: over.slice(0, 5), small: [...small], svgTextPx: svgText, taps: [...new Set(taps)].slice(0, 8), nTaps: taps.length, scrollers: scrollers.slice(0, 4), sticky, h: document.documentElement.scrollHeight };
      });
      res.push({ vp: tag, name, ...m });
      if (tag !== '320') await page.screenshot({ path: `${OUT}${name}_${tag}.png`, fullPage: name !== 's3_saison_2026-10' && name !== 's4' ? true : false });
    }
    // focus clavier visible (bureau) + tri au clavier
    if (tag === 'bureau') { await page.goto('http://127.0.0.1:4321/cartes'); await page.waitForTimeout(200); await page.keyboard.press('Tab'); const skip = await page.evaluate(() => document.activeElement.className + ' ' + document.activeElement.getBoundingClientRect().left);
      await page.focus('th[data-sort-key=wr_rel] button'); const outline = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle + ' ' + getComputedStyle(document.activeElement).outlineWidth); await page.keyboard.press('Enter'); await page.waitForTimeout(50);
      res.push({ clavier: { skip, outline, urlApresEntree: page.url(), focusConserve: await page.evaluate(() => document.activeElement.tagName + ' ' + document.activeElement.innerText) } });
      // redimensionnement à chaud
      await page.setViewportSize({ width: 360, height: 700 }); await page.waitForTimeout(100); res.push({ resize: await page.evaluate(() => document.documentElement.scrollWidth + '/' + document.documentElement.clientWidth) }); }
    await ctx.close();
  }
  console.log(JSON.stringify(res));
  await browser.close();
})();
