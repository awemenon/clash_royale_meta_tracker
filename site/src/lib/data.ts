/**
 * Lecture des données au build (ARCHITECTURE §11.2, §11.7) : le site ne lit que des fichiers JSON
 * produits par `tracker.analyze`, sans clé ni réseau. Un « dossier de données » a la forme de
 * `data/` : `snapshots/AAAA-MM-JJ.json` et `site/series-<saison>.json`.
 *
 * Ordre de recherche du dossier :
 * 1. `SITE_DATA_DIR` (relatif au dossier `site/`) ;
 * 2. `../data`, s'il contient au moins un snapshot ;
 * 3. à défaut, les données synthétiques `test/fixtures/collect`, signalées par un bandeau,
 *    **seulement** si `SITE_ALLOW_FIXTURE=1` (développement, CI). Sans cette variable (build de
 *    production sur Vercel), l'absence de données fait échouer le build (D63 (2)).
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { daySignals } from './signals';
import type { Series, SeriesCard, Signal, Snapshot } from './types';

export const DATA_DIR = '../data';
export const FIXTURE_DIR = 'test/fixtures/collect';
/** Schéma produit par `tracker.analyze` depuis L92 (D108, M46) ; `/1` reste lu (anciens fichiers, D98). */
export const SNAPSHOT_SCHEMA = 'card_snapshot/2';
export const SNAPSHOT_SCHEMAS: readonly string[] = ['card_snapshot/1', 'card_snapshot/2'];
/** Variable qui autorise le repli sur la fixture synthétique (dev, CI ; jamais sur Vercel). */
export const ALLOW_FIXTURE_ENV = 'SITE_ALLOW_FIXTURE';
export const SERIES_SCHEMA = 'card_series/2';
export const SERIES_SCHEMAS: readonly string[] = ['card_series/1', 'card_series/2'];
const SNAPSHOT_NAME = /^\d{4}-\d{2}-\d{2}\.json$/;
const SERIES_NAME = /^series-(\d{4}-\d{2})\.json$/;
/** S3 : historique des signaux de la carte sur les 14 derniers jours (GDD §10.8). */
export const SIGNAL_HISTORY_DAYS = 14;

export type Origin = 'env' | 'data' | 'fixture';

export interface Loaded {
  snapshot: Snapshot;
  origin: Origin;
  dir: string;
  path: string;
}

export function snapshotFiles(dir: string): string[] {
  const snapDir = join(dir, 'snapshots');
  if (!existsSync(snapDir)) return [];
  return readdirSync(snapDir).filter((f) => SNAPSHOT_NAME.test(f)).sort().map((f) => join(snapDir, f));
}

export function latestSnapshotFile(dir: string): string | null {
  return snapshotFiles(dir).at(-1) ?? null;
}

/** Contrôles de forme : un fichier qui n'est pas au schéma attendu fait échouer le build. */
export function validateSnapshot(data: unknown): Snapshot {
  const s = data as Snapshot;
  const fail = (why: string): never => {
    throw new Error(`snapshot invalide : ${why}`);
  };
  if (!s || typeof s !== 'object') fail('pas un objet');
  if (!SNAPSHOT_SCHEMAS.includes(s.schema)) fail(`schema ${String(s.schema)} ∉ ${SNAPSHOT_SCHEMAS.join(', ')}`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s.D)) fail('D');
  if (s.computed_at !== null && Number.isNaN(Date.parse(s.computed_at))) fail('computed_at');
  if (s.source !== 'collect' && s.source !== 'j0_probe') fail('source');
  if (!Array.isArray(s.windows) || !s.segments || typeof s.segments !== 'object') fail('fenêtres ou segments');
  if (!Object.keys(s.segments).length) fail('aucun segment');
  for (const [seg, stats] of Object.entries(s.segments)) {
    for (const w of s.windows) {
      const win = stats?.windows?.[w];
      if (!win || !Array.isArray(win.cards) || !win.reference || !win.totals || !win.window) fail(`fenêtre ${seg}/${w}`);
    }
  }
  if (!Array.isArray(s.signals) || !s.cards || typeof s.cards !== 'object' || Array.isArray(s.cards)) fail('signals ou cards');
  if (!s.thresholds || typeof s.thresholds !== 'object') fail('thresholds');
  return s;
}

export function validateSeries(data: unknown): Series {
  const s = data as Series;
  if (!s || typeof s !== 'object' || !SERIES_SCHEMAS.includes(s.schema)) {
    throw new Error(`séries invalides : schema ∉ ${SERIES_SCHEMAS.join(', ')}`);
  }
  if (!/^\d{4}-\d{2}$/.test(s.season_id) || !Array.isArray(s.days) || !Array.isArray(s.totals) || !Array.isArray(s.cards)) {
    throw new Error('séries invalides : en-tête ou listes');
  }
  return s;
}

export function readSnapshot(path: string): Snapshot {
  return validateSnapshot(JSON.parse(readFileSync(path, 'utf-8')));
}

export function readSeries(path: string): Series {
  return validateSeries(JSON.parse(readFileSync(path, 'utf-8')));
}

export function locateData(
  root: string,
  env: string | undefined,
  allowFixture: string | undefined = undefined,
): { dir: string; origin: Origin } {
  if (env) return { dir: resolve(root, env), origin: 'env' };
  const data = resolve(root, DATA_DIR);
  if (latestSnapshotFile(data)) return { dir: data, origin: 'data' };
  if (allowFixture === '1') return { dir: resolve(root, FIXTURE_DIR), origin: 'fixture' };
  throw new Error(
    `aucun snapshot dans ${data}/snapshots : build refusé, pour ne pas publier de données synthétiques. ` +
      `En production, le dossier data/ doit être commité (site-data.yml). En développement ou en CI, ` +
      `poser ${ALLOW_FIXTURE_ENV}=1 pour construire sur la fixture ${FIXTURE_DIR}, ou SITE_DATA_DIR=<dossier>.`,
  );
}

/** Saisons dont un fichier de séries existe, par ordre chronologique. */
export function seriesSeasons(dir: string): string[] {
  const siteDir = join(dir, 'site');
  if (!existsSync(siteDir)) return [];
  return readdirSync(siteDir).map((f) => SERIES_NAME.exec(f)?.[1]).filter((s): s is string => !!s).sort();
}

/** Méthode de comptage des fichiers `/1`, qui ne la portent pas (ARCHITECTURE §11.7). */
export const LEGACY_METHOD = 'recent_cap_v1';

/** Méthode de comptage d'un snapshot (`thresholds.CARD_STATS_METHOD`, M41 v2.13 (4)). */
export function snapshotMethod(snapshot: Pick<Snapshot, 'thresholds'>): string {
  const method = snapshot.thresholds.CARD_STATS_METHOD;
  return typeof method === 'string' && method ? method : LEGACY_METHOD;
}

/** Méthode de comptage d'une série de saison (`card_stats_method`). */
export function seriesMethod(series: Pick<Series, 'card_stats_method'>): string {
  return series.card_stats_method || LEGACY_METHOD;
}

/**
 * M41 v2.13 (2) : aucune série ne mélange deux méthodes. La série de la saison du snapshot du jour
 * n'est montrée que si elle a la même méthode que lui (les deux sont sur la même page S3) ; la
 * série d'une saison passée est publiée avec sa propre méthode et ne se combine avec rien.
 */
export function seriesUsable(series: Pick<Series, 'season_id' | 'card_stats_method'>, current: Pick<Snapshot, 'season_id' | 'thresholds'>): boolean {
  return series.season_id !== current.season_id || seriesMethod(series) === snapshotMethod(current);
}

/**
 * Q54 (b), D115 : série d'une **saison passée** calculée avec une autre méthode que le snapshot du
 * jour. Elle est tracée avec sa propre méthode (`seriesUsable` vrai) et la page la nomme ; H2 ne
 * vaut que pour la saison du snapshot du jour.
 */
export function seriesPastOtherMethod(series: Pick<Series, 'season_id' | 'card_stats_method'>, current: Pick<Snapshot, 'season_id' | 'thresholds'>): boolean {
  return series.season_id !== current.season_id && seriesMethod(series) !== snapshotMethod(current);
}

/** Jours `[D − days + 1, D]`, du plus récent au plus ancien. */
export function historyDays(D: string, days = SIGNAL_HISTORY_DAYS): string[] {
  const base = Date.parse(`${D}T00:00:00Z`);
  return Array.from({ length: days }, (_, i) => new Date(base - i * 86_400_000).toISOString().slice(0, 10));
}

/**
 * Snapshots conservés utilisables pour l'historique S3 de `[D − 13, D]` : ceux de la méthode
 * `method` (celle du snapshot du jour). Un snapshot d'une autre méthode est traité comme absent
 * (« pas de données », M41 v2.13 (3)) : jamais de mélange.
 */
function historySnapshots(dir: string, D: string, method: string, days: number): Snapshot[] {
  const range = new Set(historyDays(D, days));
  return snapshotFiles(dir)
    .reverse()
    .map((path) => readSnapshot(path))
    .filter((s) => range.has(s.D) && snapshotMethod(s) === method);
}

/** Signaux des snapshots de `[D − 13, D]` (le jour `D` compris) de la méthode `method`, du plus récent au plus ancien. */
export function signalHistory(dir: string, D: string, method: string, days = SIGNAL_HISTORY_DAYS): { day: string; signal: Signal }[] {
  const out: { day: string; signal: Signal }[] = [];
  for (const s of historySnapshots(dir, D, method, days)) {
    for (const signal of daySignals(s)) out.push({ day: s.D, signal });
  }
  return out;
}

/** Jours de `[D − 13, D]` sans snapshot conservé de la méthode `method` : « pas de données » sur S3. */
export function historyNoData(dir: string, D: string, method: string, days = SIGNAL_HISTORY_DAYS): string[] {
  const have = new Set(historySnapshots(dir, D, method, days).map((s) => s.D));
  return historyDays(D, days).filter((d) => !have.has(d));
}

let cache: Loaded | null = null;

/** Snapshot du build (mis en cache : toutes les pages lisent le même fichier). */
export function loadSnapshot(): Loaded {
  if (!cache) {
    const { dir, origin } = locateData(process.cwd(), process.env.SITE_DATA_DIR, process.env[ALLOW_FIXTURE_ENV]);
    const path = latestSnapshotFile(dir);
    if (!path) throw new Error(`aucun snapshot dans ${dir}/snapshots`);
    cache = { snapshot: readSnapshot(path), origin, dir, path };
  }
  return cache;
}

const seriesCache = new Map<string, { series: Series; byCard: Map<number, SeriesCard[]> }>();

/** Séries d'une saison, indexées par carte (ordre du fichier : jour, segment). */
export function loadSeries(season: string): { series: Series; byCard: Map<number, SeriesCard[]> } | null {
  const { dir } = loadSnapshot();
  if (!seriesCache.has(season)) {
    const path = join(dir, 'site', `series-${season}.json`);
    if (!existsSync(path)) return null;
    const series = readSeries(path);
    const byCard = new Map<number, SeriesCard[]>();
    for (const c of series.cards) {
      const list = byCard.get(c.card_id) ?? [];
      list.push(c);
      byCard.set(c.card_id, list);
    }
    seriesCache.set(season, { series, byCard });
  }
  return seriesCache.get(season)!;
}
