/** Sélection et ordre des signaux (M39, M40, S1, S2, S3) : filtres et tris, aucun calcul. */
import { sortBy } from './sort';
import type { SegmentKey, Signal, SignalType, Snapshot, WinrateDisplay } from './types';

export const SIGNAL_TYPES: SignalType[] = ['RISING', 'FALLING', 'ANOMALY'];
/** M39 : fenêtre montrée en priorité, puis la fenêtre de repli. */
export const PREFERRED_WINDOW = 7;
export const FALLBACK_WINDOW = 3;

export const SIGNAL_LABELS: Record<SignalType, { symbol: string; text: string }> = {
  RISING: { symbol: '▲', text: 'monte' },
  FALLING: { symbol: '▼', text: 'chute' },
  ANOMALY: { symbol: '◆', text: 'rupture d’un jour' },
};

/**
 * M42 : signaux publiables du snapshot. Un jour invalide (`day_valid = false`) n'en a aucun, même
 * si la liste du snapshot en contient (B6) ; `analyze` la vide déjà (ARCHITECTURE §11.7), le site
 * ne s'en remet plus à lui.
 */
export function daySignals(snapshot: Pick<Snapshot, 'day_valid' | 'signals'>): Signal[] {
  return snapshot.day_valid ? snapshot.signals : [];
}

const signalKey = (s: Signal) => `${String(s.segment).padStart(6, '0')}:${s.window}:${s.card_id}`;

/**
 * S1 : signaux d'un type, triés par |z| décroissant, limités à `max` (SITE_SIGNALS_MAX). Un `z`
 * vide (ANOMALY d'une carte nouvelle) va en fin de liste.
 */
export function topSignals(signals: readonly Signal[], type: SignalType, max: number): Signal[] {
  const ofType = signals.filter((s) => s.type === type);
  return sortBy(ofType, (s) => (s.z === null ? null : Math.abs(s.z)), 'desc', signalKey).slice(0, max);
}

export interface ShownSignals {
  signals: Signal[];
  contradictory: boolean;
}

/**
 * M39, affichage pour un couple (carte, segment) : le signal de 7 j s'il existe, sinon celui de
 * 3 j ; s'ils sont de types opposés, les deux, marqués contradictoires. Les ANOMALY s'ajoutent.
 */
export function shownSignals(signals: readonly Signal[], cardId: number, segment: SegmentKey): ShownSignals {
  const mine = signals.filter((s) => s.card_id === cardId && String(s.segment) === segment);
  const trend = (w: number) => mine.find((s) => s.type !== 'ANOMALY' && s.window === w);
  const long = trend(PREFERRED_WINDOW);
  const short = trend(FALLBACK_WINDOW);
  const anomalies = mine.filter((s) => s.type === 'ANOMALY');
  if (long && short && long.type !== short.type) {
    return { signals: [long, short, ...anomalies], contradictory: true };
  }
  const chosen = long ?? short;
  return { signals: chosen ? [chosen, ...anomalies] : anomalies, contradictory: false };
}

/**
 * M38 pour le contexte d'un signal : `analyze` le vide sous `WINRATE_MIN_GAMES` ; sinon la marque
 * est celle de la ligne de la carte dans la même fenêtre du snapshot (même effectif).
 */
export function signalDisplay(snapshot: Snapshot, s: Signal): WinrateDisplay {
  if (s.games_wr === null || s.winrate === null) return 'hidden';
  const row = snapshot.segments[String(s.segment)]?.windows[String(s.window)]?.cards.find((c) => c.card_id === s.card_id);
  return row?.display.winrate ?? 'shown';
}
