import { describe, expect, it } from 'vitest';
import { sortBy } from './sort';

const items = [
  { id: 'a', v: 2 }, { id: 'b', v: null }, { id: 'c', v: 5 }, { id: 'd', v: 2 }, { id: 'e', v: null },
];

describe('tri avec valeurs vides en fin de liste', () => {
  it('décroissant', () => {
    expect(sortBy(items, (x) => x.v, 'desc', (x) => x.id).map((x) => x.id)).toEqual(['c', 'a', 'd', 'b', 'e']);
  });
  it('croissant : les vides restent en fin', () => {
    expect(sortBy(items, (x) => x.v, 'asc', (x) => x.id).map((x) => x.id)).toEqual(['a', 'd', 'c', 'b', 'e']);
  });
  it('ne modifie pas la liste source', () => {
    const copy = [...items];
    sortBy(items, (x) => x.v, 'asc', (x) => x.id);
    expect(items).toEqual(copy);
  });
  it('chaînes', () => {
    expect(sortBy([{ n: 'Zap' }, { n: 'Archers' }], (x) => x.n, 'asc', (x) => x.n).map((x) => x.n)).toEqual(['Archers', 'Zap']);
  });
});
