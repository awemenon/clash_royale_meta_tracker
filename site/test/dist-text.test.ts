import { describe, expect, it } from 'vitest';
import { decimalCounts, OLD_METHOD, visibleText } from '../scripts/dist-text.mjs';
import { int, interval, nEquals, pct, points, pointsInterval } from '../src/lib/format';

const N = ' ';

describe('check:dist : comptes décimaux visibles (§10.8 v2.13)', () => {
  it('signale un compte pondéré non tronqué, où qu’il soit', () => {
    for (const text of ['volume insuffisant (n = 199,6)', '<td>12,5 / 1 000</td>', `46${N}574.25 decks`, 'qui comptent pour 199,6 après']) {
      expect(decimalCounts(visibleText(text))).toHaveLength(1);
    }
  });
  it('laisse passer fractions, points, intervalles, seuils cités et comptes tronqués', () => {
    const ok = [
      pct(0.6255), interval([0.540574, 0.6255]), points(-0.008), pointsInterval([-0.008, 0.032]),
      'intervalle de Wilson à z = 1.96 (<code>CI_Z</code>), calculé', '<td data-threshold="CI_Z">1.96</td>',
      nEquals(199.6), nEquals(0.25), `${int(10552.999999)} / ${int(74520)}`, '14/11/2026 03:52 UTC',
      '<span class="note">jour invalide : COVERAGE_MIN: coverage_min=0.000 &lt; 0.9 ; GAP_PLAYER_RATE_MAX: gap_player_rate=0.134 &gt; 0.05</span>',
    ].join(' · ');
    expect(decimalCounts(visibleText(ok))).toEqual([]);
    expect(visibleText(nEquals(0.25)).replace(/\u00a0/g, ' ')).toBe('n < 1');
  });
  it('textes de l’ancienne méthode détectés', () => {
    expect(OLD_METHOD.test('Plafond : au plus 10 combats')).toBe(true);
    expect(OLD_METHOD.test('les plus récents')).toBe(true);
    expect(OLD_METHOD.test('du plus récent au plus ancien')).toBe(false);
  });
});
