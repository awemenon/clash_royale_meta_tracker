/** Vue portée par l'URL (GDD §10.8, M48) : `?segment=&window=&sort=&order=&signal=&q=`. */
import { validQuery } from './search';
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
  /** M48 : recherche valide (valeur affichée), `null` sans recherche. */
  q: string | null;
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
    q: null,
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
  view.q = validQuery(params.get('q'));
  return view;
}

/**
 * Chaîne de requête minimale : seules les valeurs différentes du défaut y figurent ; `q` (M48)
 * seulement si une recherche valide est active, en dernier, encodée par `URLSearchParams`.
 */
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
  if (view.q) params.set('q', view.q);
  const text = params.toString();
  return text ? `?${text}` : '';
}
