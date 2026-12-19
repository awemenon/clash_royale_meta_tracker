// Contrôles du texte visible de dist/ (GDD §10.8, §10.9 v2.13), utilisés par check-dist.mjs et
// testés par test/dist-text.test.ts.

/** Texte visible d'une page : sans scripts, styles, balises ni valeurs du tableau des seuils de S4. */
export function visibleText(html) {
  return html
    .replace(/<script[\s\S]*?<\/script>/g, '')
    .replace(/<style[\s\S]*?<\/style>/g, '')
    .replace(/<td data-threshold[^>]*>[^<]*<\/td>/g, '')
    .replace(/<[^>]+>/g, '')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&');
}

/**
 * Nombre décimal hors fraction mise en forme : un compte pondéré s'affiche tronqué à l'entier,
 * donc tout nombre à virgule ou à point qui n'est ni un pourcentage, ni des points, ni une borne
 * d'intervalle « [a – b] » / « [a ; b] », ni une valeur de seuil citée avec sa clé (« 1.96 (CI_Z) »),
 * ni une mesure de qualité citée avec sa clé et son seuil dans un motif de jour invalide
 * (« COVERAGE_MIN: coverage_min=0.000 < 0.9 ») est un compte décimal visible.
 */
const DECIMAL = /(?<![\d.,[−+-])(?<![a-z_]=)(?<![a-z_]=\d[\d.]* [<>] )\d[\d ]*[.,]\d+(?![\d.,]*(?: (?:%|pt)| – |\]| ; | \([A-Z][A-Z0-9_]*\)))/g;

export function decimalCounts(text) {
  return [...text.matchAll(DECIMAL)].map((m) => text.slice(Math.max(0, m.index - 30), m.index + m[0].length).trim());
}

/** Textes de l'ancienne méthode (M30 avant D108) : interdits sur le site (§10.9 « S4, pondération »). */
export const OLD_METHOD = /plafond|les plus récents/i;
