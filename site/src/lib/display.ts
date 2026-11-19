/**
 * M38 (GDD §10.4) : règles d'affichage. Les décisions (`display.*`, `ref_display`) sont prises
 * par `tracker.analyze` et lues dans le snapshot : aucun seuil n'est écrit dans le site.
 */
import { day, dayRanges, EMPTY, interval, nEquals, pct, points, pointsInterval } from './format';
import type { CardDisplay, CardRow, Interval, Reference, WindowStats } from './types';

export interface Cell {
  /** Texte principal (valeur ou « — »). */
  main: string;
  /** Intervalle ou précision, affiché à côté en plus petit. */
  detail?: string;
  /** Mention qualitative (« faible confiance », « référence globale »…). */
  note?: string;
}

export const LOW_CONFIDENCE = 'faible confiance';
export const GLOBAL_REFERENCE = 'référence globale';

/** Usage + intervalle, ou « volume insuffisant (n = …) ». */
export function usageCell(row: CardRow, window: WindowStats): Cell {
  if (row.display.usage !== 'shown' || row.usage === null) {
    return { main: EMPTY, note: `volume insuffisant (${nEquals(window.totals.decks)})` };
  }
  return { main: pct(row.usage), detail: interval(row.usage_ci) };
}

/** Le winrate (brut ou relatif) est-il affichable pour cette ligne ? */
export function winrateShown(display: CardDisplay['winrate']): boolean {
  return display !== 'hidden';
}

/** M44 : écart à la référence « +1,2 pt [−0,8 ; +3,2] », affiché en premier. */
export function wrRelCell(row: { wr_rel: number | null; wr_rel_ci: Interval | null; games_wr: number | null } & {
  display: CardRow['display']['winrate'];
  ref_stratified?: boolean | null;
}): Cell {
  if (!winrateShown(row.display)) return { main: EMPTY, detail: nEquals(row.games_wr) };
  if (row.wr_rel === null) return { main: EMPTY };
  const notes = [];
  if (row.display === 'low_confidence') notes.push(LOW_CONFIDENCE);
  if (row.ref_stratified === false) notes.push(GLOBAL_REFERENCE);
  return {
    main: points(row.wr_rel),
    detail: pointsInterval(row.wr_rel_ci),
    ...(notes.length ? { note: notes.join(', ') } : {}),
  };
}

/** Winrate brut (secondaire), avec intervalle, ou « — » avec n. */
export function winrateCell(row: { winrate: number | null; winrate_ci: Interval | null; games_wr: number | null } & {
  display: CardRow['display']['winrate'];
}): Cell {
  if (!winrateShown(row.display) || row.winrate === null) {
    return { main: EMPTY, detail: nEquals(row.games_wr) };
  }
  return {
    main: pct(row.winrate),
    detail: interval(row.winrate_ci),
    ...(row.display === 'low_confidence' ? { note: LOW_CONFIDENCE } : {}),
  };
}

/** M43 : « 55,0 % [54,0 – 56,0] (n = …) », règle M38 appliquée à la référence elle-même. */
export function referenceText(reference: Reference): string {
  if (reference.display === 'hidden' || reference.ref_wr === null) return `${EMPTY} (non publiée, ${nEquals(reference.ref_wr_n)})`;
  const low = reference.display === 'low_confidence' ? `, ${LOW_CONFIDENCE}` : '';
  return `${pct(reference.ref_wr)} ${interval(reference.ref_wr_ci)} (${nEquals(reference.ref_wr_n)}${low})`;
}

/** M33 : « 60,0 % des decks face à un adversaire hors segment ». */
export function unrankedText(window: WindowStats): string {
  const share = window.totals.unranked_share;
  return share === null ? `${EMPTY} (non publié)` : `${pct(share)} des decks face à un adversaire hors segment`;
}

/** Statut de la fenêtre (M35), avec les jours invalides exclus. */
export function windowStatus(window: WindowStats): string {
  const { complete, days_used: used, days_invalid: invalid } = window.window;
  const days = `${used} jour${used > 1 ? 's' : ''}`;
  const base = complete ? `complète (${days})` : `incomplète (${days} disponible${used > 1 ? 's' : ''})`;
  if (!invalid.length) return base;
  return `${base}, ${invalid.length} jour${invalid.length > 1 ? 's' : ''} invalide${invalid.length > 1 ? 's' : ''} exclu${invalid.length > 1 ? 's' : ''} (${invalid.map(day).join(', ')})`;
}

/** Valeur triable d'une colonne de winrate : vide si non affichable (le tri ne révèle rien). */
export function shownOrNull(value: number | null, display: CardDisplay['winrate']): number | null {
  return winrateShown(display) ? value : null;
}

/** S1 (v2.7, E6) : « Fenêtre : {statut} », toujours affiché à côté de la référence (M35). */
export function windowStatusLine(window: WindowStats): string {
  return `Fenêtre : ${windowStatus(window)}`;
}

/**
 * H1 (S3, §10.8 v2.15, texte exact) : jours de l'historique des signaux sans données (sans
 * snapshot, ou snapshot d'une autre méthode), regroupés en plages ; `null` (phrase omise) si aucun
 * jour ne manque.
 */
export function historyNoDataText(isoDays: readonly string[]): string | null {
  return isoDays.length > 0 ? `Pas de données : ${dayRanges(isoDays)}.` : null;
}

/** H2 (S3, §10.8 v2.15, texte exact) : série de la saison du snapshot du jour d'une autre méthode. */
export const SERIES_OTHER_METHOD_TEXT =
  'Pas de données : la série de cette saison a été calculée avec une autre méthode de comptage que les chiffres du jour.';

/** Noms lisibles des méthodes de comptage connues (`CARD_STATS_METHOD`, M41). */
export const METHOD_NAMES: Readonly<Record<string, string>> = {
  player_weight_v1: 'pondération par joueur',
  recent_cap_v1: 'sans pondération, seules les dernières parties de chaque joueur et de chaque jour comptent',
};

/**
 * Q54 (b), D115 : une série d'une **saison passée** calculée avec une autre méthode que le snapshot
 * du jour est tracée avec sa propre méthode, accompagnée de cette phrase qui la nomme. Texte
 * **provisoire** (la spec le fixera) : « Méthode de comptage de cette saison : {nom} (`{clé}`),
 * différente de celle des chiffres du jour. » ; une méthode inconnue n'est nommée que par sa clé.
 */
export function seasonMethodText(method: string): string {
  const name = METHOD_NAMES[method];
  const label = name ? `${name} (\`${method}\`)` : `\`${method}\``;
  return `Méthode de comptage de cette saison : ${label}, différente de celle des chiffres du jour.`;
}
