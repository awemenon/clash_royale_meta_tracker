import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

// D83 (1) : « n = … » ne se coupe jamais. Tout effectif « n = » affiché passe par `nEquals`
// (U+00A0 autour du « = »), aucun composant ni aucune page ne l'écrit avec des espaces normales.
const dirs = [new URL('./', import.meta.url), new URL('../pages/', import.meta.url)];

function astroFiles(dir: URL): URL[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    if (entry.isDirectory()) return astroFiles(new URL(`${entry.name}/`, dir));
    return entry.name.endsWith('.astro') ? [new URL(entry.name, dir)] : [];
  });
}

const files = dirs.flatMap(astroFiles);
/** Balisage et frontmatter sans le `<style>` ni les commentaires (seul le texte produit compte). */
const code = (url: URL) =>
  readFileSync(url, 'utf-8')
    .replace(/<style[\s\S]*?<\/style>/g, '')
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/^\s*\/\/.*$/gm, '');

describe('D83 (1) : « n = » insécable dans les composants et les pages', () => {
  it('les fichiers .astro sont bien trouvés (CardPage et SignalList compris)', () => {
    const names = files.map((f) => f.pathname.split('/').pop());
    expect(names).toContain('CardPage.astro');
    expect(names).toContain('SignalList.astro');
  });
  it.each(files.map((f) => [f.pathname.split('/src/')[1], f] as const))('%s : aucun « n = » à espaces normales', (_, url) => {
    expect(code(url)).not.toMatch(/\bn[ \t]*=[ \t]+(?:\$\{|\{|\d)/);
  });
  it('CardPage (S3) : « volume insuffisant » passe par nEquals', () => {
    expect(code(new URL('./CardPage.astro', import.meta.url))).toMatch(/volume insuffisant \(\$\{nEquals\(r\.decks\)\}\)/);
  });
  it('SignalList (S1) : l’effectif en rapport passe par nRatio (« n = < 1 / 1 203 », v2.15)', () => {
    const src = code(new URL('./SignalList.astro', import.meta.url));
    expect(src).toMatch(/\{nRatio\(s\.a1, s\.n1\)\}/);
    expect(src).not.toMatch(/nEquals\(s\.a1\)/);
  });
});
