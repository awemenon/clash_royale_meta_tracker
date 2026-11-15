/** Tri des lignes (S2) : les valeurs vides vont toujours en fin de liste (GDD §10.8). */

export type Order = 'asc' | 'desc';

export function compareNullable(a: number | string | null, b: number | string | null, order: Order): number {
  const aEmpty = a === null || a === undefined || (typeof a === 'number' && Number.isNaN(a));
  const bEmpty = b === null || b === undefined || (typeof b === 'number' && Number.isNaN(b));
  if (aEmpty && bEmpty) return 0;
  if (aEmpty) return 1;
  if (bEmpty) return -1;
  const sign = order === 'asc' ? 1 : -1;
  if (typeof a === 'string' || typeof b === 'string') {
    return sign * String(a).localeCompare(String(b), 'en');
  }
  return sign * (a - b);
}

/**
 * Trie une copie de `items` selon `key(item)` puis, à égalité, selon `tieBreak(item)` croissant
 * (ordre stable et déterministe d'un build à l'autre).
 */
export function sortBy<T>(
  items: readonly T[],
  key: (item: T) => number | string | null,
  order: Order,
  tieBreak: (item: T) => string | number,
): T[] {
  return [...items].sort((x, y) => {
    const primary = compareNullable(key(x), key(y), order);
    if (primary !== 0) return primary;
    return compareNullable(tieBreak(x), tieBreak(y), 'asc');
  });
}
