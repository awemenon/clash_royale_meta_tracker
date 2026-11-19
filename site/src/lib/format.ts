/**
 * Mise en forme française (GDD §10.8) : usage et winrate en % à 1 décimale, intervalle
 * « [a – b] », delta et écart en points signés à 1 décimale (« +1,2 pt »), intervalle signé
 * « [−0,8 ; +3,2] », effectifs entiers et comptes pondérés tronqués à l'entier. Aucune métrique n'est calculée ici : seulement des
 * conversions d'unité (fraction → pourcentage) et de l'arrondi d'affichage.
 */
import type { Interval } from './types';

export const EMPTY = '—';
const NNBSP = ' '; // espace fine insécable (milliers, avant %)
/** Espace insécable (U+00A0) autour du « = » de « n = … » : jamais de coupure de ligne (D83 (1)). */
export const NBSP = ' ';
const MINUS = '−';
const PERCENT = 100; // fraction → pourcentage ou points
const DECIMALS = 1;

const STEP = 10 ** DECIMALS;
/** Chiffres significatifs gardés avant l'arrondi : efface le bruit binaire (62,55 stocké 62,549999…). */
const SIGNIFICANT = 12;

/**
 * Arrondi décimal à `DECIMALS` décimale, la moitié s'arrondissant en s'éloignant de zéro
 * (0,6255 → 62,6 ; −0,6255 → −62,6). `toFixed` arrondit la valeur binaire, qui est souvent juste
 * sous la moitié décimale (62,55 → « 62,5 », B2) : on arrondit donc la valeur décimale.
 */
export function round(value: number): number {
  const scaled = Number((Math.abs(value) * STEP).toPrecision(SIGNIFICANT));
  const rounded = Math.round(scaled) / STEP;
  return rounded === 0 ? 0 : Math.sign(value) * rounded;
}

function fixed(value: number): string {
  // « -0,0 » n'a pas de sens : un zéro arrondi s'affiche sans signe (round renvoie alors 0).
  return round(value).toFixed(DECIMALS).replace('.', ',').replace('-', MINUS);
}

function signed(value: number): string {
  const text = fixed(value);
  return round(value) > 0 ? `+${text}` : text;
}

/** Fraction → « 12,3 % ». */
export function pct(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY;
  return `${fixed(value * PERCENT)}${NNBSP}%`;
}

/** Intervalle de fractions → « [12,0 – 14,1] » (en %). */
export function interval(ci: Interval | null | undefined): string {
  if (!ci) return '';
  return `[${fixed(ci[0] * PERCENT)} – ${fixed(ci[1] * PERCENT)}]`;
}

/** Fraction → points signés « +1,2 pt ». */
export function points(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY;
  return `${signed(value * PERCENT)}${NNBSP}pt`;
}

/** Intervalle en points signés « [−0,8 ; +3,2] ». */
export function pointsInterval(ci: Interval | null | undefined): string {
  if (!ci) return '';
  return `[${signed(ci[0] * PERCENT)} ; ${signed(ci[1] * PERCENT)}]`;
}

/** Affichage d'un compte pondéré strictement entre 0 et 1 (§10.8, v2.13). */
export const LESS_THAN_ONE = '< 1';

/**
 * Effectif « 12 345 ». Les comptes publiés depuis `card_snapshot/2` sont des sommes de poids
 * (D108) : ils s'affichent **tronqués à l'entier** (199,6 → « 199 » ; 10 552,999999 → « 10 552 »),
 * « < 1 » strictement entre 0 et 1, « 0 » pour 0 (§10.8 v2.13). Ainsi un `n` affiché sous un seuil
 * entier reste sous ce seuil. Un effectif entier (`sides_raw`, nombre de signaux) est inchangé.
 */
export function int(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return EMPTY;
  const abs = Math.abs(value);
  if (abs > 0 && abs < 1) return value < 0 ? `${MINUS}${LESS_THAN_ONE}` : LESS_THAN_ONE;
  const digits = Math.trunc(abs).toString().replace(/\B(?=(\d{3})+(?!\d))/g, NNBSP);
  return value < 0 ? `${MINUS}${digits}` : digits;
}

/**
 * Effectif `n` **seul** « n = 12 345 », insécable de bout en bout (U+00A0 autour de « = », U+202F
 * aux milliers). Strictement entre 0 et 1, le signe « = » disparaît : « n < 1 », jamais
 * « n = < 1 » (§10.8 v2.15, E4). « n = 0 » est inchangé.
 */
export function nEquals(value: number | null | undefined): string {
  if (typeof value === 'number' && value > 0 && value < 1) return `n${NBSP}<${NBSP}1`;
  return `n${NBSP}=${NBSP}${int(value)}`;
}

/**
 * Effectif en **rapport** « n = {a} / {b} » (signaux) : chaque terme garde l'écriture de `int`,
 * « < 1 » compris (« n = < 1 / 1 203 », §10.8 v2.15). Le « n = » reste insécable.
 */
export function nRatio(a: number | null | undefined, b: number | null | undefined): string {
  return `n${NBSP}=${NBSP}${int(a)} / ${int(b)}`;
}

const pad = (n: number) => String(n).padStart(2, '0');

/** ISO 8601 → « 14/11/2026 03:52 UTC ». */
export function dateTimeUtc(iso: string | null | undefined): string {
  if (!iso) return EMPTY;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return EMPTY;
  return `${pad(d.getUTCDate())}/${pad(d.getUTCMonth() + 1)}/${d.getUTCFullYear()} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

/** « AAAA-MM-JJ » → « JJ/MM/AAAA ». */
export function day(isoDay: string): string {
  const [y, m, d] = isoDay.split('-');
  return `${d}/${m}/${y}`;
}

const DAY_MS = 86_400_000;
const dayNumber = (isoDay: string) => Math.round(Date.parse(`${isoDay}T00:00:00Z`) / DAY_MS);

/**
 * Jours « AAAA-MM-JJ » (dans n'importe quel ordre, doublons ignorés) regroupés en plages, dans
 * l'ordre chronologique et séparés par « , » : au moins 2 jours consécutifs → « du {premier} au
 * {dernier} », un jour isolé → « {date} », au format `JJ/MM/AAAA` (H1, §10.8 S3 v2.15).
 */
export function dayRanges(isoDays: readonly string[]): string {
  const sorted = [...new Set(isoDays)].sort();
  const parts: string[] = [];
  let start = 0;
  for (let i = 1; i <= sorted.length; i += 1) {
    if (i < sorted.length && dayNumber(sorted[i]) === dayNumber(sorted[i - 1]) + 1) continue;
    const first = sorted[start];
    const last = sorted[i - 1];
    parts.push(first === last ? day(first) : `du ${day(first)} au ${day(last)}`);
    start = i;
  }
  return parts.join(', ');
}

/** Libellé d'un segment : « Top 1000 ». */
export function segmentLabel(segment: string): string {
  return `Top ${segment}`;
}

/** Libellé d'une fenêtre : « 7 j » ou « saison ». */
export function windowLabel(window: string | number): string {
  return String(window) === 'season' ? 'saison' : `${window} j`;
}
