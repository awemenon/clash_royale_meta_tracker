/**
 * M38 (GDD §10.4) : règles d'affichage. Les décisions (`display.*`, `ref_display`) sont prises
 * par `tracker.analyze` et lues dans le snapshot : aucun seuil n'est écrit dans le site.
 */
import { EMPTY, int, interval, pct, points, pointsInterval } from './format';
import type { CardRow, WindowStats } from './types';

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
  if (row.display.usage !== 'ok' || row.usage === null) {
    return { main: EMPTY, note: `volume insuffisant (n = ${int(window.decks)})` };
  }
  return { main: pct(row.usage), detail: interval(row.usage_ci) };
}

/** Le winrate (brut ou relatif) est-il affichable pour cette ligne ? */
export function winrateShown(display: CardRow['display']['winrate']): boolean {
  return display !== 'hidden';
}

/** M44 : écart à la référence « +1,2 pt [−0,8 ; +3,2] », affiché en premier. */
export function wrRelCell(row: Pick<CardRow, 'wr_rel' | 'wr_rel_ci' | 'games_wr'> & {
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
export function winrateCell(row: Pick<CardRow, 'winrate' | 'winrate_ci' | 'games_wr'> & {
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

/** M43 : « Winrate moyen d'un deck du segment : 55,0 % [54,0 – 56,0] » (n = …). */
export function referenceText(window: WindowStats): string {
  if (window.ref_display !== 'ok' || window.ref_wr === null) return `${EMPTY} (non publiée)`;
  return `${pct(window.ref_wr)} ${interval(window.ref_wr_ci)} (n = ${int(window.ref_games)})`;
}

/** Statut de la fenêtre (M35). */
export function windowStatus(window: WindowStats): string {
  const days = `${window.days_used} jour${window.days_used > 1 ? 's' : ''}`;
  return window.complete ? `complète (${days})` : `incomplète (${days} disponible${window.days_used > 1 ? 's' : ''})`;
}

/** Valeur triable d'une colonne de winrate : vide si non affichable (le tri ne révèle rien). */
export function shownOrNull(value: number | null, display: CardRow['display']['winrate']): number | null {
  return winrateShown(display) ? value : null;
}
