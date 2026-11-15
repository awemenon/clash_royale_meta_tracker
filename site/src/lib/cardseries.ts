/**
 * S3 : séries quotidiennes d'une carte pour une saison et un segment, alignées sur les jours de la
 * saison (`series.days`), et règles de tracé des courbes (GDD §10.8) :
 * - usage quotidien et sa bande : jour valide et `display.usage = shown` ;
 * - usage sur 7 j glissants : seulement si `analyze` l'a publié (fenêtre complète) ;
 * - écart à la référence et sa bande : jour valide et `display.winrate ≠ hidden`
 *   (soit `games_wr ≥ WINRATE_MIN_GAMES`, décision prise par `analyze`).
 */
import type { Interval, Series, SeriesCard, SeriesDay } from './types';

export interface CardDays {
  days: SeriesDay[];
  rows: (SeriesCard | null)[];
}

export function cardDays(series: Series, cards: readonly SeriesCard[], segment: string): CardDays {
  const mine = new Map(cards.filter((c) => String(c.segment) === segment).map((c) => [c.day, c]));
  return { days: series.days, rows: series.days.map((d) => mine.get(d.day) ?? null) };
}

const valid = (cd: CardDays, i: number) => cd.days[i]!.valid;

export function usagePoints(cd: CardDays): { values: (number | null)[]; band: (Interval | null)[]; rolling: (number | null)[] } {
  const ok = (i: number) => {
    const r = cd.rows[i];
    return !!r && valid(cd, i) && r.display.usage === 'shown' && r.usage !== null;
  };
  return {
    values: cd.rows.map((r, i) => (ok(i) ? r!.usage : null)),
    band: cd.rows.map((r, i) => (ok(i) ? r!.usage_ci : null)),
    rolling: cd.rows.map((r) => r?.usage_7 ?? null),
  };
}

export function wrRelPoints(cd: CardDays): { values: (number | null)[]; band: (Interval | null)[] } {
  const ok = (i: number) => {
    const r = cd.rows[i];
    return !!r && valid(cd, i) && r.display.winrate !== 'hidden' && r.wr_rel !== null;
  };
  return {
    values: cd.rows.map((r, i) => (ok(i) ? r!.wr_rel : null)),
    band: cd.rows.map((r, i) => (ok(i) ? r!.wr_rel_ci : null)),
  };
}

/** Indices des jours partiels (jour du reset de saison), repères verticaux des courbes. */
export function partialDays(cd: CardDays): number[] {
  return cd.days.flatMap((d, i) => (d.partial_day ? [i] : []));
}

/** Premier et dernier point tracé (résumé textuel des courbes), ou `null`. */
export function endpoints(days: SeriesDay[], values: (number | null)[]): { first: [string, number]; last: [string, number]; count: number } | null {
  const idx = values.flatMap((v, i) => (v === null ? [] : [i]));
  if (!idx.length) return null;
  const a = idx[0]!;
  const b = idx.at(-1)!;
  return { first: [days[a]!.day, values[a]!], last: [days[b]!.day, values[b]!], count: idx.length };
}
