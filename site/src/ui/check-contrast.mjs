// Contrôle des contrastes du design system (DESIGN_SYSTEM.md §5) : lit tokens.css, résout les
// var(), calcule le rapport de contraste WCAG 2.x de chaque paire utilisée par les composants et
// vérifie qu'aucune valeur, écrite en hexadécimal comme le fait le minifieur, ne ressemble à un
// tag joueur (ARCHITECTURE §11.2). Usage : `node src/ui/check-contrast.mjs` depuis `site/`.
// Sortie non nulle si une paire est sous son seuil. Aucune dépendance.
import { readFileSync } from 'node:fs';

const css = readFileSync(new URL('./tokens.css', import.meta.url), 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '');
const tokens = {};
for (const m of css.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) if (!(m[1] in tokens)) tokens[m[1]] = m[2].trim();

const resolve = (v) => {
  for (let i = 0; i < 10 && /var\(/.test(v); i += 1) v = v.replace(/var\((--[\w-]+)\)/g, (_, k) => tokens[k] ?? '');
  return v;
};
function rgbOf(name) {
  const v = resolve(tokens[name] ?? '');
  const m = v.match(/^hsl\(\s*([\d.]+)\s+([\d.]+)%\s+([\d.]+)%\s*\)$/);
  if (!m) throw new Error(`${name} : valeur non hsl() « ${v} »`);
  const [h, s, l] = [Number(m[1]), Number(m[2]) / 100, Number(m[3]) / 100];
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1));
  return [f(0), f(8), f(4)].map((x) => Math.round(x * 255));
}
const lum = (c) => {
  const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const hex = (c) => `#${c.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
/** Couleur `fg` d'opacité `alpha` posée sur `bg`. */
const over = (fg, bg, alpha) => fg.map((v, i) => Math.round(alpha * v + (1 - alpha) * bg[i]));

const TEXT = 4.5;
const LARGE = 3; // gros texte (≥ 24 px, ou ≥ 18,66 px gras) et éléments graphiques
const surfaces = ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-surface-3', '--color-row-alt', '--color-row-hover'];
const pairs = [];
const add = (fg, bgs, min, usage) => { for (const bg of [bgs].flat()) pairs.push({ fg, bg, min, usage }); };

add('--color-text', [...surfaces, '--color-surface-brand', '--color-info-bg', '--color-warning-bg', '--color-error-bg'], TEXT, 'texte principal');
add('--color-text-muted', [...surfaces, '--color-surface-brand'], TEXT, 'texte secondaire, en-têtes de tableau, notes');
add('--color-link', [...surfaces, '--color-surface-brand'], TEXT, 'lien, summary');
add('--color-link-hover', ['--color-bg', '--color-surface-1', '--color-row-hover'], TEXT, 'lien survolé');
add('--color-text-on-accent', ['--color-accent', '--color-accent-hover'], TEXT, 'texte sur accent (lien d’évitement, bouton primaire)');
add('--color-accent', ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-surface-brand'], LARGE, 'accent graphique : soulignement de navigation active, marque, saison active');
add('--color-accent', ['--color-bg', '--color-surface-1'], TEXT, 'accent comme texte éventuel');
add('--color-focus', [...surfaces, '--color-surface-brand', '--color-accent'].filter((b) => b !== '--color-accent'), LARGE, 'anneau de focus');
// Bouton primaire et lien d'évitement : l'anneau (couleur texte) est décalé de 2 px, donc posé sur le
// fond de page et non sur l'accent : paire `--color-text` / surfaces, déjà contrôlée ci-dessus.
add('--color-border-strong', ['--color-bg', '--color-surface-1', '--color-surface-2'], LARGE, 'contour des contrôles (select, saison, badge)');
add('--color-info', ['--color-info-bg', '--color-bg'], LARGE, 'bordure bandeau info');
add('--color-warning', ['--color-warning-bg', '--color-bg'], LARGE, 'bordure bandeau avertissement');
add('--color-error', ['--color-error-bg', '--color-bg'], LARGE, 'bordure bandeau erreur');
add('--signal-rising', ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-row-alt', '--color-row-hover'], TEXT, 'symbole et bordure RISING');
add('--signal-falling', ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-row-alt', '--color-row-hover'], TEXT, 'symbole et bordure FALLING');
add('--signal-anomaly', ['--color-bg', '--color-surface-1', '--color-surface-2', '--color-row-alt', '--color-row-hover'], TEXT, 'symbole et bordure ANOMALY');
add('--chart-series-1', ['--chart-bg'], LARGE, 'courbe principale, points');
add('--chart-series-2', ['--chart-bg'], LARGE, 'courbe 7 j (tirets)');
add('--chart-zero', ['--chart-bg'], LARGE, 'ligne 0');
add('--chart-axis', ['--chart-bg'], TEXT, 'étiquettes d’axes');
add('--chart-marker', ['--chart-bg'], TEXT, 'repère et texte « reset »');

let failed = 0;
const rows = pairs.map(({ fg, bg, min, usage }) => {
  const r = ratio(rgbOf(fg), rgbOf(bg));
  const ok = r >= min;
  if (!ok) failed += 1;
  return `| \`${fg}\` | \`${bg}\` | ${r.toFixed(2)}:1 | ${min}:1 | ${ok ? 'oui' : 'NON'} | ${usage} |`;
});

// Paires calculées hors tokens simples : bande de Wilson (opacité) et courbes entre elles.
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
const TAG = /#[0289PYLQGRJCUV]{3,}/;
const tagLike = Object.keys(tokens).filter((k) => /^hsl\(/.test(resolve(tokens[k]))).filter((k) => {
  const h = hex(rgbOf(k));
  return TAG.test(h) || TAG.test(h.toUpperCase());
});

console.log('| Avant-plan | Fond | Contraste | Minimum | Conforme | Usage |');
console.log('|---|---|---|---|---|---|');
console.log(rows.join('\n'));
console.log(`\n${pairs.length + extra.length} paires, ${failed} sous le seuil ; valeurs ressemblant à un tag : ${tagLike.length ? tagLike.join(', ') : 'aucune'}`);
process.exit(failed || tagLike.length ? 1 : 0);
