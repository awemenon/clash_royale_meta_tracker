#!/usr/bin/env node
// Photographie chaque maquette HTML d'un dossier, en format bureau et mobile.
// Usage : node capture-screens.mjs [dossier-maquettes] [dossier-captures]
// Par défaut : docs/design/screens -> docs/design/captures
// Nécessite Playwright (require('playwright')) et un Chromium installé.
import { createRequire } from 'node:module';
import { readdirSync, mkdirSync, existsSync } from 'node:fs';
import { resolve, join, basename } from 'node:path';
import { pathToFileURL } from 'node:url';

const require = createRequire(join(process.cwd(), 'noop.js'));
let chromium;
try { ({ chromium } = require('playwright')); }
catch { ({ chromium } = createRequire(import.meta.url)('playwright')); }

const screensDir = resolve(process.argv[2] ?? 'docs/design/screens');
const outDir = resolve(process.argv[3] ?? 'docs/design/captures');
if (!existsSync(screensDir)) { console.error(`Dossier introuvable : ${screensDir}`); process.exit(1); }
mkdirSync(outDir, { recursive: true });

const viewports = [
  { name: 'bureau', width: 1280, height: 800 },
  { name: 'mobile', width: 390, height: 844 },
];
const files = readdirSync(screensDir).filter(f => f.endsWith('.html')).sort();
if (!files.length) { console.error(`Aucune maquette .html dans ${screensDir}`); process.exit(1); }

const browser = await chromium.launch();
let errors = 0;
for (const vp of viewports) {
  const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height }, deviceScaleFactor: 1 });
  const pageErrors = [];
  page.on('pageerror', e => pageErrors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') pageErrors.push(m.text()); });
  for (const f of files) {
    pageErrors.length = 0;
    await page.goto(pathToFileURL(join(screensDir, f)).href);
    await page.waitForLoadState('networkidle');
    const out = join(outDir, `${basename(f, '.html')}--${vp.name}.png`);
    await page.screenshot({ path: out, fullPage: true });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    const notes = [overflow && 'débordement horizontal', ...pageErrors.map(e => `erreur : ${e}`)].filter(Boolean);
    if (notes.length) errors++;
    console.log(`${notes.length ? '⚠️ ' : '✅'} ${out}${notes.length ? '  — ' + notes.join(' ; ') : ''}`);
  }
  await page.close();
}
await browser.close();
console.log(`${files.length} maquette(s) × ${viewports.length} formats. ${errors ? errors + ' avec alerte(s).' : 'Aucune alerte.'}`);
process.exit(errors ? 2 : 0);
