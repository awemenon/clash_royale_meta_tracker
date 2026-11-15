import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { LEVEL_ARCHETYPE_LIMIT, rankLimitText, REFERENCE_LIMITS } from './method';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT } from './fixtures';

const collect = readSnapshot(COLLECT_SNAPSHOT);
const gdd = readFileSync('../docs/GDD.md', 'utf-8');
const s4 = gdd.split('\n').find((line) => line.startsWith('| S4 |'))!;
const quotes = [...s4.matchAll(/« (.+?) »/g)].map((m) => m[1]!);

describe('S4 : limites connues (spec v2.7)', () => {
  it('limite du rang : texte exact, valeur lue dans thresholds (2 h, D62)', () => {
    const expected = quotes.find((q) => q.includes('{COLLECT_INTERVAL_H}'))!;
    expect(rankLimitText(collect)).toBe(expected.replace('{COLLECT_INTERVAL_H}', '2'));
    expect(rankLimitText(collect)).toBe("Le rang d'un joueur n'est connu qu'à 2 h près (intervalle de collecte)");
    const other = { ...collect, thresholds: { ...collect.thresholds, COLLECT_INTERVAL_H: 1.5 } };
    expect(rankLimitText(other)).toBe("Le rang d'un joueur n'est connu qu'à 1,5 h près (intervalle de collecte)");
  });
  it('limite du rang sans valeur : texte exact de repli', () => {
    const without = { ...collect.thresholds };
    delete without.COLLECT_INTERVAL_H;
    const fallback = quotes.find((q) => q.includes("l'intervalle de collecte près"))!;
    expect(rankLimitText({ ...collect, thresholds: without })).toBe(fallback);
  });
  it('les trois premières limites de M44, dont la strate hors segment', () => {
    expect(REFERENCE_LIMITS).toHaveLength(3);
    expect(s4).toContain('**la strate hors segment mélange des adversaires de forces différentes** (joueurs sans rang et joueurs classés au-delà du segment)');
    expect(REFERENCE_LIMITS[2]).toContain('la strate hors segment mélange des adversaires de forces différentes (joueurs sans rang et joueurs classés au-delà du segment)');
    expect(REFERENCE_LIMITS[0]).toContain("l'incertitude de la référence est négligée");
    expect(REFERENCE_LIMITS[1]).toContain('une carte très jouée pèse dans sa propre référence');
  });
  it('quatrième limite de M44 : niveau des cartes et archétypes (texte de la spec)', () => {
    const quote = quotes.find((q) => q.includes('niveau des cartes'))!;
    expect(quote).toBe("l'écart ne tient pas compte du niveau des cartes ni des archétypes");
    expect(LEVEL_ARCHETYPE_LIMIT.toLowerCase()).toContain(quote);
  });
});
