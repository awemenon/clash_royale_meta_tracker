// Génère les snapshots synthétiques de test (site/test/fixtures/*.json). Outil de test seulement :
// les vrais snapshots viennent de `python -m tracker.analyze` (P2). Déterministe (graine fixe).
// Usage : `npm run fixtures` (réécrit les fichiers ; ils sont commités).
import { writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

// Seuils de départ du GDD (§10), tels que `analyze` les recopie dans le snapshot.
const THRESHOLDS = {
  CI_Z: 1.96,
  USAGE_MIN_DECKS: 200,
  WINRATE_MIN_GAMES: 100,
  WINRATE_CONFIDENT_GAMES: 400,
  REF_STRATUM_MIN_GAMES: 400,
  CARD_WINDOWS_DAYS: [3, 7, 14],
  WINDOW_MAX_INVALID_DAYS: { 1: 0, 3: 0, 7: 1, 14: 2 },
  SIGNAL_WINDOWS_DAYS: [3, 7],
  SIGNAL_MIN_DECKS: 1000,
  SIGNAL_MIN_APPEARANCES: 100,
  SIGNAL_Z_MIN: 3.0,
  SIGNAL_MIN_ABS_DELTA: 0.01,
  SIGNAL_MIN_REL_DELTA: 0.2,
  ANOMALY_MIN_DECKS: 500,
  ANOMALY_Z_MIN: 4.0,
  ANOMALY_MIN_ABS_DELTA: 0.02,
  ANOMALY_MIN_REL_DELTA: 0.5,
  ANOMALY_NEW_CARD_MIN_APPEARANCES: 30,
  PER_PLAYER_DAILY_CAP: 10,
  PER_PLAYER_DAILY_CAP_ENABLED: true,
  SEGMENT_BOUNDS: [100, 500, 1000],
  RANKING_TARGET_SIZE: 1000,
  COLLECT_INTERVAL_H: 3,
  CARD_WR_REFERENCE: 'stratified',
  SITE_STALE_AFTER_H: 30,
  SITE_SIGNALS_MAX: 10,
  SITE_TOP_CARDS: 10,
  SITE_DEFAULT_SEGMENT: 1000,
  SITE_DEFAULT_WINDOW: 7,
};

// Noms anglais et ids de l'API ; icônes factices (non résolues : le nom reste affiché, §11.3).
const CARDS = [
  [26000000, 'Knight'], [26000001, 'Archers'], [26000002, 'Goblins'], [26000003, 'Giant'],
  [26000004, 'P.E.K.K.A'], [26000005, 'Minions'], [26000006, 'Balloon'], [26000007, 'Witch'],
  [26000010, 'Skeletons'], [26000011, 'Valkyrie'], [26000012, 'Skeleton Army'], [26000014, 'Musketeer'],
  [26000015, 'Baby Dragon'], [26000017, 'Wizard'], [26000018, 'Mini P.E.K.K.A'], [26000021, 'Hog Rider'],
  [27000006, 'Tesla'], [27000008, 'X-Bow'], [28000000, 'Fireball'], [28000001, 'Arrows'],
  [28000004, 'Goblin Barrel'], [28000008, 'Zap'], [28000011, 'The Log'], [28000012, 'Tornado'],
];
const SEGMENTS = ['100', '500', '1000'];
const WINDOWS = ['1', '3', '7', '14', 'season'];
const DECKS_PER_DAY = { 100: 150, 500: 3400, 1000: 7900 }; // Top 100 à 1 j < USAGE_MIN_DECKS

function rng(seed) {
  let s = seed >>> 0;
  return () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 2 ** 32;
  };
}

const round = (x, d = 6) => Math.round(x * 10 ** d) / 10 ** d;

function wilson(k, n, z = THRESHOLDS.CI_Z) {
  if (n === 0) return null;
  const p = k / n;
  const den = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / den;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / den;
  return [round(Math.max(0, centre - half)), round(Math.min(1, centre + half))];
}

function winrateDisplay(games) {
  if (games < THRESHOLDS.WINRATE_MIN_GAMES) return 'hidden';
  if (games < THRESHOLDS.WINRATE_CONFIDENT_GAMES) return 'low_confidence';
  return 'ok';
}

function windowStats(rand, segment, days, complete, withDeltas) {
  const decks = DECKS_PER_DAY[segment] * days;
  const rows = [];
  CARDS.forEach(([id], index) => {
    // Popularité décroissante avec du bruit ; quelques cartes absentes du Top 100.
    const base = 0.42 / (1 + index * 0.35);
    if (segment === '100' && index % 7 === 6) return;
    const usage0 = base * (0.8 + 0.4 * rand());
    const appearances = Math.max(1, Math.round(usage0 * decks));
    const mirror = Math.round(appearances * usage0 * 0.5);
    const draws = Math.round((appearances - mirror) * 0.02);
    const gamesWr = appearances - mirror - draws;
    const wins = Math.round(gamesWr * (0.53 + 0.06 * rand()));
    const losses = gamesWr - wins;
    const evo = Math.round(appearances * (index % 3 === 0 ? 0.4 * rand() : 0));
    const hero = Math.round(appearances * (index % 5 === 0 ? 0.2 * rand() : 0));
    const delta = withDeltas ? round((rand() - 0.5) * 0.03) : null;
    rows.push({
      card_id: id,
      appearances,
      mirror_appearances: mirror,
      wins,
      losses,
      draws,
      games_wr: gamesWr,
      evo_appearances: evo,
      hero_appearances: hero,
      usage: round(appearances / decks),
      usage_ci: wilson(appearances, decks),
      winrate: gamesWr ? round(wins / gamesWr) : null,
      winrate_ci: wilson(wins, gamesWr),
      mirror_rate: round(mirror / appearances),
      evo_share: round(evo / appearances),
      hero_share: round(hero / appearances),
      delta,
      rel_delta: delta === null ? null : round(delta / (appearances / decks - delta)),
      winrate_delta: null,
      // M44 (D56) : laissé vide tant que tracker.analyze ne le produit pas.
      wr_rel: null,
      wr_rel_ci: null,
      ref_c: null,
      ref_stratified: null,
      display: {
        usage: decks >= THRESHOLDS.USAGE_MIN_DECKS ? 'ok' : 'insufficient',
        winrate: winrateDisplay(gamesWr),
      },
    });
  });
  return {
    decks,
    complete,
    days_used: days,
    ref_wr: null,
    ref_wr_ci: null,
    ref_games: null,
    ref_display: 'hidden',
    unranked_share: null,
    rows,
  };
}

function snapshot({ seed, D, seasonDay, source, j0, computedAt, lastRunAt, signals }) {
  const rand = rng(seed);
  const segments = {};
  for (const segment of SEGMENTS) {
    const windows = {};
    for (const w of WINDOWS) {
      const wanted = w === 'season' ? seasonDay : Number(w);
      const available = source === 'j0_probe' ? Math.min(wanted, 1) : Math.min(wanted, seasonDay);
      const complete = source === 'j0_probe' ? wanted === 1 : available === wanted;
      const withDeltas = source !== 'j0_probe' && w !== 'season' && Number(w) * 2 <= seasonDay;
      windows[w] = windowStats(rand, segment, available, complete, withDeltas);
    }
    segments[segment] = { windows };
  }
  return {
    schema_version: 1,
    D,
    season_id: '2026-11',
    computed_at: computedAt,
    last_run_at: lastRunAt,
    source,
    j0,
    day_valid: true,
    reasons: [],
    config_hash: 'fixture00000000',
    git_sha: 'fixture',
    thresholds: THRESHOLDS,
    segment_order: SEGMENTS,
    window_order: WINDOWS,
    segments,
    signals,
    cards: CARDS.map(([id, name]) => ({
      id,
      name,
      icon: `https://api-assets.clashroyale.com/cards/300/fixture-${id}.png`,
    })),
  };
}

function signal(card_id, segment, window, type, u0, u1, z, a1, n1, games, top100_lead = false) {
  const delta = round(u1 - u0);
  const wins = Math.round(games * 0.56);
  return {
    card_id, segment, window, type,
    direction: delta >= 0 ? 'up' : 'down',
    u0, u1, delta,
    rel_delta: u0 ? round(delta / u0) : null,
    z, a1, n1,
    games_wr: games,
    winrate: games ? round(wins / games) : null,
    winrate_ci: wilson(wins, games),
    wr_rel: null,
    wr_rel_ci: null,
    winrate_display: winrateDisplay(games),
    top100_lead,
  };
}

const j0 = snapshot({
  seed: 20261113,
  D: '2026-11-13',
  seasonDay: 12,
  source: 'j0_probe',
  j0: { from: '2026-11-12T13:17:00Z', to: '2026-11-14T13:17:00Z', hours: 48 },
  computedAt: '2026-11-14T13:40:00Z',
  lastRunAt: '2026-11-14T13:17:00Z',
  signals: [], // mode J0 : pas de tendance calculable
});

const collect = snapshot({
  seed: 20261120,
  D: '2026-11-20',
  seasonDay: 19,
  source: 'collect',
  j0: null,
  computedAt: '2026-11-21T03:52:00Z',
  lastRunAt: '2026-11-21T03:17:00Z',
  signals: [
    signal(26000021, '1000', 7, 'RISING', 0.1, 0.15, 3.38, 8295, 55300, 7000),
    signal(26000006, '100', 7, 'RISING', 0.05, 0.081, 3.9, 85, 1050, 70, true),
    signal(28000012, '500', 3, 'RISING', 0.08, 0.104, 4.6, 1061, 10200, 900),
    signal(26000007, '1000', 7, 'FALLING', 0.15, 0.1, -3.38, 5530, 55300, 4800),
    signal(26000007, '1000', 3, 'RISING', 0.09, 0.11, 3.1, 2607, 23700, 2200),
    signal(28000004, '1000', 1, 'ANOMALY', 0.1, 0.16, 6.32, 1264, 7900, 1100),
  ],
});

writeFileSync(join(here, 'snapshot-j0.json'), JSON.stringify(j0) + '\n');
writeFileSync(join(here, 'snapshot-collect.json'), JSON.stringify(collect) + '\n');
console.log('fixtures écrites : snapshot-j0.json, snapshot-collect.json');
