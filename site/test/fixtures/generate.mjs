// Génère les données synthétiques de test du site, au schéma `card_snapshot/2` / `card_series/2`
// (docs/snapshot.schema.json, ARCHITECTURE §11.7 ; comptes pondérés D108, `signal_readiness` M46), plus un
// snapshot `card_snapshot/1` (collect/snapshots/2026-11-12.json) gardé pour la lecture des anciens fichiers. Outil de test seulement : les vraies données
// viennent de `python -m tracker.analyze` (P2). Les règles de `analyze` (fenêtres M35, deltas M36,
// Wilson M37, affichage M38, signaux M39/M40, références M43/M44) sont reprises ici sous une forme
// simplifiée pour obtenir des fichiers cohérents. Déterministe (aucun aléa hors graine).
//
// Arborescence produite (même forme que `data/`) :
//   collect/snapshots/<D>.json, collect/site/series-<saison>.json  (collecte, deux saisons)
//   j0/snapshots/<D>.json,      j0/site/series-<saison>.json       (sonde J0)
// Usage : `npm run fixtures` (réécrit les fichiers ; ils sont commités).
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

// Seuils tels que `tracker.analyze.thresholds()` les recopie (valeurs de `tracker/config.py`, GDD §10).
// Cadence D62 : COLLECT_INTERVAL_H = 2 ; valeurs dérivées comme dans config.py.
const COLLECT_INTERVAL_H = 2;
const COLLECT_SLOTS_MISSED_TOLERATED = 1;
const COLLECT_SLOT_TOLERANCE_MIN = (COLLECT_INTERVAL_H * 60) / 3; // 40 min
const T = {
  // D59 (3) : cadence recopiée dans le snapshot (lue par M42 et S4). Placée dans `thresholds` (objet
  // libre du schéma `card_snapshot/1`) en attendant l'ajout côté `tracker.analyze`.
  COLLECT_INTERVAL_H,
  SEGMENT_BOUNDS: [100, 500, 1000], RANKING_TARGET_SIZE: 1000, DECK_SIZE: 8, PER_PLAYER_DAILY_CAP: 10,
  PER_PLAYER_DAILY_CAP_ENABLED: true, CARD_STATS_BATTLE_TYPES: ['pathOfLegend'], CARD_SPLIT_VARIANTS: false,
  CARD_WINRATE_EXCLUDES_MIRRORS: true, CARD_WINRATE_EXCLUDES_DRAWS: true, CARD_DAY_CLOSE_LAG_H: COLLECT_INTERVAL_H,
  J0_CARD_DAY_CLOSE_LAG_H: 1, CARD_STATS_RECOMPUTE_DAYS: 2, SEASON_RESET_HOUR_UTC: 8,
  // 4 h 40 = 14/3 h, publié arrondi à 6 décimales (4,666667)
  COLLECT_MAX_GAP_H: (1 + COLLECT_SLOTS_MISSED_TOLERATED) * COLLECT_INTERVAL_H + COLLECT_SLOT_TOLERANCE_MIN / 60,
  USAGE_MIN_DECKS: 200, WINRATE_MIN_GAMES: 100, WINRATE_CONFIDENT_GAMES: 400, CARD_WINDOWS_DAYS: [3, 7, 14],
  WINDOW_MAX_INVALID_DAYS: { 1: 0, 3: 0, 7: 1, 14: 2 }, CI_Z: 1.96, CARD_WR_REFERENCE: 'stratified',
  REF_STRATUM_MIN_GAMES: 400, SIGNAL_WINDOWS_DAYS: [3, 7], SIGNAL_MIN_DECKS: 1000, SIGNAL_MIN_APPEARANCES: 100,
  SIGNAL_Z_MIN: 3.0, SIGNAL_MIN_ABS_DELTA: 0.01, SIGNAL_MIN_REL_DELTA: 0.2, ANOMALY_MIN_DECKS: 500,
  ANOMALY_Z_MIN: 4.0, ANOMALY_MIN_ABS_DELTA: 0.02, ANOMALY_MIN_REL_DELTA: 0.5, ANOMALY_NEW_CARD_MIN_APPEARANCES: 30,
  ANOMALY_BASELINE_DAYS: 7, SERIES_ROLLING_USAGE_DAYS: 7, SITE_STALE_AFTER_H: 30, SITE_SIGNALS_MAX: 10,
  SITE_TOP_CARDS: 10, SITE_DEFAULT_SEGMENT: 1000, SITE_DEFAULT_WINDOW: 7,
  // v2.11 (M42, M46) et v2.13–v2.14 (D108, D111)
  ANALYZE_TIME_UTC: '03:50', SIGNAL_READINESS_HORIZON_DAYS: 35,
  CARD_STATS_METHOD: 'player_weight_v1', WEIGHT_DECIMALS: 6, WILSON_N_MODE: 'sum_w',
};
// Clés absentes des snapshots `/1` (antérieurs à la v2.11 / v2.13).
const T_V1 = Object.fromEntries(Object.entries(T).filter(([k]) => !['ANALYZE_TIME_UTC', 'SIGNAL_READINESS_HORIZON_DAYS',
  'CARD_STATS_METHOD', 'WEIGHT_DECIMALS', 'WILSON_N_MODE'].includes(k)));
const WINDOWS = ['1', '3', '7', '14', 'season'];
const SEGMENTS = T.SEGMENT_BOUNDS;

// Noms anglais et ids de l'API ; icônes réelles lues dans `card-icons.json` (D86 (1), voir son `_doc`).
const CARDS = [
  [26000000, 'Knight', 'Common', 3], [26000001, 'Archers', 'Common', 3], [26000002, 'Goblins', 'Common', 2],
  [26000003, 'Giant', 'Rare', 5], [26000004, 'P.E.K.K.A', 'Epic', 7], [26000005, 'Minions', 'Common', 3],
  [26000006, 'Balloon', 'Epic', 5], [26000007, 'Witch', 'Epic', 5], [26000010, 'Skeletons', 'Common', 1],
  [26000011, 'Valkyrie', 'Rare', 4], [26000012, 'Skeleton Army', 'Epic', 3], [26000014, 'Musketeer', 'Rare', 4],
  [26000015, 'Baby Dragon', 'Epic', 4], [26000017, 'Wizard', 'Rare', 5], [26000018, 'Mini P.E.K.K.A', 'Rare', 4],
  [26000021, 'Hog Rider', 'Rare', 4], [27000006, 'Tesla', 'Common', 4], [27000008, 'X-Bow', 'Epic', 6],
  [28000000, 'Fireball', 'Rare', 4], [28000001, 'Arrows', 'Common', 3], [28000004, 'Goblin Barrel', 'Epic', 3],
  [28000008, 'Zap', 'Common', 2], [28000011, 'The Log', 'Legendary', 2], [28000012, 'Tornado', 'Epic', 3],
];
const HOG = 26000021, WITCH = 26000007, BALLOON = 26000006, BARREL = 28000004, TORNADO = 28000012;

// Liens `iconUrls.medium` réels par id (champ `icon` du snapshot, chargé depuis l'API sans copie, §11.3).
const ICONS = JSON.parse(readFileSync(join(here, 'card-icons.json'), 'utf8')).cards;
// Carte publiée sans icône (`icon = null`) : cas du repli d'icône (D86 (2)). Tornado figure dans les
// signaux et le tableau, donc le repli est visible sur l'accueil comme sur /cartes/.
const NO_ICON = new Set([TORNADO]);
function iconOf(id) {
  if (NO_ICON.has(id)) return null;
  const url = ICONS[String(id)]?.medium;
  if (!url) throw new Error(`card-icons.json : icône manquante pour ${id}`);
  return url;
}

const DECKS_PER_DAY = { 100: 190, 500: 3400, 1000: 7900 }; // Top 100 à 1 j < USAGE_MIN_DECKS
const UNRANKED_SHARE = { 100: 0.85, 500: 0.7, 1000: 0.6 }; // M33 : adversaires hors segment
const SEASONS = {
  '2026-10': ['2026-10-05', '2026-11-02'], '2026-11': ['2026-11-02', '2026-12-07'], '2026-12': ['2026-12-07', '2027-01-04'],
};

// --- outils ---------------------------------------------------------------------------------

const DAY_MS = 86_400_000;
const addDays = (d, k) => new Date(Date.parse(`${d}T00:00:00Z`) + k * DAY_MS).toISOString().slice(0, 10);
const range = (from, to) => {
  const out = [];
  for (let d = from; d <= to; d = addDays(d, 1)) out.push(d);
  return out;
};
const round = (x) => (x === null ? null : Math.round(x * 1e6) / 1e6 + 0);
const roundAll = (o) =>
  typeof o === 'number' ? (Number.isInteger(o) ? o : round(o))
    : Array.isArray(o) ? o.map(roundAll)
      : o && typeof o === 'object' ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, roundAll(v)])) : o;
const div = (a, b) => (b ? a / b : null);

/** Bruit déterministe dans [0, 1) à partir d'une clé texte. */
function noise(key) {
  let h = 2166136261;
  for (const ch of key) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0;
  h = Math.imul(h ^ (h >>> 15), 2246822507) >>> 0;
  h = Math.imul(h ^ (h >>> 13), 3266489909) >>> 0;
  return ((h ^ (h >>> 16)) >>> 0) / 2 ** 32;
}

function wilson(k, n, z = T.CI_Z) {
  if (!n) return null;
  const p = k / n;
  const den = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / den;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / den;
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}
const usageDisplay = (decks) => (decks >= T.USAGE_MIN_DECKS ? 'shown' : 'insufficient');
const winrateDisplay = (g) => (g < T.WINRATE_MIN_GAMES ? 'hidden' : g < T.WINRATE_CONFIDENT_GAMES ? 'low_confidence' : 'shown');

/** Heures d'un jour dans une saison (le jour du reset est partagé : 8 h et 16 h). */
function hoursIn(season, d) {
  const [start, next] = SEASONS[season];
  if (d === start) return 24 - T.SEASON_RESET_HOUR_UTC;
  if (d === next) return T.SEASON_RESET_HOUR_UTC;
  return d > start && d < next ? 24 : 0;
}
const isResetDay = (d) => Object.values(SEASONS).some(([s]) => s === d);

// --- comptes quotidiens synthétiques ---------------------------------------------------------

const TOTALS_KEYS = ['decks', 'sides_unranked', 'wins', 'losses', 'draws', 'wins_opp_out', 'losses_opp_out', 'variant_known',
  'decks_w2', 'games_w2', 'games_opp_out_w2', 'sides_raw'];
const COUNT_KEYS = ['appearances', 'mirror_appearances', 'wins', 'losses', 'draws', 'wins_opp_out', 'losses_opp_out', 'evo_appearances', 'hero_appearances', 'variant_known'];
const CARD_KEYS = [...COUNT_KEYS, 'games_wr_w2', 'games_opp_out_w2'];
// D108 : comptes pondérés synthétiques. Les comptes entiers d'un (jour, segment) sont multipliés par
// WEIGHT_SCALE (7/8 : sommes exactes en binaire, invariants M33 exacts, comptes décimaux ; valeur choisie
// pour garder les signaux scénarisés de la fixture) ; Σw² = W2_SHARE × Σw.
const WEIGHT_SCALE = () => 0.875;
const W2_SHARE = 0.8;
const RAW_PER_DECK = 1.4; // sides_raw ≈ 1,4 × decks avant pondération

/** Usage « vrai » d'une carte un jour donné : popularité, tendances scénarisées, bruit. */
function trueUsage(index, id, seg, d) {
  const t = (Date.parse(d) - Date.parse('2026-11-02')) / DAY_MS; // jours depuis le reset de novembre
  let u = 0.42 / (1 + index * 0.35);
  if (id === HOG && t > 6) u *= 1 + 0.06 * (t - 6); // monte sur la saison
  if (id === WITCH && t > 6) u *= Math.max(0.45, 1 - 0.05 * (t - 6)); // chute
  if (id === BALLOON && seg === 100 && t > 10) u *= 1 + 0.12 * (t - 10); // le Top 100 d'abord
  if (id === TORNADO && t > 15) u *= 1.5;
  if (id === BARREL && d === '2026-11-20') u *= 1.8; // rupture d'un jour
  return Math.min(0.95, u * (0.95 + 0.1 * noise(`u|${id}|${seg}|${d}`)));
}

function dayTotals(season, d, seg) {
  const hours = hoursIn(season, d);
  const decks = Math.round((DECKS_PER_DAY[seg] * hours) / 24 * (0.9 + 0.2 * noise(`n|${seg}|${d}`)));
  const draws = Math.round(decks * 0.02);
  const unranked = Math.round(decks * UNRANKED_SHARE[seg]);
  const outDecisive = Math.round(unranked * 0.98);
  const winsOut = Math.round(outDecisive * 0.62);
  const inDecisive = decks - draws - outDecisive;
  const winsIn = Math.round(inDecisive * 0.5);
  return {
    decks, sides_unranked: unranked,
    wins: winsIn + winsOut, losses: decks - draws - winsIn - winsOut, draws,
    wins_opp_out: winsOut, losses_opp_out: outDecisive - winsOut, variant_known: decks,
  };
}

/** Comptes entiers → comptes pondérés (sommes de poids), Σw², sides_raw (entier). */
function weighTotals(t, scale) {
  const w = Object.fromEntries(Object.entries(t).map(([k, v]) => [k, v * scale]));
  return {
    ...w, sides_raw: Math.round(t.decks * RAW_PER_DECK), decks_w2: w.decks * W2_SHARE,
    games_w2: (w.wins + w.losses) * W2_SHARE, games_opp_out_w2: (w.wins_opp_out + w.losses_opp_out) * W2_SHARE,
  };
}
function weighCard(c, scale) {
  const w = Object.fromEntries(Object.entries(c).map(([k, v]) => [k, v * scale]));
  return { ...w, games_wr_w2: (w.wins + w.losses) * W2_SHARE, games_opp_out_w2: (w.wins_opp_out + w.losses_opp_out) * W2_SHARE };
}

function dayCard(d, seg, index, id, decks) {
  if (seg === 100 && index % 7 === 5) return null; // quelques cartes absentes du Top 100
  const u = trueUsage(index, id, seg, d);
  const appearances = Math.round(u * decks);
  if (!appearances) return null;
  const mirror = Math.round(appearances * u * 0.5);
  const draws = Math.round((appearances - mirror) * 0.02);
  const games = appearances - mirror - draws;
  const gOut = Math.round(games * UNRANKED_SHARE[seg]);
  const effect = (noise(`e|${id}`) - 0.5) * 0.08 + (noise(`w|${id}|${seg}|${d}`) - 0.5) * 0.04;
  const winsOut = Math.round(gOut * (0.62 + effect));
  const winsIn = Math.round((games - gOut) * (0.5 + effect));
  return {
    appearances, mirror_appearances: mirror, wins: winsIn + winsOut, losses: games - winsIn - winsOut, draws,
    wins_opp_out: winsOut, losses_opp_out: gOut - winsOut,
    evo_appearances: index % 3 === 0 ? Math.round(appearances * 0.35) : 0,
    hero_appearances: index % 5 === 0 ? Math.round(appearances * 0.15) : 0,
    variant_known: appearances,
  };
}

/** Données d'une source : comptes par (saison, jour, segment) et statut des jours. */
function buildData(days, status, weighted = true) {
  const totals = new Map();
  const stats = new Map();
  for (const season of Object.keys(SEASONS)) {
    for (const d of days) {
      if (!hoursIn(season, d)) continue;
      for (const seg of SEGMENTS) {
        const key = `${season}|${d}|${seg}`;
        const raw = dayTotals(season, d, seg);
        const scale = weighted ? WEIGHT_SCALE(seg, d) : 1; // `/1` : comptes entiers (plafond)
        totals.set(key, weighTotals(raw, scale));
        const cards = new Map();
        CARDS.forEach(([id], index) => {
          const c = dayCard(d, seg, index, id, raw.decks);
          if (c) cards.set(id, weighCard(c, scale));
        });
        stats.set(key, cards);
      }
    }
  }
  return { totals, stats, status, valid: (d) => status.get(d)?.length === 0, reasons: (d) => status.get(d) ?? ['quality_daily absent'] };
}

// --- métriques (miroir simplifié de tracker/analyze.py) ---------------------------------------

function references(t) {
  const n = t.wins + t.losses;
  const nOut = t.wins_opp_out + t.losses_opp_out;
  const nIn = n - nOut;
  const winsIn = t.wins - t.wins_opp_out;
  // M37 v2.14 (WILSON_N_MODE = sum_w) : n = Σw ; les Σw² ne servent qu'à la mesure
  return {
    ref_wr: div(t.wins, n), ref_wr_n: n, ref_wr_ci: wilson(t.wins, n),
    ref_wr_in: div(winsIn, nIn), ref_wr_in_n: nIn, ref_wr_in_ci: wilson(winsIn, nIn),
    ref_wr_out: div(t.wins_opp_out, nOut), ref_wr_out_n: nOut, ref_wr_out_ci: wilson(t.wins_opp_out, nOut),
    stratified: nIn >= T.REF_STRATUM_MIN_GAMES && nOut >= T.REF_STRATUM_MIN_GAMES,
    display: winrateDisplay(n),
  };
}

const EMPTY_COUNTS = Object.fromEntries(CARD_KEYS.map((k) => [k, 0]));

function cardMetrics(c, decks, ref) {
  const games = c.wins + c.losses;
  const gOut = c.wins_opp_out + c.losses_opp_out;
  const gIn = games - gOut;
  const winsIn = c.wins - c.wins_opp_out;
  const winrate = div(c.wins, games);
  const winrateCi = wilson(c.wins, games);
  let refC = null;
  const stratified = Boolean(ref.stratified);
  if (games) refC = stratified ? (gIn * ref.ref_wr_in + gOut * ref.ref_wr_out) / games : ref.ref_wr;
  const wrRel = winrate === null || refC === null ? null : winrate - refC;
  return {
    ...Object.fromEntries(COUNT_KEYS.map((k) => [k, c[k]])),
    decks, usage: div(c.appearances, decks), usage_ci: wilson(c.appearances, decks),
    games_wr: games, games_wr_w2: c.games_wr_w2, winrate, winrate_ci: winrateCi, g_in: gIn, g_out: gOut,
    g_out_w2: c.games_opp_out_w2,
    winrate_in: div(winsIn, gIn), winrate_in_ci: wilson(winsIn, gIn),
    ref_c: refC, ref_stratified: stratified, wr_rel: wrRel,
    wr_rel_ci: wrRel === null ? null : [winrateCi[0] - refC, winrateCi[1] - refC],
    mirror_rate: div(c.mirror_appearances, c.appearances),
    evo_share: div(c.evo_appearances, c.variant_known), hero_share: div(c.hero_appearances, c.variant_known),
    display: { usage: usageDisplay(decks), winrate: winrateDisplay(games), winrate_in: winrateDisplay(gIn) },
  };
}

/** M35 : fenêtre de `length` jours (ou la saison si `null`) finissant à `end`. */
function window(data, season, seg, end, length) {
  const [start] = SEASONS[season];
  let days, expected, maxInvalid;
  if (length === null) {
    days = range(start, end).filter((d) => hoursIn(season, d));
    expected = days.length;
    maxInvalid = null;
  } else {
    days = range(addDays(end, 1 - length), end).filter((d) => hoursIn(season, d));
    expected = length;
    maxInvalid = T.WINDOW_MAX_INVALID_DAYS[length];
  }
  const invalid = days.filter((d) => !data.valid(d));
  const totals = Object.fromEntries(TOTALS_KEYS.map((k) => [k, 0]));
  const cards = new Map();
  const used = [];
  let empty = false;
  for (const d of days) {
    const t = data.totals.get(`${season}|${d}|${seg}`);
    if (!data.valid(d)) {
      if (maxInvalid !== null && (!t || !t.decks)) empty = true; // M35 (2) : decks > 0 chaque jour
      continue;
    }
    if (!t || !t.decks) { empty = true; continue; }
    used.push(d);
    for (const k of TOTALS_KEYS) totals[k] += t[k];
    for (const [id, c] of data.stats.get(`${season}|${d}|${seg}`)) {
      const acc = cards.get(id) ?? { ...EMPTY_COUNTS };
      for (const k of CARD_KEYS) acc[k] += c[k];
      cards.set(id, acc);
    }
  }
  const complete = days.length > 0 && days.length === expected && !empty && (maxInvalid === null || invalid.length <= maxInvalid);
  return { length: expected, days, invalid, used, complete, totals, cards: new Map([...cards].sort((a, b) => a[0] - b[0])), end };
}

function windowCards(win) {
  const ref = references(win.totals);
  return { ref, m: new Map([...win.cards].map(([id, c]) => [id, cardMetrics(c, win.totals.decks, ref)])) };
}

function deltas(id, cur, prev, curM, prevM) {
  const out = { delta: null, rel_delta: null, winrate_delta: null, wr_rel_delta: null };
  const n1 = cur.totals.decks, n0 = prev.totals.decks;
  if (!(cur.complete && prev.complete) || n1 < T.USAGE_MIN_DECKS || n0 < T.USAGE_MIN_DECKS) return out;
  const c1 = curM.get(id) ?? cardMetrics(EMPTY_COUNTS, n1, references(cur.totals));
  const c0 = prevM.get(id) ?? cardMetrics(EMPTY_COUNTS, n0, references(prev.totals));
  out.delta = c1.usage - c0.usage;
  out.rel_delta = c0.usage ? out.delta / c0.usage : null;
  if (c1.games_wr >= T.WINRATE_MIN_GAMES && c0.games_wr >= T.WINRATE_MIN_GAMES) {
    out.winrate_delta = c1.winrate - c0.winrate;
    out.wr_rel_delta = c1.wr_rel - c0.wr_rel;
  }
  return out;
}

const totalsOut = (t) => ({
  ...t, unranked_share: div(t.sides_unranked, t.decks),
  weight_removed_share: t.sides_raw ? Math.max(0, 1 - t.decks / t.sides_raw) : null,
});
const windowMeta = (w) => ({
  length: w.length, start: w.days[0] ?? null, end: w.end, complete: w.complete, days_used: w.used.length, days_invalid: w.invalid,
});

// --- signaux (M39, M40) -----------------------------------------------------------------------

function trendSignal(a0, n0, a1, n1) {
  if (n0 < T.SIGNAL_MIN_DECKS || n1 < T.SIGNAL_MIN_DECKS || a0 + a1 < T.SIGNAL_MIN_APPEARANCES) return null;
  const p = (a0 + a1) / (n0 + n1);
  const v = p * (1 - p) * (1 / n1 + 1 / n0);
  if (v <= 0) return null;
  const z = (a1 / n1 - a0 / n0) / Math.sqrt(v);
  let type, direction;
  if (z >= T.SIGNAL_Z_MIN) [type, direction] = ['RISING', 'up'];
  else if (-z >= T.SIGNAL_Z_MIN) [type, direction] = ['FALLING', 'down'];
  else return null;
  const u0 = a0 / n0, u1 = a1 / n1, delta = u1 - u0;
  if (Math.abs(delta) < T.SIGNAL_MIN_ABS_DELTA) return null;
  const rel = u0 ? delta / u0 : null;
  if (rel !== null && Math.abs(rel) < T.SIGNAL_MIN_REL_DELTA) return null;
  return { type, direction, u0, u1, delta, rel_delta: rel, z, a0, a1, n0, n1 };
}

function anomalySignal(p0, aD, nD) {
  if (nD < T.ANOMALY_MIN_DECKS || p0 <= 0 || p0 >= 1) return null;
  const u = aD / nD, z = (u - p0) / Math.sqrt((p0 * (1 - p0)) / nD), delta = u - p0;
  if (!(Math.abs(z) >= T.ANOMALY_Z_MIN && Math.abs(delta) >= T.ANOMALY_MIN_ABS_DELTA && Math.abs(delta) / p0 >= T.ANOMALY_MIN_REL_DELTA)) return null;
  return { type: 'ANOMALY', direction: delta > 0 ? 'up' : 'down', u0: p0, u1: u, delta, rel_delta: delta / p0, z, a1: aD, n1: nD };
}

const CONTEXT = ['games_wr', 'wr_rel', 'wr_rel_ci', 'ref_c', 'ref_stratified', 'winrate', 'winrate_ci'];
function context(m) {
  if (!m || m.games_wr < T.WINRATE_MIN_GAMES) return Object.fromEntries(CONTEXT.map((k) => [k, k === 'games_wr' && m ? m.games_wr : null]));
  return Object.fromEntries(CONTEXT.map((k) => [k, m[k]]));
}

function signals(data, season, D) {
  if (!data.valid(D)) return [];
  const out = [];
  for (const seg of SEGMENTS) {
    for (const w of T.SIGNAL_WINDOWS_DAYS) {
      const cur = window(data, season, seg, D, w);
      const prev = window(data, season, seg, addDays(D, -w), w);
      if (!(cur.complete && prev.complete)) continue;
      const { m } = windowCards(cur);
      for (const id of [...new Set([...cur.cards.keys(), ...prev.cards.keys()])].sort((a, b) => a - b)) {
        const s = trendSignal(prev.cards.get(id)?.appearances ?? 0, prev.totals.decks, cur.cards.get(id)?.appearances ?? 0, cur.totals.decks);
        if (s) out.push({ card_id: id, segment: seg, window: w, ...s, ...context(m.get(id)) });
      }
    }
    if (isResetDay(D)) continue;
    const base = window(data, season, seg, addDays(D, -1), T.ANOMALY_BASELINE_DAYS);
    if (!base.complete || base.totals.decks < T.SIGNAL_MIN_DECKS) continue;
    const day = window(data, season, seg, D, 1);
    const { m } = windowCards(day);
    for (const id of [...new Set([...base.cards.keys(), ...day.cards.keys()])].sort((a, b) => a - b)) {
      const a0 = base.cards.get(id)?.appearances ?? 0;
      const s = anomalySignal(a0 / base.totals.decks, day.cards.get(id)?.appearances ?? 0, day.totals.decks);
      if (s) out.push({ card_id: id, segment: seg, window: 1, ...s, a0, n0: base.totals.decks, ...context(m.get(id)) });
    }
  }
  const small = Math.min(...SEGMENTS), large = Math.max(...SEGMENTS);
  const inLarge = new Set(out.filter((s) => s.segment === large).map((s) => `${s.type}|${s.direction}|${s.window}|${s.card_id}`));
  for (const s of out) s.top100_lead = s.segment === small && !inLarge.has(`${s.type}|${s.direction}|${s.window}|${s.card_id}`);
  const key = (s) => [s.type, String(s.segment).padStart(6, '0'), String(s.window).padStart(3, '0'), s.card_id].join('|');
  return out.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
}

// --- calculabilité des signaux (M46) ----------------------------------------------------------

function readiness(data, D, source) {
  const S = Math.max(...SEGMENTS);
  const hasDecks = (d, season) => d > D || Boolean(data.totals.get(`${season}|${d}|${S}`)?.decks);
  const valid = (d) => d > D || data.valid(d);
  const complete = (season, end, length) => {
    const span = range(addDays(end, 1 - length), end);
    if (!span.every((d) => hoursIn(season, d))) return false;
    if (!span.every((d) => hasDecks(d, season))) return false;
    return span.filter((d) => !valid(d)).length <= T.WINDOW_MAX_INVALID_DAYS[length];
  };
  const ready = (group, d) => {
    const season = seasonOf(d);
    if (!valid(d)) return false;
    if (group === 'anomaly') return !isResetDay(d) && complete(season, addDays(d, -1), T.ANOMALY_BASELINE_DAYS);
    const w = Number(group);
    return complete(season, d, w) && complete(season, addDays(d, -w), w);
  };
  const season = seasonOf(D);
  let streak = 0;
  for (let d = D; hoursIn(season, d) && valid(d) && hasDecks(d, season); d = addDays(d, -1)) streak += 1;
  const groups = {};
  for (const group of [...T.SIGNAL_WINDOWS_DAYS.map(String), 'anomaly']) {
    const isReady = ready(group, D);
    let first = null;
    if (!isReady && source !== 'j0_probe') {
      for (let k = 1; k <= T.SIGNAL_READINESS_HORIZON_DAYS; k += 1) {
        if (ready(group, addDays(D, k))) { first = addDays(D, k); break; }
      }
    }
    groups[group] = { ready: isReady, first_day: first, first_publication: first && addDays(first, 1) };
  }
  return { reference_segment: S, valid_streak: streak, groups };
}

/** Forme `card_snapshot/1` (avant D108 et M46) d'un snapshot `/2` : lecture des anciens fichiers. */
function toV1(snap) {
  const totals = ({ sides_raw, weight_removed_share, decks_w2, games_w2, games_opp_out_w2, ...t }) => {
    const capped = Math.round(t.decks * 0.03);
    return { ...t, sides_capped: capped, capped_share: div(capped, t.decks + capped) };
  };
  const card = ({ games_wr_w2, g_out_w2, ...c }) => c;
  const { signal_readiness, ...rest } = snap;
  return roundAll({
    ...rest, schema: 'card_snapshot/1', thresholds: T_V1,
    segments: Object.fromEntries(Object.entries(snap.segments).map(([seg, { windows }]) => [seg, {
      windows: Object.fromEntries(Object.entries(windows).map(([k, w]) => [k, { ...w, totals: totals(w.totals), cards: w.cards.map(card) }])),
    }])),
  });
}

// --- snapshot et séries ----------------------------------------------------------------------

function seasonOf(D) {
  return Object.keys(SEASONS).filter((s) => hoursIn(s, D)).at(-1); // jour du reset : la saison qui commence
}

function snapshot(data, D, meta) {
  const season = seasonOf(D);
  const segments = {};
  const seen = new Set();
  for (const seg of SEGMENTS) {
    const windows = {};
    for (const key of WINDOWS) {
      const length = key === 'season' ? null : Number(key);
      const cur = window(data, season, seg, D, length);
      const { ref, m } = windowCards(cur);
      let prev = null, prevM = null;
      if (length !== null) {
        prev = window(data, season, seg, addDays(D, -length), length);
        prevM = windowCards(prev).m;
      }
      const cards = [];
      for (const [id, metrics] of m) {
        if (!metrics.appearances) continue;
        seen.add(id);
        const d = prev ? deltas(id, cur, prev, m, prevM) : { delta: null, rel_delta: null, winrate_delta: null, wr_rel_delta: null };
        cards.push({ card_id: id, ...metrics, ...d });
      }
      windows[key] = { window: windowMeta(cur), totals: totalsOut(cur.totals), reference: ref, cards };
    }
    segments[String(seg)] = { windows };
  }
  return roundAll({
    schema: 'card_snapshot/2', D, season_id: season, computed_at: meta.computedAt, source: meta.source,
    certified: meta.source === 'collect', last_run_at: meta.lastRunAt, day_valid: data.valid(D),
    reasons: data.valid(D) ? [] : data.reasons(D), partial_day: isResetDay(D),
    config_hash: 'fixture00000000', git_sha: 'fixture', j0: meta.j0, thresholds: T, windows: WINDOWS,
    segments, signals: signals(data, season, D), signal_readiness: readiness(data, D, meta.source),
    cards: Object.fromEntries(CARDS.filter(([id]) => seen.has(id)).map(([id, name, rarity, elixirCost]) => [
      String(id), { name, icon: iconOf(id), rarity, elixirCost },
    ])),
    calibration: null,
  });
}

function series(data, season, until, meta) {
  const [start, next] = SEASONS[season];
  const last = until < next ? until : next;
  const days = range(start, last);
  const totals = [];
  const cards = [];
  for (const d of days) {
    for (const seg of SEGMENTS) {
      const t = data.totals.get(`${season}|${d}|${seg}`);
      if (!t) continue;
      const ref = references(t);
      totals.push({ season_id: season, day: d, segment: seg, partial_day: hoursIn(season, d) < 24, hours: hoursIn(season, d), ...totalsOut(t), reference: ref });
      const rolling = window(data, season, seg, d, T.SERIES_ROLLING_USAGE_DAYS);
      const dayCards = data.stats.get(`${season}|${d}|${seg}`);
      for (const id of [...new Set([...dayCards.keys(), ...rolling.cards.keys()])].sort((a, b) => a - b)) {
        const m = cardMetrics(dayCards.get(id) ?? EMPTY_COUNTS, t.decks, ref);
        const a7 = rolling.cards.get(id)?.appearances ?? 0;
        cards.push({
          season_id: season, day: d, segment: seg, card_id: id, ...m,
          usage_7: rolling.complete ? div(a7, rolling.totals.decks) : null,
          usage_7_ci: rolling.complete ? wilson(a7, rolling.totals.decks) : null,
        });
      }
    }
  }
  return roundAll({
    schema: 'card_series/2', season_id: season, until: last, source: meta.source, certified: meta.source === 'collect',
    computed_at: meta.computedAt, config_hash: 'fixture00000000', card_stats_method: T.CARD_STATS_METHOD,
    days: days.map((d) => ({ day: d, valid: data.valid(d), reasons: data.valid(d) ? [] : data.reasons(d), partial_day: isResetDay(d) })),
    totals, cards,
  });
}

function write(root, files) {
  rmSync(join(here, root), { recursive: true, force: true });
  for (const [name, obj] of Object.entries(files)) {
    const path = join(here, root, name);
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, JSON.stringify(obj) + '\n');
  }
  console.log(`${root} : ${Object.keys(files).join(', ')}`);
}

// Collecte : démarrée le 2026-10-20, un jour invalide (trou de collecte), D = 2026-11-20.
{
  const D = '2026-11-20';
  const days = range('2026-10-20', D);
  const status = new Map(days.map((d) => [d, d === '2026-11-10' ? ['M23 : écart de 8 h entre deux passages'] : []]));
  const data = buildData(days, status);
  const meta = (d, h) => ({ source: 'collect', j0: null, computedAt: `${addDays(d, 1)}T03:5${h}:00Z`, lastRunAt: `${addDays(d, 1)}T03:17:00Z` });
  const at = (d, weighted = true) => {
    const sub = buildData(range('2026-10-20', d), new Map([...status].filter(([k]) => k <= d)), weighted);
    return snapshot(sub, d, meta(d, 2));
  };
  write('collect', {
    'snapshots/2026-11-12.json': toV1(at('2026-11-12', false)), // fichier `/1` conservé (lecture des anciens fichiers)
    'snapshots/2026-11-17.json': at('2026-11-17'),
    [`snapshots/${D}.json`]: snapshot(data, D, meta(D, 2)),
    'site/series-2026-10.json': series(data, '2026-10', D, meta(D, 2)),
    'site/series-2026-11.json': series(data, '2026-11', D, meta(D, 2)),
  });
}

// Sonde J0 : calée sur la campagne réelle, close à 24 h (GDD §8 : 2026-11-13 15:27 → 2026-11-15 07:17 UTC).
// Un seul jour exploitable, le 14/11 : choix synthétique, pour exercer le mode J0 du site (en réalité,
// aucun jour de la sonde n'est exploitable, D66 (2)). Aucun signal (fenêtres incomplètes).
{
  const D = '2026-11-14';
  const exploitable = ['2026-11-14'];
  const status = new Map(exploitable.map((d) => [d, []]));
  const data = buildData(exploitable, status);
  data.reasons = (d) => status.get(d) ?? ['hors de la période de la sonde'];
  const j0 = {
    first_run_at: '2026-11-13T15:27:00Z', last_run_at: '2026-11-15T07:17:00Z', days_exploitable: exploitable,
    days_excluded: { '2026-11-13': 'aucun passage à 00:00', '2026-11-15': 'jour non clos' }, runs_used: 28, runs_skipped: 1,
    observations_retained: 222066, battles_unique: 33955,
  };
  const meta = { source: 'j0_probe', j0, computedAt: '2026-11-15T07:40:00Z', lastRunAt: '2026-11-15T07:17:00Z' };
  write('j0', {
    [`snapshots/${D}.json`]: snapshot(data, D, meta),
    'site/series-2026-11.json': series(data, '2026-11', D, meta),
  });
}
