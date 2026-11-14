import { describe, expect, it } from 'vitest';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT } from './fixtures';
import { COLUMNS, viewRows } from './table';
import { defaultView } from './view';

const s = readSnapshot(COLLECT_SNAPSHOT);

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
      const firstEmpty = rows.findIndex((r) => r.display.usage !== 'shown');
      expect(firstEmpty).toBeGreaterThan(-1);
      expect(rows.slice(firstEmpty).every((r) => r.display.usage !== 'shown')).toBe(true);
    }
  });
  it('tri par écart à la référence, croissant et décroissant, valeurs masquées en fin', () => {
    const all = viewRows(s, defaultView(s)).rows.length;
    for (const order of ['asc', 'desc'] as const) {
      const rows = viewRows(s, { ...defaultView(s), segment: '100', sort: 'wr_rel', order }).rows;
      const values = rows.map((r) => (r.display.winrate === 'hidden' ? null : r.wr_rel));
      const filled = values.filter((v): v is number => v !== null);
      expect(values.slice(filled.length).every((v) => v === null)).toBe(true);
      expect(filled).toEqual([...filled].sort((a, b) => (order === 'asc' ? a - b : b - a)));
    }
    expect(viewRows(s, { ...defaultView(s), sort: 'wr_rel' }).rows).toHaveLength(all);
  });
  it('colonne écart remplie au format « +1,2 pt [−0,8 ; +3,2] »', () => {
    const { ctx, rows } = viewRows(s, defaultView(s));
    const col = COLUMNS.find((c) => c.key === 'wr_rel')!;
    const cell = col.cell(rows[0]!, ctx);
    expect(cell.main).toMatch(/^[+−]?\d+,\d\u202fpt$/);
    expect(cell.detail).toMatch(/^\[[+−]?\d+,\d ; [+−]?\d+,\d\]$/);
  });
  it('filtre par signal (lien de S1)', () => {
    const { rows } = viewRows(s, { ...defaultView(s), signal: 'FALLING' });
    expect(rows.map((r) => r.card_id)).toEqual([26000007]);
    const top = viewRows(s, { ...defaultView(s), segment: '100', signal: 'RISING' }).rows;
    expect(top.map((r) => r.card_id)).toEqual([26000006]);
  });
});
