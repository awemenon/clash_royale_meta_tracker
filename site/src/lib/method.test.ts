import { describe, expect, it } from 'vitest';
import { rankLimitText, REFERENCE_LIMITS } from './method';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT } from './fixtures';

const collect = readSnapshot(COLLECT_SNAPSHOT);

describe('S4 : limites connues', () => {
  it('E5 : rang approché à la cadence lue dans le snapshot (2 h, D62), jamais en dur', () => {
    expect(rankLimitText(collect)).toContain("qu'à 2 h près (intervalle de collecte, COLLECT_INTERVAL_H)");
    const other = { ...collect, thresholds: { ...collect.thresholds, COLLECT_INTERVAL_H: 6 } };
    expect(rankLimitText(other)).toContain("qu'à 6 h près");
    const without = { ...collect.thresholds };
    delete without.COLLECT_INTERVAL_H;
    expect(rankLimitText({ ...collect, thresholds: without })).toContain("qu'à l'intervalle de collecte près");
  });
  it('E5 : les trois limites de M44, dont la strate hors segment', () => {
    expect(REFERENCE_LIMITS).toHaveLength(3);
    expect(REFERENCE_LIMITS.join(' ')).toContain('la strate « hors segment » mélange des adversaires de forces différentes');
    expect(REFERENCE_LIMITS.join(' ')).not.toMatch(/archétype|niveau des cartes/);
  });
});
