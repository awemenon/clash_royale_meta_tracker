/**
 * S2 : colonnes du tableau des cartes, partagées par le rendu du build et l'îlot du navigateur.
 * Ordre du GDD §10.8 (v2.5) : carte, usage, delta, écart à la référence, winrate brut, games_wr,
 * apparitions, miroir, évolution, héros, signal du jour.
 */
import { shownOrNull, usageCell, winrateCell, wrRelCell, type Cell } from './display';
import { EMPTY, int, pct, points, segmentLabel, windowLabel } from './format';
import { shownSignals, SIGNAL_LABELS } from './signals';
import { sortBy, type Order } from './sort';
import type { CardRow, Signal, Snapshot, WindowStats } from './types';
import type { SortKey, View } from './view';

export interface Context {
  snapshot: Snapshot;
  window: WindowStats;
  segment: string;
  names: Map<number, string>;
}

export interface Column {
  key: SortKey;
  label: string;
  /** Tri initial au premier clic : décroissant pour les nombres, croissant pour le nom. */
  firstOrder: Order;
  cell: (row: CardRow, ctx: Context) => Cell;
  value: (row: CardRow, ctx: Context) => number | string | null;
}

function signalCell(row: CardRow, ctx: Context): Cell {
  const shown = shownSignals(ctx.snapshot.signals, row.card_id, ctx.segment);
  if (!shown.signals.length) return { main: '' };
  const main = shown.signals
    .map((s) => `${SIGNAL_LABELS[s.type].symbol} ${s.type} (${windowLabel(s.window)})`)
    .join(' · ');
  return { main, ...(shown.contradictory ? { note: 'contradictoires' } : {}) };
}

function strongestZ(row: CardRow, ctx: Context): number | null {
  const shown = shownSignals(ctx.snapshot.signals, row.card_id, ctx.segment).signals;
  return shown.length ? Math.max(...shown.map((s: Signal) => Math.abs(s.z))) : null;
}

const plain = (text: string): Cell => ({ main: text });

export const COLUMNS: Column[] = [
  {
    key: 'card', label: 'Carte', firstOrder: 'asc',
    cell: (row, ctx) => plain(cardName(ctx.names, row.card_id)),
    value: (row, ctx) => cardName(ctx.names, row.card_id),
  },
  {
    key: 'usage', label: 'Usage', firstOrder: 'desc',
    cell: (row, ctx) => usageCell(row, ctx.window),
    value: (row) => (row.display.usage === 'ok' ? row.usage : null),
  },
  {
    key: 'delta', label: 'Delta', firstOrder: 'desc',
    cell: (row) => plain(points(row.delta)),
    value: (row) => row.delta,
  },
  {
    key: 'wr_rel', label: 'Écart à la référence', firstOrder: 'desc',
    cell: (row) => wrRelCell({ ...row, display: row.display.winrate }),
    value: (row) => shownOrNull(row.wr_rel, row.display.winrate),
  },
  {
    key: 'winrate', label: 'Winrate brut', firstOrder: 'desc',
    cell: (row) => winrateCell({ ...row, display: row.display.winrate }),
    value: (row) => shownOrNull(row.winrate, row.display.winrate),
  },
  {
    key: 'games_wr', label: 'Parties (winrate)', firstOrder: 'desc',
    cell: (row) => plain(int(row.games_wr)),
    value: (row) => row.games_wr,
  },
  {
    key: 'appearances', label: 'Apparitions', firstOrder: 'desc',
    cell: (row) => plain(int(row.appearances)),
    value: (row) => row.appearances,
  },
  {
    key: 'mirror_rate', label: 'Miroirs', firstOrder: 'desc',
    cell: (row) => plain(pct(row.mirror_rate)),
    value: (row) => row.mirror_rate,
  },
  {
    key: 'evo_share', label: 'Part évolution', firstOrder: 'desc',
    cell: (row) => plain(pct(row.evo_share)),
    value: (row) => row.evo_share,
  },
  {
    key: 'hero_share', label: 'Part héros', firstOrder: 'desc',
    cell: (row) => plain(pct(row.hero_share)),
    value: (row) => row.hero_share,
  },
  {
    key: 'signal', label: 'Signal du jour', firstOrder: 'desc',
    cell: signalCell,
    value: strongestZ,
  },
];

export function cardName(names: Map<number, string>, id: number): string {
  return names.get(id) ?? `Carte ${id}`;
}

export function nameMap(snapshot: Snapshot): Map<number, string> {
  return new Map(snapshot.cards.map((c) => [c.id, c.name]));
}

export function iconMap(snapshot: Snapshot): Map<number, string | null> {
  return new Map(snapshot.cards.map((c) => [c.id, c.icon]));
}

/** Lignes de la vue : filtre (apparition > 0, signal éventuel) puis tri, valeurs vides en fin. */
export function viewRows(snapshot: Snapshot, view: View): { ctx: Context; rows: CardRow[] } {
  const window = snapshot.segments[view.segment]!.windows[view.window]!;
  const ctx: Context = { snapshot, window, segment: view.segment, names: nameMap(snapshot) };
  let rows = window.rows.filter((r) => r.appearances > 0);
  if (view.signal) {
    const wanted = view.signal;
    rows = rows.filter((r) => shownSignals(snapshot.signals, r.card_id, view.segment).signals.some((s) => s.type === wanted));
  }
  const column = COLUMNS.find((c) => c.key === view.sort) ?? COLUMNS[1]!;
  const sorted = sortBy(rows, (r) => column.value(r, ctx), view.order, (r) => cardName(ctx.names, r.card_id));
  return { ctx, rows: sorted };
}

export function viewCaption(view: View): string {
  return `Cartes, ${segmentLabel(view.segment)}, fenêtre ${windowLabel(view.window)}`;
}

export { EMPTY };
