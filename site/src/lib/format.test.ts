import { describe, expect, it } from 'vitest';
import { dateTimeUtc, day, dayRanges, int, interval, nEquals, nRatio, pct, points, pointsInterval, round, windowLabel } from './format';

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
  it('B2 : arrondi au demi-dixième décimal, en s’éloignant de zéro', () => {
    // 0.6255 × 100 vaut 62,549999… en binaire : toFixed donnait « 62,5 ».
    expect(pct(0.6255)).toBe(`62,6${N}%`);
    expect(interval([0.540574, 0.6255])).toBe('[54,1 – 62,6]');
    expect(points(0.6255)).toBe(`+62,6${N}pt`);
    expect(points(-0.6255)).toBe(`−62,6${N}pt`);
    expect(pointsInterval([-0.01255, 0.00045])).toBe('[−1,3 ; 0,0]');
    for (const [v, text] of [[0.4515, '45,2'], [0.3115, '31,2'], [0.4765, '47,7'], [0.00005, '0,0'], [0.0005, '0,1'], [0.99949, '99,9'], [1, '100,0']] as const) {
      expect(pct(v)).toBe(`${text}${N}%`);
    }
    expect(round(62.549999999999997)).toBe(62.6);
    expect(round(62.54)).toBe(62.5);
    expect(Object.is(round(-0.04), 0)).toBe(true);
  });
  it('effectifs entiers avec séparateur de milliers', () => {
    expect(int(21650)).toBe(`21${N}650`);
    expect(int(999)).toBe('999');
    expect(int(1234567)).toBe(`1${N}234${N}567`);
  });
  it('§10.8 v2.13 : comptes pondérés tronqués à l’entier, « < 1 » entre 0 et 1, « 0 » pour 0', () => {
    expect(int(199.6)).toBe('199');
    expect(int(10552.999999)).toBe(`10${N}552`);
    expect(int(199.000001)).toBe('199');
    expect(int(0.25)).toBe('< 1');
    expect(int(0.999999)).toBe('< 1');
    expect(int(0.000001)).toBe('< 1');
    expect(int(0)).toBe('0');
    expect(int(1)).toBe('1');
    expect(int(1.5)).toBe('1');
    expect(int(Number.NaN)).toBe('—');
    // un n affiché sous un seuil entier reste sous ce seuil : 99,9 sous 100 → « 99 »
    expect(int(99.9)).toBe('99');
    expect(nEquals(199.6)).toBe('n = 199');
    // v2.15 (E4) : « n < 1 » pour un n seul, « < 1 » gardé dans un rapport
    expect(nEquals(0.25).replace(/\u00a0/g, ' ')).toBe('n < 1');
    expect(nEquals(0.25)).not.toMatch(/[ \t\n]/);
    expect(nEquals(0.999999).replace(/\u00a0/g, ' ')).toBe('n < 1');
    expect(nEquals(0).replace(/\u00a0/g, ' ')).toBe('n = 0');
    expect(nEquals(1).replace(/\u00a0/g, ' ')).toBe('n = 1');
    expect(nRatio(0.47619, 1203.5).replace(/\u00a0/g, ' ')).toBe(`n = < 1 / 1${N}203`);
    expect(nRatio(152.75, 1203.5).replace(/\u00a0/g, ' ')).toBe(`n = 152 / 1${N}203`);
    expect(`${int(0.47619)} / ${int(799.748863)}`).toBe('< 1 / 799');
    // aucune autre valeur n'est tronquée : les fractions gardent l'arrondi « moitié loin de zéro »
    expect(pct(0.6255)).toBe(`62,6${N}%`);
  });
  it('H1 v2.15 : jours regroupés en plages, ordre chronologique', () => {
    expect(dayRanges([])).toBe('');
    expect(dayRanges(['2026-11-17'])).toBe('17/11/2026');
    expect(dayRanges(['2026-11-17', '2026-11-16'])).toBe('du 16/11/2026 au 17/11/2026');
    expect(dayRanges(['2026-11-19', '2026-11-12', '2026-11-11', '2026-11-14', '2026-11-13', '2026-11-07'])).toBe(
      '07/11/2026, du 11/11/2026 au 14/11/2026, 19/11/2026',
    );
    // changement de mois et d'année : jours consécutifs au sens du calendrier
    expect(dayRanges(['2026-11-01', '2026-10-31', '2027-01-01', '2026-12-31'])).toBe('du 31/10/2026 au 01/11/2026, du 31/12/2026 au 01/01/2027');
    expect(dayRanges(['2026-11-17', '2026-11-17'])).toBe('17/11/2026');
  });
  it('dates UTC', () => {
    expect(dateTimeUtc('2026-11-14T03:52:00Z')).toBe('14/11/2026 03:52 UTC');
    expect(dateTimeUtc(null)).toBe('—');
    expect(day('2026-11-13')).toBe('13/11/2026');
    expect(windowLabel('season')).toBe('saison');
    expect(windowLabel(7)).toBe('7 j');
  });
});

describe('D83 (1) : « n = 1 234 » ne se coupe jamais', () => {
  it('U+00A0 autour de « = », U+202F aux milliers, aucune espace sécable', () => {
    expect(nEquals(1234)).toBe(`n\u00a0=\u00a0${int(1234)}`);
    expect(nEquals(1234)).toBe('n\u00a0=\u00a01\u202f234');
    expect(nEquals(1234567)).not.toMatch(/[ \t\n]/);
    expect(nEquals(42).replace(/\u00a0/g, ' ')).toBe('n = 42');
    expect(nEquals(null)).toBe('n\u00a0=\u00a0—');
  });
});
