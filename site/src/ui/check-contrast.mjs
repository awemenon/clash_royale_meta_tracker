// Contrôle des contrastes du design system (DESIGN_SYSTEM.md §5), pour les DEUX thèmes (D77) :
// lit tokens.css, résout les var(), calcule le rapport de contraste WCAG 2.x de chaque paire utilisée
// par les composants, vérifie que le bloc clair `[data-theme='light']` et sa copie sans JavaScript
// (`@media (prefers-color-scheme: light)`) sont identiques, et qu'aucune valeur, écrite en
// hexadécimal comme le fait le minifieur, ne ressemble à un tag joueur (ARCHITECTURE §11.2).
// Usage : `node src/ui/check-contrast.mjs` depuis `site/` (option `--theme=dark|light` pour un seul
// thème). Sortie non nulle si une paire est sous son seuil. Aucune dépendance.
import { readFileSync } from 'node:fs';

const css = readFileSync(new URL('./tokens.css', import.meta.url), 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '');

// Règles feuilles `sélecteur { déclarations }` (les @media englobants sont ignorés sauf le clair).
const rules = [];
for (const m of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
  const before = css.slice(0, m.index);
  const media = /@media\s*([^{}]*)\{\s*$/.exec(before)?.[1]?.trim() ?? '';
  rules.push({ selector: m[1].replace(/@media[^{]*$/, '').trim().replace(/\s+/g, ' '), media, body: m[2] });
}
const decls = (body) => Object.fromEntries([...body.matchAll(/(--[\w-]+|color-scheme)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
const norm = (body) => JSON.stringify(decls(body));

const base = {};
for (const r of rules) if (r.selector === ':root' && !r.media) for (const [k, v] of Object.entries(decls(r.body))) if (!(k in base)) base[k] = v;
const darkRule = rules.find((r) => r.selector === ":root, [data-theme='dark']" && !r.media);
const lightRule = rules.find((r) => r.selector === "[data-theme='light']" && !r.media);
const lightMedia = rules.find((r) => r.selector === ":root:not([data-theme='dark'])" && /prefers-color-scheme:\s*light/.test(r.media));
const structural = [];
if (!darkRule) structural.push('bloc sombre `:root, [data-theme=\'dark\']` introuvable');
if (!lightRule) structural.push('bloc clair `[data-theme=\'light\']` introuvable');
if (!lightMedia) structural.push('bloc clair sans JavaScript (`@media (prefers-color-scheme: light)` + `:root:not([data-theme=\'dark\'])`) introuvable');
if (lightRule && lightMedia && norm(lightRule.body) !== norm(lightMedia.body)) structural.push('le bloc clair et sa copie @media diffèrent');
const darkTokens = { ...base, ...decls(darkRule?.body ?? '') };
const THEMES = {
  dark: darkTokens,
  light: { ...darkTokens, ...decls(lightRule?.body ?? '') },
};
if (THEMES.dark['color-scheme'] !== 'dark') structural.push('color-scheme: dark absent du thème sombre');
if (THEMES.light['color-scheme'] !== 'light') structural.push('color-scheme: light absent du thème clair');

const lum = (c) => {
  const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const hex = (c) => `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
/** Couleur `fg` d'opacité `alpha` posée sur `bg`. */
const over = (fg, bg, alpha) => fg.map((v, i) => Math.round(alpha * v + (1 - alpha) * bg[i]));

function themeTools(tokens) {
  const resolve = (v) => {
    for (let i = 0; i < 10 && /var\(/.test(v); i += 1) v = v.replace(/var\((--[\w-]+)\)/g, (_, k) => tokens[k] ?? '');
    return v;
  };
  const rgbOf = (name) => {
    const v = resolve(tokens[name] ?? '');
    const m = v.match(/^hsl\(\s*([\d.]+)\s+([\d.]+)%\s+([\d.]+)%\s*\)$/);
    if (!m) throw new Error(`${name} : valeur non hsl() « ${v} »`);
    const [h, s, l] = [Number(m[1]), Number(m[2]) / 100, Number(m[3]) / 100];
    const k = (n) => (n + h / 30) % 12;
    const a = s * Math.min(l, 1 - l);
    const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1));
    return [f(0), f(8), f(4)].map((x) => Math.round(x * 255));
  };
  return { resolve, rgbOf };
}

const TEXT = 4.5;
const LARGE = 3; // gros texte (≥ 24 px, ou ≥ 18,66 px gras) et éléments graphiques
const DISTINCT = 1.5; // deux couleurs de rôles différents à ne pas confondre entre elles (D81 : accent ≠ avertissement)
const surfaces = ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-surface-3', '--color-row-alt', '--color-row-hover'];
const signalBgs = ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-row-alt', '--color-row-hover'];
const pairs = [];
const add = (fg, bgs, min, usage) => { for (const bg of [bgs].flat()) pairs.push({ fg, bg, min, usage }); };

add('--color-text', [...surfaces, '--color-info-bg', '--color-warning-bg', '--color-error-bg'], TEXT, 'texte principal');
add('--color-text-muted', surfaces, TEXT, 'texte secondaire, en-têtes de tableau, notes');
add('--color-link', surfaces, TEXT, 'lien, summary');
add('--color-link-hover', ['--color-bg', '--color-surface-1', '--color-row-hover'], TEXT, 'lien survolé');
add('--color-text-on-accent', ['--color-accent-fill', '--color-accent-hover'], TEXT, 'texte sur accent (lien d’évitement, bouton primaire)');
add('--color-accent', ['--color-bg', '--color-surface-1', '--color-surface-2'], LARGE, 'accent graphique : saison active');
add('--color-accent', ['--color-bg', '--color-surface-1'], TEXT, 'accent comme texte éventuel');
add('--color-focus', surfaces, LARGE, 'anneau de focus (page)');
add('--color-accent-fill', ['--color-surface-brand'], LARGE, 'lien d’évitement posé sur l’en-tête');
// Bouton primaire : l'anneau (couleur texte) est décalé de 2 px, donc posé sur le fond de page :
// paire `--color-text` / surfaces, déjà contrôlée ci-dessus.
add('--color-border-strong', ['--color-bg', '--color-surface-1', '--color-surface-2'], LARGE, 'contour des contrôles (select, saison, badge)');
// Repli d'icône de carte (v1.3, D86 (2)) : décoratif (le nom est écrit à côté), contrôlé quand même
// comme élément graphique pour que la silhouette se lise dans les deux thèmes.
add('--color-icon-fallback-mark', ['--color-icon-fallback-bg'], LARGE, 'repli d’icône : silhouette sur le fond du repli');
// En-tête bleu roi (marque, navigation, bouton de thème).
add('--color-header-text', ['--color-surface-brand', '--color-header-hover', '--color-surface-brand-strong'], TEXT, 'en-tête : marque, page active, bouton de thème (normal, survol, appuyé)');
add('--color-header-text-muted', ['--color-surface-brand'], TEXT, 'en-tête : liens de navigation');
add('--color-header-accent', ['--color-surface-brand'], LARGE, 'en-tête : pastille de marque, soulignement de la page active');
add('--color-header-focus', ['--color-surface-brand', '--color-header-hover'], LARGE, 'en-tête : anneau de focus');
add('--color-header-text', ['--color-surface-brand'], LARGE, 'anneau du lien d’évitement (sur l’en-tête)');
add('--color-header-border', ['--color-surface-brand'], LARGE, 'en-tête : contour du bouton de thème, survol de navigation');
add('--color-info', ['--color-info-bg', '--color-bg'], LARGE, 'bordure bandeau info');
add('--color-warning', ['--color-warning-bg', '--color-bg'], LARGE, 'bordure bandeau avertissement');
add('--color-error', ['--color-error-bg', '--color-bg'], LARGE, 'bordure bandeau erreur');
add('--color-text-muted', ['--color-info-bg', '--color-warning-bg', '--color-error-bg'], TEXT, 'texte secondaire dans un bandeau');
// Rôles à distinguer (D81, retour R4 du QA) : l'accent « à toucher » ne doit pas se lire comme
// l'avertissement (en plus de teintes écartées : 36 / 52 en sombre, 30 / 50 en clair).
add('--color-warning', ['--color-accent', '--color-focus', '--color-accent-fill'], DISTINCT, 'avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement)');
add('--signal-rising', signalBgs, TEXT, 'symbole et bordure RISING');
add('--signal-falling', signalBgs, TEXT, 'symbole et bordure FALLING');
add('--signal-anomaly', signalBgs, TEXT, 'symbole et bordure ANOMALY');
// v1.5 (M47, M48) : champ de recherche en erreur (contour) ; ligne de signal de S1 survolée.
add('--color-error', ['--color-surface-2'], LARGE, 'contour du champ de recherche en erreur (aria-invalid)');
add('--color-link-hover', ['--color-surface-2'], TEXT, 'commande « Chiffres » d’une ligne de signal appuyée');
add('--color-link', ['--color-surface-2'], TEXT, 'commande « Chiffres » d’une ligne de signal appuyée (repos)');
add('--chart-series-1', ['--chart-bg'], LARGE, 'courbe principale, points');
add('--chart-series-2', ['--chart-bg'], LARGE, 'courbe 7 j (tirets)');
add('--chart-zero', ['--chart-bg'], LARGE, 'ligne 0');
add('--chart-axis', ['--chart-bg'], TEXT, 'étiquettes d’axes');
add('--chart-marker', ['--chart-bg'], TEXT, 'repère et texte « reset »');

const TAG = /#[0289PYLQGRJCUV]{3,}/;
const only = process.argv.find((a) => a.startsWith('--theme='))?.slice(8);
let failed = 0;
const tagLike = new Set();
for (const [theme, tokens] of Object.entries(THEMES)) {
  if (only && only !== theme) continue;
  const { resolve, rgbOf } = themeTools(tokens);
  const rows = pairs.map(({ fg, bg, min, usage }) => {
    const r = ratio(rgbOf(fg), rgbOf(bg));
    const ok = r >= min;
    if (!ok) failed += 1;
    return `| \`${fg}\` | \`${bg}\` | ${r.toFixed(2)}:1 | ${min}:1 | ${ok ? 'oui' : 'NON'} | ${usage} |`;
  });
  // Paires calculées hors tokens simples : bande de Wilson (opacité) et séries entre elles.
  const alpha = Number(resolve(tokens['--chart-band-opacity']));
  const bandOn = over(rgbOf('--chart-series-1'), rgbOf('--chart-bg'), alpha);
  const extra = [
    ['courbe principale sur la bande de Wilson', ratio(rgbOf('--chart-series-1'), bandOn), LARGE],
    ['courbe 7 j sur la bande de Wilson', ratio(rgbOf('--chart-series-2'), bandOn), LARGE],
    ['étiquette d’axe sur la bande (cas extrême)', ratio(rgbOf('--chart-axis'), bandOn), TEXT],
  ];
  for (const [usage, r, min] of extra) {
    const ok = r >= min;
    if (!ok) failed += 1;
    rows.push(`| (composée) | (composée) | ${r.toFixed(2)}:1 | ${min}:1 | ${ok ? 'oui' : 'NON'} | ${usage} |`);
  }
  // Ressemblance de tag : le minifieur écrit les couleurs en hexadécimal minuscule ; le contrôle de
  // dist/ est sensible à la casse, mais on vérifie aussi la forme majuscule par prudence.
  for (const k of Object.keys(tokens)) {
    if (!/^hsl\(\s*[\d.]+\s+[\d.]+%\s+[\d.]+%\s*\)$/.test(resolve(tokens[k]))) continue;
    const h = hex(rgbOf(k));
    if (TAG.test(h) || TAG.test(h.toUpperCase())) tagLike.add(`${k} (${h})`);
  }
  console.log(`\n### Thème ${theme === 'dark' ? 'sombre' : 'clair'}\n`);
  console.log('| Avant-plan | Fond | Contraste | Minimum | Conforme | Usage |');
  console.log('|---|---|---|---|---|---|');
  console.log(rows.join('\n'));
  console.log(`\n${rows.length} paires (${theme}), ${rows.filter((r) => r.includes('| NON |')).length} sous le seuil`);
}
// Valeurs hsl() avec opacité (ombres) : contrôle de tag sur les primitives et les tokens complets.
for (const s of structural) console.error(`Structure : ${s}`);
console.log(`\nTotal : ${failed} paire(s) sous le seuil ; valeurs ressemblant à un tag : ${tagLike.size ? [...tagLike].join(', ') : 'aucune'} ; structure des thèmes : ${structural.length ? 'NON conforme' : 'conforme (bloc clair = copie @media)'}`);
process.exit(failed || tagLike.size || structural.length ? 1 : 0);
