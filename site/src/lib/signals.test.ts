import { describe, expect, it } from 'vitest';
import { readSnapshot } from './data';
import { shownSignals, topSignals } from './signals';
import type { Signal } from './types';

const collect = readSnapshot('test/fixtures/snapshot-collect.json');
const WITCH = 26000007;

function sig(over: Partial<Signal>): Signal {
  return { ...collect.signals[0]!, ...over };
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
    const shown = shownSignals(collect.signals, WITCH, '1000');
    expect(shown.contradictory).toBe(true);
    expect(shown.signals.map((s) => `${s.type}/${s.window}`)).toEqual(['FALLING/7', 'RISING/3']);
  });
  it('7 j prioritaire, sinon 3 j', () => {
    const list = [sig({ card_id: 9, window: 3, type: 'RISING' }), sig({ card_id: 9, window: 7, type: 'RISING' })];
    expect(shownSignals(list, 9, list[0]!.segment).signals.map((s) => s.window)).toEqual([7]);
    expect(shownSignals([list[0]!], 9, list[0]!.segment).signals.map((s) => s.window)).toEqual([3]);
  });
  it('autre segment → rien', () => {
    expect(shownSignals(collect.signals, WITCH, '100').signals).toEqual([]);
  });
});
