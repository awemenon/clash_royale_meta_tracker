// Contrôles de dist/ après `astro build` (ARCHITECTURE §11.2, GDD §10.8) :
// 1. aucun motif de tag joueur `#[0289PYLQGRJCUV]{3,}` dans aucun fichier ;
// 2. chaque page HTML porte la mention Supercell (S5), le bloc de fraîcheur (M42) et lang="fr" ;
// 3. aucun script tiers (traceur) : tout <script src> est local.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

const DIST = new URL('../dist/', import.meta.url).pathname;
const TAG = /#[0289PYLQGRJCUV]{3,}/;
const SUPERCELL = 'This content is not affiliated with, endorsed, sponsored, or specifically approved by Supercell';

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
  if (!rel.endsWith('.html')) continue;
  pages += 1;
  if (!text.includes(SUPERCELL)) errors.push(`${rel} : mention Supercell absente`);
  if (!text.includes('Données jusqu')) errors.push(`${rel} : bloc de fraîcheur absent`);
  if (!text.includes('<html lang="fr"')) errors.push(`${rel} : lang="fr" absent`);
  for (const m of text.matchAll(/<script[^>]*\ssrc="([^"]+)"/g)) {
    if (/^(https?:)?\/\//.test(m[1])) errors.push(`${rel} : script externe ${m[1]}`);
  }
}
if (pages === 0) errors.push('aucune page HTML dans dist/');
if (errors.length) {
  console.error(errors.join('\n'));
  process.exit(1);
}
console.log(`dist/ : ${pages} pages contrôlées, aucun tag, mention Supercell partout`);
