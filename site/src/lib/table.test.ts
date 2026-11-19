import { describe, expect, it } from 'vitest';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT } from './fixtures';
import { SIGNAL_TYPES } from './signals';
import { COLUMNS, loadErrorText, signalLinkCount, viewRows } from './table';
import { defaultView, parseView, segmentOrder } from './view';

const s = readSnapshot(COLLECT_SNAPSHOT);

describe('S2', () => {
  it('colonnes dans l’ordre du GDD v2.5, écart avant le winrate brut', () => {
    expect(COLUMNS.map((c) => c.key)).toEqual([
      'card', 'usage', 'delta', 'wr_rel', 'winrate', 'games_wr', 'appearances', 'mirror_rate', 'evo_share', 'hero_share', 'signal',
    ]);
  });
  it('§10.8 v2.13 : parties et apparitions pondérées tronquées à l’entier', () => {
    const { ctx, rows } = viewRows(s, defaultView(s));
    const base = rows[0]!;
    const cell = (key: string, over: Partial<typeof base>) => COLUMNS.find((c) => c.key === key)!.cell({ ...base, ...over }, ctx);
    expect(cell('games_wr', { games_wr: 199.6 }).main).toBe('199');
    expect(cell('appearances', { appearances: 0.25 }).main).toBe('< 1');
    expect(cell('appearances', { appearances: 12.999999 }).main).toBe('12');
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

describe('B1 : compteur « Liste complète » de S1 = lignes de S2 filtrée', () => {
  it('fixture : RISING Top 1000 compte 3 cartes (4 signaux 3 j et 7 j), FALLING 1 et 1', () => {
    expect(s.signals.filter((x) => x.type === 'RISING' && x.segment === 1000)).toHaveLength(4);
    expect(signalLinkCount(s, '1000', 'RISING')).toBe(3);
    expect(signalLinkCount(s, '500', 'FALLING')).toBe(1);
    expect(signalLinkCount(s, '1000', 'FALLING')).toBe(1);
  });
  it('égal au nombre de lignes de la page cible (parseView de l’URL du lien), pour chaque type et segment', () => {
    for (const type of SIGNAL_TYPES) {
      for (const segment of segmentOrder(s)) {
        const view = parseView(`?segment=${segment}&signal=${type}`, s);
        expect(signalLinkCount(s, segment, type)).toBe(viewRows(s, view).rows.length);
      }
    }
  });
});

describe('B6 : jour invalide, aucun signal même si la liste en contient', () => {
  const invalid = { ...s, day_valid: false };
  it('S2 : colonne « Signal du jour » vide, filtre vide, compteur S1 à 0', () => {
    expect(s.signals.length).toBeGreaterThan(0);
    const signalColumn = COLUMNS.find((c) => c.key === 'signal')!;
    const { ctx, rows } = viewRows(invalid, defaultView(invalid));
    expect(rows.every((r) => signalColumn.cell(r, ctx).main === '' && signalColumn.value(r, ctx) === null)).toBe(true);
    for (const type of SIGNAL_TYPES) {
      expect(viewRows(invalid, { ...defaultView(invalid), signal: type }).rows).toEqual([]);
      for (const segment of segmentOrder(s)) expect(signalLinkCount(invalid, segment, type)).toBe(0);
    }
    // Jour valide : la colonne est remplie pour au moins une carte.
    const valid = viewRows(s, defaultView(s));
    expect(valid.rows.some((r) => signalColumn.cell(r, valid.ctx).main !== '')).toBe(true);
  });
});

describe('B3 : échec de chargement de /data/snapshot.json', () => {
  it('le message nomme la vue par défaut effectivement affichée', () => {
    expect(loadErrorText(defaultView(s))).toBe(
      "Les données du tableau n'ont pas pu être chargées : la vue affichée est la vue par défaut " +
        "(Top 1000, fenêtre 7 j, tri par usage décroissant), quelle que soit l'adresse. Le choix du segment, " +
        'de la fenêtre et du tri est indisponible ; rechargez la page pour réessayer.',
    );
  });
});
