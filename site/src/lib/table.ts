/**
 * S2 : colonnes du tableau des cartes, partagées par le rendu du build et l'îlot du navigateur.
 * Ordre du GDD §10.8 (v2.5) : carte, usage, delta, écart à la référence, winrate brut, games_wr,
 * apparitions, miroir, évolution, héros, signal du jour.
 */
import { shownOrNull, usageCell, winrateCell, wrRelCell, type Cell } from './display';
import { EMPTY, int, pct, points, segmentLabel, windowLabel } from './format';
import { matches } from './search';
import { daySignals, shownSignals, SIGNAL_LABELS } from './signals';
import { sortBy, type Order } from './sort';
import type { CardRow, Signal, SignalType, Snapshot, WindowStats } from './types';
import { defaultView, type SortKey, type View } from './view';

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
  const shown = shownSignals(daySignals(ctx.snapshot), row.card_id, ctx.segment);
  if (!shown.signals.length) return { main: '' };
  const main = shown.signals
    .map((s) => `${SIGNAL_LABELS[s.type].symbol} ${s.type} (${windowLabel(s.window)})`)
    .join(' · ');
  return { main, ...(shown.contradictory ? { note: 'contradictoires' } : {}) };
}

function strongestZ(row: CardRow, ctx: Context): number | null {
  const shown = shownSignals(daySignals(ctx.snapshot), row.card_id, ctx.segment).signals;
  if (!shown.length) return null;
  // Un signal sans z (ANOMALY d'une carte nouvelle) se classe après ceux qui en ont un.
  return Math.max(...shown.map((s: Signal) => (s.z === null ? 0 : Math.abs(s.z))));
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
    value: (row) => (row.display.usage === 'shown' ? row.usage : null),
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
  return new Map(Object.entries(snapshot.cards).flatMap(([id, c]) => (c.name ? [[Number(id), c.name] as const] : [])));
}

export function iconMap(snapshot: Snapshot): Map<number, string | null> {
  return new Map(Object.entries(snapshot.cards).map(([id, c]) => [Number(id), c.icon] as const));
}

/**
 * Lignes de la vue : règle de base (apparition > 0), filtre de signal éventuel, puis recherche `q`
 * (M48) et tri, valeurs vides en fin. `filtered` = nombre de lignes **sans** la recherche : c'est le
 * `n` de la ligne « Filtre : … » (égal au compte des liens de S1, M48).
 */
export function viewRows(snapshot: Snapshot, view: View): { ctx: Context; rows: CardRow[]; filtered: number } {
  const window = snapshot.segments[view.segment]!.windows[view.window]!;
  const ctx: Context = { snapshot, window, segment: view.segment, names: nameMap(snapshot) };
  let rows = window.cards.filter((r) => r.appearances > 0);
  if (view.signal) {
    const wanted = view.signal;
    const signals = daySignals(snapshot);
    rows = rows.filter((r) => shownSignals(signals, r.card_id, view.segment).signals.some((s) => s.type === wanted));
  }
  const filtered = rows.length;
  if (view.q) {
    const q = view.q;
    rows = rows.filter((r) => matches(cardName(ctx.names, r.card_id), q));
  }
  const column = COLUMNS.find((c) => c.key === view.sort) ?? COLUMNS[1]!;
  const sorted = sortBy(rows, (r) => column.value(r, ctx), view.order, (r) => cardName(ctx.names, r.card_id));
  return { ctx, rows: sorted, filtered };
}

/**
 * S1, liens « Top {S} ({n}) » de « Et {k} autres … » (M47) : nombre de lignes de S2 filtrée par
 * `type` dans `segment` (vue par défaut sinon : fenêtre et tri du défaut, sans recherche). C'est le
 * même filtre que S2, donc le même compte (B1) : une carte, pas un signal (M39 : 7 j sinon 3 j), et
 * seulement si elle apparaît dans la fenêtre.
 */
export function signalLinkCount(snapshot: Snapshot, segment: string, type: SignalType): number {
  return viewRows(snapshot, { ...defaultView(snapshot), segment, signal: type }).filtered;
}

/** B3 : message affiché par S2 quand `/data/snapshot.json` ne se charge pas. */
export function loadErrorText(view: View): string {
  const sort = COLUMNS.find((c) => c.key === view.sort)?.label.toLowerCase() ?? view.sort;
  const order = view.order === 'asc' ? 'croissant' : 'décroissant';
  return (
    `Les données du tableau n'ont pas pu être chargées : la vue affichée est la vue par défaut ` +
    `(${segmentLabel(view.segment)}, fenêtre ${windowLabel(view.window)}, tri par ${sort} ${order}), ` +
    `quelle que soit l'adresse. Le choix du segment, de la fenêtre et du tri est indisponible ; ` +
    `rechargez la page pour réessayer.`
  );
}

export function viewCaption(view: View): string {
  return `Cartes, ${segmentLabel(view.segment)}, fenêtre ${windowLabel(view.window)}`;
}

export { EMPTY };

/** Cartes présentes dans au moins une fenêtre du snapshot (pages S3). */
export function cardIds(snapshot: Snapshot): number[] {
  const present = new Set<number>();
  for (const seg of Object.values(snapshot.segments)) {
    for (const win of Object.values(seg.windows)) for (const row of win.cards) present.add(row.card_id);
  }
  return [...present].sort((a, b) => a - b);
}
