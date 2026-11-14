/** Sélection et ordre des signaux (M39, M40, S1, S2) : filtres et tris, aucun calcul. */
import { sortBy } from './sort';
import type { SegmentKey, Signal, SignalType } from './types';

export const SIGNAL_TYPES: SignalType[] = ['RISING', 'FALLING', 'ANOMALY'];
/** M39 : fenêtre montrée en priorité, puis la fenêtre de repli. */
export const PREFERRED_WINDOW = 7;
export const FALLBACK_WINDOW = 3;

export const SIGNAL_LABELS: Record<SignalType, { symbol: string; text: string }> = {
  RISING: { symbol: '▲', text: 'monte' },
  FALLING: { symbol: '▼', text: 'chute' },
  ANOMALY: { symbol: '◆', text: 'rupture d’un jour' },
};

/** S1 : signaux d'un type, triés par |z| décroissant, limités à `max` (SITE_SIGNALS_MAX). */
export function topSignals(signals: readonly Signal[], type: SignalType, max: number): Signal[] {
  const ofType = signals.filter((s) => s.type === type);
  return sortBy(ofType, (s) => Math.abs(s.z), 'desc', (s) => `${s.segment}:${s.window}:${s.card_id}`).slice(0, max);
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
  const mine = signals.filter((s) => s.card_id === cardId && s.segment === segment);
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
