/** M42 : bloc de fraîcheur et bandeaux. Comparaisons de dates seulement (ARCHITECTURE §11.2). */
import { dateTimeUtc, day } from './format';
import type { Snapshot } from './types';

const HOUR_MS = 3_600_000;

/**
 * Vrai si `now − computed_at > staleAfterH` heures. Une heure de calcul absente (`null`, permis par
 * le schéma) ou illisible est traitée comme en retard (B7) : des données sans date ne doivent pas
 * paraître fraîches.
 */
export function isStale(nowMs: number, computedAt: string | null | undefined, staleAfterH: number): boolean {
  if (!computedAt) return true;
  const computed = Date.parse(computedAt);
  if (Number.isNaN(computed)) return true;
  return nowMs - computed > staleAfterH * HOUR_MS;
}

/** B7 : texte du bloc de fraîcheur quand `computed_at` manque. */
export const UNKNOWN_COMPUTED_AT = 'heure de calcul inconnue';

/**
 * D59 (3) : intervalle de collecte en heures, recopié par `analyze` dans le snapshot (jamais écrit
 * dans le site). Lu dans `thresholds.COLLECT_INTERVAL_H` (objet libre du schéma), ou au premier
 * niveau si le snapshot l'y place. `null` si absent ou illisible : le site n'affiche alors aucune
 * cadence plutôt qu'une valeur supposée.
 */
export function collectIntervalH(snapshot: Snapshot): number | null {
  const value = snapshot.COLLECT_INTERVAL_H ?? snapshot.thresholds.COLLECT_INTERVAL_H;
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : null;
}

/** « 2 h », « 1,5 h » : la valeur publiée, sans arrondi. */
export function hoursText(hours: number): string {
  return `${String(hours).replace('.', ',')} h`;
}

/** M41, M42 (v2.7) : les jours J0 sont traités comme valides mais « non certifiés ». */
export const J0_SOURCE = 'sonde J0, non certifiée';

/** M42 : « collecte (Top 1000, toutes les 2 h) », « , non certifiée » si `certified = false`. */
export function sourceText(snapshot: Snapshot): string {
  if (snapshot.source === 'j0_probe') return J0_SOURCE;
  const top = snapshot.thresholds.RANKING_TARGET_SIZE;
  const interval = collectIntervalH(snapshot);
  const cadence = interval === null ? '' : `, toutes les ${hoursText(interval)}`;
  return `collecte (Top ${String(top)}${cadence})${snapshot.certified ? '' : ', non certifiée'}`;
}

/** M42 (v2.7) : `last_run_at` absent ou illisible. */
export const UNKNOWN_LAST_RUN = 'dernière collecte inconnue';

const readable = (iso: string | null | undefined): iso is string => !!iso && !Number.isNaN(Date.parse(iso));

export function freshnessText(snapshot: Snapshot): string {
  return [
    `Données jusqu'au ${day(snapshot.D)} 23:59 UTC`,
    readable(snapshot.computed_at) ? `calculées le ${dateTimeUtc(snapshot.computed_at)}` : UNKNOWN_COMPUTED_AT,
    readable(snapshot.last_run_at) ? `dernière collecte ${dateTimeUtc(snapshot.last_run_at)}` : UNKNOWN_LAST_RUN,
    `source : ${sourceText(snapshot)}`,
  ].join(' · ');
}

/**
 * Bandeau permanent du mode J0 (M42 v2.7, remplace le bandeau de retard) : dates et jours lus dans le
 * snapshot, aucune durée écrite.
 */
export function j0Banner(snapshot: Snapshot): string | null {
  if (snapshot.source !== 'j0_probe') return null;
  const from = snapshot.j0?.first_run_at ? dateTimeUtc(snapshot.j0.first_run_at) : '…';
  const to = snapshot.j0?.last_run_at ? dateTimeUtc(snapshot.j0.last_run_at) : '…';
  const days = snapshot.j0?.days_exploitable;
  const list = days?.length ? days.map(day).join(', ') : 'aucun';
  return `Données de démonstration : sonde de faisabilité du ${from} au ${to} ; jours exploitables, non certifiés : ${list} ; pas de tendance calculable`;
}

/** Bandeau « Jour D incomplet » avec les raisons (M26), ou `null`. */
export function invalidDayBanner(snapshot: Snapshot): string | null {
  if (snapshot.day_valid) return null;
  const reasons = snapshot.reasons.length ? ` : ${snapshot.reasons.join(' ; ')}` : '';
  return `Jour ${day(snapshot.D)} incomplet${reasons}`;
}

export const STALE_BANNER = 'Données en retard';
