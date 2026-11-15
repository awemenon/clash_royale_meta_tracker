import { describe, expect, it } from 'vitest';
import { dateTimeUtc, day, int, interval, pct, points, pointsInterval, windowLabel } from './format';

const N = ' ';

describe('formats §10.8', () => {
  it('pourcentages à 1 décimale, virgule française', () => {
    expect(pct(0.1234)).toBe(`12,3${N}%`);
    expect(pct(0.12)).toBe(`12,0${N}%`);
    expect(pct(null)).toBe('—');
  });
  it('intervalle « [a – b] »', () => {
    expect(interval([0.4524, 0.6439])).toBe('[45,2 – 64,4]');
    expect(interval(null)).toBe('');
  });
  it('points signés « +1,2 pt », zéro sans signe, moins typographique', () => {
    expect(points(0.012)).toBe(`+1,2${N}pt`);
    expect(points(-0.008)).toBe(`−0,8${N}pt`);
    expect(points(-0.0004)).toBe(`0,0${N}pt`);
    expect(points(0.02)).toBe(`+2,0${N}pt`);
    expect(points(null)).toBe('—');
  });
  it('intervalle signé de M44 (exemple carte A du §10.7)', () => {
    expect(`${points(0.08)} ${pointsInterval([0.037, 0.121])}`).toBe(`+8,0${N}pt [+3,7 ; +12,1]`);
    expect(pointsInterval([-0.008, 0.032])).toBe('[−0,8 ; +3,2]');
  });
  it('effectifs entiers avec séparateur de milliers', () => {
    expect(int(21650)).toBe(`21${N}650`);
    expect(int(999)).toBe('999');
    expect(int(1234567)).toBe(`1${N}234${N}567`);
  });
  it('dates UTC', () => {
    expect(dateTimeUtc('2026-11-14T03:52:00Z')).toBe('14/11/2026 03:52 UTC');
    expect(dateTimeUtc(null)).toBe('—');
    expect(day('2026-11-13')).toBe('13/11/2026');
    expect(windowLabel('season')).toBe('saison');
    expect(windowLabel(7)).toBe('7 j');
  });
});
