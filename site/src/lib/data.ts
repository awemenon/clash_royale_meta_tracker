/**
 * Lecture du snapshot au build (ARCHITECTURE §11.2) : le site ne lit que des fichiers JSON
 * produits par `tracker.analyze`, sans clé ni réseau.
 *
 * Ordre de recherche :
 * 1. `SITE_SNAPSHOT` (chemin d'un fichier, relatif au dossier `site/`) ;
 * 2. le dernier `../data/snapshots/AAAA-MM-JJ.json` (ordre des noms) ;
 * 3. à défaut, la fixture synthétique `test/fixtures/snapshot-j0.json`, signalée par un bandeau.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import type { Snapshot } from './types';

export const SNAPSHOT_DIR = '../data/snapshots';
export const FIXTURE_SNAPSHOT = 'test/fixtures/snapshot-j0.json';
const SNAPSHOT_NAME = /^\d{4}-\d{2}-\d{2}\.json$/;
export const SCHEMA_VERSION = 1;

export type Origin = 'env' | 'data' | 'fixture';

export interface Loaded {
  snapshot: Snapshot;
  origin: Origin;
  path: string;
}

export function latestSnapshotFile(dir: string): string | null {
  if (!existsSync(dir)) return null;
  const files = readdirSync(dir).filter((f) => SNAPSHOT_NAME.test(f)).sort();
  return files.length ? join(dir, files.at(-1)!) : null;
}

/** Contrôles de forme minimaux : un snapshot invalide fait échouer le build. */
export function validateSnapshot(data: unknown): Snapshot {
  const s = data as Snapshot;
  const fail = (why: string): never => {
    throw new Error(`snapshot invalide : ${why}`);
  };
  if (!s || typeof s !== 'object') fail('pas un objet');
  if (s.schema_version !== SCHEMA_VERSION) fail(`schema_version ${String(s.schema_version)} ≠ ${SCHEMA_VERSION}`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s.D)) fail('D');
  if (Number.isNaN(Date.parse(s.computed_at))) fail('computed_at');
  if (s.source !== 'collect' && s.source !== 'j0_probe') fail('source');
  if (!Array.isArray(s.segment_order) || !Array.isArray(s.window_order)) fail('ordres');
  for (const seg of s.segment_order) {
    for (const w of s.window_order) {
      const win = s.segments?.[seg]?.windows?.[w];
      if (!win || !Array.isArray(win.rows)) fail(`fenêtre ${seg}/${w} absente`);
    }
  }
  if (!Array.isArray(s.signals) || !Array.isArray(s.cards)) fail('signals ou cards');
  return s;
}

export function readSnapshot(path: string): Snapshot {
  return validateSnapshot(JSON.parse(readFileSync(path, 'utf-8')));
}

export function locateSnapshot(root: string, env: string | undefined): { path: string; origin: Origin } {
  if (env) return { path: resolve(root, env), origin: 'env' };
  const latest = latestSnapshotFile(resolve(root, SNAPSHOT_DIR));
  if (latest) return { path: latest, origin: 'data' };
  return { path: resolve(root, FIXTURE_SNAPSHOT), origin: 'fixture' };
}

let cache: Loaded | null = null;

/** Snapshot du build (mis en cache : toutes les pages lisent le même fichier). */
export function loadSnapshot(): Loaded {
  if (!cache) {
    const { path, origin } = locateSnapshot(process.cwd(), process.env.SITE_SNAPSHOT);
    cache = { snapshot: readSnapshot(path), origin, path };
  }
  return cache;
}
