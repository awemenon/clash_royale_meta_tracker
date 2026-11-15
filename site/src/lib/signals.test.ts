import { describe, expect, it } from 'vitest';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT } from './fixtures';
import { daySignals, shownSignals, signalDisplay, topSignals } from './signals';
import type { Signal } from './types';

const collect = readSnapshot(COLLECT_SNAPSHOT);
const WITCH = 26000007;

function sig(over: Partial<Signal>): Signal {
  return { ...collect.signals.find((s) => s.type === 'RISING')!, ...over };
}

describe('S1 : listes de signaux', () => {
  it('tri par |z| décroissant et limite', () => {
    const many = [sig({ z: 3.1, card_id: 1 }), sig({ z: 5, card_id: 2 }), sig({ z: 4, card_id: 3 }), sig({ type: 'FALLING', z: -9 })];
    expect(topSignals(many, 'RISING', 2).map((s) => s.card_id)).toEqual([2, 3]);
    expect(topSignals(many, 'FALLING', 10)).toHaveLength(1);
    expect(topSignals([], 'ANOMALY', 10)).toEqual([]);
  });
  it('FALLING trié par |z| (valeurs négatives)', () => {
    const f = [sig({ type: 'FALLING', z: -3.2, card_id: 1 }), sig({ type: 'FALLING', z: -6, card_id: 2 })];
    expect(topSignals(f, 'FALLING', 10).map((s) => s.card_id)).toEqual([2, 1]);
  });
});

describe('M39 : signal affiché par (carte, segment)', () => {
  it('types opposés à 7 j et 3 j → les deux, contradictoires', () => {
    const list = [sig({ card_id: WITCH, segment: 1000, window: 7, type: 'FALLING' }), sig({ card_id: WITCH, segment: 1000, window: 3, type: 'RISING' })];
    const shown = shownSignals(list, WITCH, '1000');
    expect(shown.contradictory).toBe(true);
    expect(shown.signals.map((s) => `${s.type}/${s.window}`)).toEqual(['FALLING/7', 'RISING/3']);
  });
  it('7 j prioritaire, sinon 3 j (fixture : Witch chute à 3 et 7 j en Top 1000)', () => {
    const shown = shownSignals(collect.signals, WITCH, '1000');
    expect(shown.contradictory).toBe(false);
    expect(shown.signals.map((s) => `${s.type}/${s.window}`)).toEqual(['FALLING/7']);
    const list = [sig({ card_id: 9, window: 3, type: 'RISING' })];
    expect(shownSignals(list, 9, String(list[0]!.segment)).signals.map((s) => s.window)).toEqual([3]);
  });
  it('autre segment → rien', () => {
    expect(shownSignals(collect.signals, 26000021, '100').signals).toEqual([]);
  });
});

describe('signaux de la fixture (M39, M40)', () => {
  it('top100_lead : RISING du Top 100 sans RISING de même fenêtre en Top 1000', () => {
    const lead = collect.signals.filter((s) => s.top100_lead);
    expect(lead.map((s) => `${s.type}/${s.segment}/${s.window}/${s.card_id}`)).toEqual(['RISING/100/7/26000006']);
    expect(collect.signals.filter((s) => s.segment !== 100).every((s) => !s.top100_lead)).toBe(true);
  });
  it('contexte M44 : masqué sous WINRATE_MIN_GAMES, sinon marque de la ligne de la carte', () => {
    const hidden = collect.signals.find((s) => s.wr_rel === null)!;
    expect(signalDisplay(collect, hidden)).toBe('hidden');
    const shown = collect.signals.find((s) => s.type === 'RISING' && s.segment === 1000 && s.window === 7)!;
    expect(signalDisplay(collect, shown)).toBe('shown');
  });
  it('z vide (carte nouvelle) en fin de liste', () => {
    const list = [sig({ type: 'ANOMALY', z: null, card_id: 1 }), sig({ type: 'ANOMALY', z: 4.5, card_id: 2 })];
    expect(topSignals(list, 'ANOMALY', 10).map((s) => s.card_id)).toEqual([2, 1]);
  });
});

describe('B6 / M42 : jour invalide', () => {
  it('daySignals vide si day_valid = false, la liste du snapshot sinon', () => {
    expect(collect.signals.length).toBeGreaterThan(0);
    expect(daySignals(collect)).toBe(collect.signals);
    expect(daySignals({ ...collect, day_valid: false })).toEqual([]);
  });
});
