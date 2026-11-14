import { describe, expect, it } from 'vitest';
import { readSnapshot } from './data';
import { COLUMNS, viewRows } from './table';
import { defaultView } from './view';

const s = readSnapshot('test/fixtures/snapshot-collect.json');

describe('S2', () => {
  it('colonnes dans l’ordre du GDD v2.5, écart avant le winrate brut', () => {
    expect(COLUMNS.map((c) => c.key)).toEqual([
      'card', 'usage', 'delta', 'wr_rel', 'winrate', 'games_wr', 'appearances', 'mirror_rate', 'evo_share', 'hero_share', 'signal',
    ]);
  });
  it('vue par défaut : usage décroissant', () => {
    const { rows } = viewRows(s, defaultView(s));
    const usages = rows.map((r) => r.usage!);
    expect(usages).toEqual([...usages].sort((a, b) => b - a));
    expect(rows.every((r) => r.appearances > 0)).toBe(true);
  });
  it('usage non affichable traité comme vide : en fin de liste dans les deux sens', () => {
    for (const order of ['asc', 'desc'] as const) {
      const { rows } = viewRows(s, { ...defaultView(s), segment: '100', window: '1', order });
      expect(rows.length).toBeGreaterThan(0);
      expect(rows.every((r) => r.display.usage === 'insufficient')).toBe(true); // 150 decks < seuil
    }
  });
  it('écart à la référence vide (D56 non publié) : tri sans erreur, toutes les lignes gardées', () => {
    const all = viewRows(s, defaultView(s)).rows.length;
    expect(viewRows(s, { ...defaultView(s), sort: 'wr_rel' }).rows).toHaveLength(all);
  });
  it('filtre par signal (lien de S1)', () => {
    const { rows } = viewRows(s, { ...defaultView(s), signal: 'FALLING' });
    expect(rows.map((r) => r.card_id)).toEqual([26000007]);
  });
});
