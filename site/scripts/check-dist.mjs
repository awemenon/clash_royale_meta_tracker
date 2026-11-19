// Contrôles de dist/ après `astro build` (ARCHITECTURE §11.2, GDD §10.8) :
// 1. aucun motif de tag joueur `#[0289PYLQGRJCUV]{3,}` dans aucun fichier ;
// 2. chaque page HTML porte la mention Supercell (S5), le bloc de fraîcheur (M42) et lang="fr" ;
// 3. aucun script tiers (traceur) : tout <script src> est local ;
// 4. stockage chez le visiteur (§10.8 « Tiers », §10.9 v2.9, D77) : aucun fichier ne mentionne
//    `sessionStorage`, `indexedDB` ni `document.cookie` ; les scripts en ligne de chaque page,
//    exécutés dans un bac à sable, n'écrivent rien dans `localStorage` avant un clic, et après un
//    clic sur chaque bouton qui écoute `click`, `localStorage` ne contient que la clé `theme`
//    (valeur `light` ou `dark`) ; aucun accès à `sessionStorage`, IndexedDB ni aux cookies ;
// 5. comptes pondérés (§10.8 v2.13, D108) : aucun nombre décimal visible hors pourcentages, points,
//    bornes d'intervalle et valeurs de seuils citées avec leur clé ;
// 6. aucun texte de l'ancienne méthode de comptage (§10.9 « S4, pondération ») dans aucun fichier.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import vm from 'node:vm';
import { decimalCounts, OLD_METHOD, visibleText } from './dist-text.mjs';

const DIST = new URL('../dist/', import.meta.url).pathname;
const TAG = /#[0289PYLQGRJCUV]{3,}/;
const FORBIDDEN_STORAGE = /\b(sessionStorage|indexedDB)\b|document\.cookie/;
const SUPERCELL = 'This content is not affiliated with, endorsed, sponsored, or specifically approved by Supercell';

// Clé et valeurs permises : lues dans src/config.ts (SITE_THEME_STORAGE_KEY, SITE_THEME_VALUES).
const config = readFileSync(new URL('../src/config.ts', import.meta.url), 'utf-8');
const THEME_KEY = config.match(/SITE_THEME_STORAGE_KEY = ['"](\w+)['"]/)?.[1];
const THEME_VALUES = [...(config.match(/SITE_THEME_VALUES = \[([^\]]*)\]/)?.[1] ?? '').matchAll(/['"](\w+)['"]/g)].map((m) => m[1]);

/** Exécute les scripts en ligne d'une page dans un DOM factice ; renvoie les écarts de stockage. */
function storageErrors(html) {
  const scripts = [...html.matchAll(/<script(?![^>]*\ssrc=)([^>]*)>([\s\S]*?)<\/script>/g)]
    .filter((m) => !/type="(application\/(ld\+)?json|importmap)"/.test(m[1]))
    .map((m) => m[2]);
  const errs = [];
  const store = new Map();
  const localStorage = {
    getItem: (k) => (store.has(String(k)) ? store.get(String(k)) : null),
    setItem: (k, v) => void store.set(String(k), String(v)),
    removeItem: (k) => void store.delete(String(k)),
    clear: () => store.clear(),
    key: (i) => [...store.keys()][i] ?? null,
    get length() { return store.size; },
  };
  const attrs = new Map();
  const listeners = [];
  const element = () => {
    const el = {
      hidden: true,
      getAttribute: (n) => (attrs.has(n) ? attrs.get(n) : null),
      setAttribute: (n, v) => void attrs.set(n, String(v)),
      addEventListener: (type, fn) => { if (type === 'click') listeners.push(fn); },
    };
    return el;
  };
  const html_ = element();
  const document = {
    documentElement: html_,
    getElementById: () => element(),
    querySelector: () => element(),
    querySelectorAll: () => [],
    addEventListener: () => {},
  };
  Object.defineProperty(document, 'cookie', {
    get() { errs.push('lecture de document.cookie'); return ''; },
    set() { errs.push('écriture de document.cookie'); },
  });
  const ctx = {
    document,
    localStorage,
    matchMedia: () => ({ matches: false, addEventListener: () => {}, addListener: () => {} }),
    addEventListener: () => {},
    console,
  };
  for (const name of ['sessionStorage', 'indexedDB']) {
    Object.defineProperty(ctx, name, { get() { errs.push(`accès à ${name}`); return undefined; } });
  }
  ctx.window = ctx;
  ctx.self = ctx;
  vm.createContext(ctx);
  for (const code of scripts) {
    try { vm.runInContext(code, ctx, { timeout: 1000 }); } catch (e) { errs.push(`script en ligne : ${e.message}`); }
  }
  if (store.size > 0) errs.push(`localStorage écrit sans clic : ${[...store.keys()].join(', ')}`);
  for (const fn of listeners) {
    try { fn({ preventDefault() {} }); } catch (e) { errs.push(`clic : ${e.message}`); }
    for (const [k, v] of store) {
      if (k !== THEME_KEY) errs.push(`localStorage : clé « ${k} » interdite (seule « ${THEME_KEY} » est permise)`);
      else if (!THEME_VALUES.includes(v)) errs.push(`localStorage : valeur « ${v} » interdite pour « ${k} »`);
    }
  }
  return errs;
}

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* files(path);
    else yield path;
  }
}

const errors = [];
let pages = 0;
for (const path of files(DIST)) {
  const rel = relative(DIST, path);
  const text = readFileSync(path, 'utf-8');
  const tag = text.match(TAG);
  if (tag) errors.push(`${rel} : motif de tag « ${tag[0]} »`);
  const storage = text.match(FORBIDDEN_STORAGE);
  if (storage && /\.(html|js|mjs)$/.test(rel)) errors.push(`${rel} : stockage interdit « ${storage[0]} »`);
  const old = text.match(OLD_METHOD);
  if (old) errors.push(`${rel} : texte de l'ancienne méthode « ${old[0]} »`);
  if (!rel.endsWith('.html')) continue;
  pages += 1;
  if (!text.includes(SUPERCELL)) errors.push(`${rel} : mention Supercell absente`);
  if (!text.includes('Données jusqu')) errors.push(`${rel} : bloc de fraîcheur absent`);
  if (!text.includes('<html lang="fr"')) errors.push(`${rel} : lang="fr" absent`);
  for (const m of text.matchAll(/<script[^>]*\ssrc="([^"]+)"/g)) {
    if (/^(https?:)?\/\//.test(m[1])) errors.push(`${rel} : script externe ${m[1]}`);
  }
  for (const e of storageErrors(text)) errors.push(`${rel} : ${e}`);
  for (const d of decimalCounts(visibleText(text))) errors.push(`${rel} : compte décimal visible « ${d} »`);
}
if (!THEME_KEY || THEME_VALUES.length === 0) errors.push('SITE_THEME_STORAGE_KEY ou SITE_THEME_VALUES introuvable dans src/config.ts');
if (pages === 0) errors.push('aucune page HTML dans dist/');
if (errors.length) {
  console.error(errors.join('\n'));
  process.exit(1);
}
console.log(`dist/ : ${pages} pages contrôlées, aucun tag, mention Supercell partout, stockage limité à « ${THEME_KEY} » après clic, aucun compte décimal ni texte de l'ancienne méthode`);
