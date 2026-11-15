/** Vue portée par l'URL (GDD §10.8) : `?segment=&window=&sort=&order=&signal=`. */
import type { Order } from './sort';
import type { SignalType, Snapshot } from './types';
import { SIGNAL_TYPES } from './signals';

export const SORT_KEYS = [
  'card',
  'usage',
  'delta',
  'wr_rel',
  'winrate',
  'games_wr',
  'appearances',
  'mirror_rate',
  'evo_share',
  'hero_share',
  'signal',
] as const;
export type SortKey = (typeof SORT_KEYS)[number];

export const DEFAULT_SORT: SortKey = 'usage';
export const DEFAULT_ORDER: Order = 'desc';

export interface View {
  segment: string;
  window: string;
  sort: SortKey;
  order: Order;
  signal: SignalType | null;
}

/** Segments du snapshot, du plus petit au plus grand (« 100 », « 500 », « 1000 »). */
export function segmentOrder(snapshot: Snapshot): string[] {
  return Object.keys(snapshot.segments).sort((a, b) => Number(a) - Number(b));
}

export function defaultView(snapshot: Snapshot): View {
  const segments = segmentOrder(snapshot);
  const segment = String(snapshot.thresholds.SITE_DEFAULT_SEGMENT);
  const window = String(snapshot.thresholds.SITE_DEFAULT_WINDOW);
  return {
    segment: segments.includes(segment) ? segment : segments.at(-1)!,
    window: snapshot.windows.includes(window) ? window : snapshot.windows[0]!,
    sort: DEFAULT_SORT,
    order: DEFAULT_ORDER,
    signal: null,
  };
}

/** Lit la vue dans une chaîne de requête ; toute valeur inconnue retombe sur le défaut. */
export function parseView(search: string, snapshot: Snapshot): View {
  const params = new URLSearchParams(search);
  const view = defaultView(snapshot);
  const segment = params.get('segment');
  const window = params.get('window');
  const sort = params.get('sort');
  const order = params.get('order');
  const signal = params.get('signal');
  if (segment && segmentOrder(snapshot).includes(segment)) view.segment = segment;
  if (window && snapshot.windows.includes(window)) view.window = window;
  if (sort && (SORT_KEYS as readonly string[]).includes(sort)) view.sort = sort as SortKey;
  if (order === 'asc' || order === 'desc') view.order = order;
  if (signal && (SIGNAL_TYPES as string[]).includes(signal)) view.signal = signal as SignalType;
  return view;
}

/** Chaîne de requête minimale : seules les valeurs différentes du défaut y figurent. */
export function viewQuery(view: View, snapshot: Snapshot): string {
  const base = defaultView(snapshot);
  const params = new URLSearchParams();
  if (view.segment !== base.segment) params.set('segment', view.segment);
  if (view.window !== base.window) params.set('window', view.window);
  if (view.sort !== base.sort || view.order !== base.order) {
    params.set('sort', view.sort);
    params.set('order', view.order);
  }
  if (view.signal) params.set('signal', view.signal);
  const text = params.toString();
  return text ? `?${text}` : '';
}

/**
 * S1 (`?segment=`) : segment demandé par l'URL s'il existe, sinon `fallback` (le défaut du snapshot).
 * Sert au chargement et au retour arrière (`popstate`, D64 (4)).
 */
export function segmentFromSearch(search: string, segments: readonly string[], fallback: string): string {
  const segment = new URLSearchParams(search).get('segment');
  return segment && segments.includes(segment) ? segment : fallback;
}

/** S1 : chaîne de requête après un choix de segment (les autres paramètres sont gardés). */
export function withSegment(search: string, segment: string): string {
  const params = new URLSearchParams(search);
  params.set('segment', segment);
  return `?${params.toString()}`;
}
