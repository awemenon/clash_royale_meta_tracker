/**
 * M38 (GDD §10.4) : règles d'affichage. Les décisions (`display.*`, `ref_display`) sont prises
 * par `tracker.analyze` et lues dans le snapshot : aucun seuil n'est écrit dans le site.
 */
import { day, EMPTY, int, interval, pct, points, pointsInterval } from './format';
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
    return { main: EMPTY, note: `volume insuffisant (n = ${int(window.totals.decks)})` };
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
  if (!winrateShown(row.display)) return { main: EMPTY, detail: `n = ${int(row.games_wr)}` };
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
    return { main: EMPTY, detail: `n = ${int(row.games_wr)}` };
  }
  return {
    main: pct(row.winrate),
    detail: interval(row.winrate_ci),
    ...(row.display === 'low_confidence' ? { note: LOW_CONFIDENCE } : {}),
  };
}

/** M43 : « 55,0 % [54,0 – 56,0] (n = …) », règle M38 appliquée à la référence elle-même. */
export function referenceText(reference: Reference): string {
  if (reference.display === 'hidden' || reference.ref_wr === null) return `${EMPTY} (non publiée, n = ${int(reference.ref_wr_n)})`;
  const low = reference.display === 'low_confidence' ? `, ${LOW_CONFIDENCE}` : '';
  return `${pct(reference.ref_wr)} ${interval(reference.ref_wr_ci)} (n = ${int(reference.ref_wr_n)}${low})`;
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

/**
 * E6 (M35, M38) : sur S1, une fenêtre incomplète est signalée avec le nombre de jours utilisés ;
 * `null` si la fenêtre est complète. Ses valeurs restent affichées, mais ne portent ni delta ni signal.
 */
export function incompleteWindowNote(window: WindowStats): string | null {
  const { complete, days_used: used, length } = window.window;
  if (complete) return null;
  const of = length > 0 ? ` sur ${length}` : '';
  return `Fenêtre incomplète : ${used} jour${used > 1 ? 's' : ''} de données${of} ; ni delta ni signal sur cette fenêtre.`;
}
