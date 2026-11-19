import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  anomalyText, deckCountedText, dependenceLimitText, intervalsText, LEVEL_ARCHETYPE_LIMIT, rankLimitText, REFERENCE_LIMITS, richParts,
  risingFallingText, stratumText, thresholdValue, usageText, weightingText, weightingVolumeText, winrateText,
} from './method';
import { readSnapshot } from './data';
import { COLLECT_DIR, COLLECT_SNAPSHOT } from './fixtures';
import { int, pct, windowLabel } from './format';
import type { Snapshot } from './types';

const collect = readSnapshot(COLLECT_SNAPSHOT);
const gdd = readFileSync('../docs/GDD.md', 'utf-8');
const s4 = gdd.split('\n').find((line) => line.startsWith('| S4 |'))!;
const quotes = [...s4.matchAll(/« (.+?) »/g)].map((m) => m[1]!);

describe('S4 : limites connues (spec v2.7)', () => {
  it('limite du rang : texte exact, valeur lue dans thresholds (2 h, D62)', () => {
    const expected = quotes.find((q) => q.includes('{COLLECT_INTERVAL_H}'))!;
    expect(rankLimitText(collect)).toBe(expected.replace('{COLLECT_INTERVAL_H}', '2'));
    expect(rankLimitText(collect)).toBe("Le rang d'un joueur n'est connu qu'à 2 h près (intervalle de collecte)");
    const other = { ...collect, thresholds: { ...collect.thresholds, COLLECT_INTERVAL_H: 1.5 } };
    expect(rankLimitText(other)).toBe("Le rang d'un joueur n'est connu qu'à 1,5 h près (intervalle de collecte)");
  });
  it('limite du rang sans valeur : texte exact de repli', () => {
    const without = { ...collect.thresholds };
    delete without.COLLECT_INTERVAL_H;
    const fallback = quotes.find((q) => q.includes("l'intervalle de collecte près"))!;
    expect(rankLimitText({ ...collect, thresholds: without })).toBe(fallback);
  });
  it('les trois premières limites de M44, dont la strate hors segment', () => {
    expect(REFERENCE_LIMITS).toHaveLength(3);
    expect(s4).toContain('**la strate hors segment mélange des adversaires de forces différentes** (joueurs sans rang et joueurs classés au-delà du segment)');
    expect(REFERENCE_LIMITS[2]).toContain('la strate hors segment mélange des adversaires de forces différentes (joueurs sans rang et joueurs classés au-delà du segment)');
    expect(REFERENCE_LIMITS[0]).toContain("l'incertitude de la référence est négligée");
    expect(REFERENCE_LIMITS[1]).toContain('une carte très jouée pèse dans sa propre référence');
  });
  it('quatrième limite de M44 : niveau des cartes et archétypes (texte de la spec)', () => {
    const quote = quotes.find((q) => q.includes('niveau des cartes'))!;
    expect(quote).toBe("l'écart ne tient pas compte du niveau des cartes ni des archétypes");
    expect(LEVEL_ARCHETYPE_LIMIT.toLowerCase()).toContain(quote);
  });
});

/** Ligne « | T… | ancien | nouveau | » de la table « Textes de S4 liés à la pondération ». */
const row = (id: string) => {
  const line = gdd.split('\n').find((l) => l.startsWith(`| ${id} |`));
  if (!line) throw new Error(`ligne ${id} absente de la spec`);
  const cols = line.slice(1, -1).split(' | ').map((c) => c.trim());
  expect(cols).toHaveLength(3);
  return cols[2]!;
};
/** Premier texte entre « » de premier niveau (les « » imbriqués restent dans le texte). */
const firstQuote = (text: string): string => {
  const start = text.indexOf('«');
  let depth = 0;
  for (let i = start; i < text.length; i += 1) {
    if (text[i] === '«') depth += 1;
    if (text[i] === '»' && --depth === 0) return text.slice(start + 2, i - 1);
  }
  throw new Error(`citation non fermée : ${text}`);
};
/** `{CLÉ}` → valeur publiée, comme sur la page (« — » si absente). */
const fill = (template: string, snap: Snapshot) => template.replace(/\{([A-Z_0-9]+)\}/g, (_, key: string) => thresholdValue(snap, key));
/** Fragments d'un texte cité partiellement (« … X … ; Y … ») : chaque morceau doit figurer tel quel. */
const fragments = (quote: string) => quote.split('…').map((f) => f.trim().replace(/^[,;] /, '').replace(/[,;]$/, '').trim()).filter(Boolean);
const t = collect.thresholds;

describe('S4 : textes liés à la pondération (spec v2.13, T5 et T9 v2.14)', () => {
  const full: [string, (s: Snapshot) => string][] = [
    ['T1', deckCountedText], ['T2', weightingText], ['T3', usageText], ['T4', winrateText], ['T5', intervalsText], ['T9', dependenceLimitText],
  ];
  it.each(full)('%s : texte exact, valeurs lues dans thresholds', (id, text) => {
    expect(text(collect)).toBe(fill(firstQuote(row(id)), collect));
    expect(text(collect)).not.toContain('{');
  });
  it.each([['T6', risingFallingText], ['T7', anomalyText], ['T8', stratumText]] as const)('%s : passages cités présents mot pour mot', (id, text) => {
    const parts = fragments(firstQuote(row(id)));
    expect(parts.length).toBeGreaterThan(0);
    for (const part of parts) expect(text(collect)).toContain(fill(part, collect));
  });
  it('T5 et T9 dans leur forme v2.14 (somme des poids, plus de taille effective)', () => {
    expect(intervalsText(collect)).toContain('calculé sur le nombre pondéré de decks ou de parties (somme des poids), le même que celui des seuils');
    expect(intervalsText(collect)).not.toContain('taille effective');
    expect(dependenceLimitText(collect)).toBe(
      `Les parties d'un même joueur ne sont pas indépendantes (même deck, mêmes niveaux). Les intervalles en tiennent compte en partie, puisqu'un joueur n'y pèse jamais plus de ${t.PER_PLAYER_DAILY_CAP} parties par jour, mais ils peuvent rester trop étroits.`,
    );
  });
  it('variante PER_PLAYER_DAILY_CAP = 8 : « au plus 8 parties » et « 8 / n » sans changer le code', () => {
    const eight = { ...collect, thresholds: { ...t, PER_PLAYER_DAILY_CAP: 8 } };
    expect(weightingText(eight)).toContain('au plus 8 parties');
    expect(weightingText(eight)).toContain('chacune compte pour 8 / n');
    expect(dependenceLimitText(eight)).toContain('jamais plus de 8 parties par jour');
  });
  it('valeur absente → « — », jamais écrite en dur', () => {
    const without = { ...t };
    delete without.CI_Z;
    expect(intervalsText({ ...collect, thresholds: without })).toContain('z = — (`CI_Z`)');
  });
  it('T2b : sides_raw, decks tronqué et weight_removed_share de la fenêtre par défaut du plus grand segment', () => {
    const totals = collect.segments['1000']!.windows[String(t.SITE_DEFAULT_WINDOW)]!.totals;
    expect(totals.sides_raw).toBeGreaterThan(0);
    const template = firstQuote(row('T2b'));
    const expected = template
      .replace('{fenêtre}', windowLabel(String(t.SITE_DEFAULT_WINDOW)))
      .replace('{segment}', 'Top 1000')
      .replace('{sides_raw}', int(totals.sides_raw))
      .replace('{decks}', int(totals.decks))
      .replace('{weight_removed_share}', pct(totals.weight_removed_share));
    expect(weightingVolumeText(collect)).toBe(expected);
    expect(windowLabel(String(t.SITE_DEFAULT_WINDOW))).toBe('7 j');
    // valeurs choisies : 199,6 decks pondérés → « 199 », 250 côtés bruts, 20,2 % retirés
    const custom = structuredClone(collect);
    Object.assign(custom.segments['1000']!.windows['7']!.totals, { sides_raw: 250, decks: 199.6, weight_removed_share: 0.2016 });
    expect(weightingVolumeText(custom)).toBe('Fenêtre de 7 j, Top 1000 : 250 decks joués, qui comptent pour 199 après pondération (20,2 % du poids retiré).');
  });
  it('T2b omise si sides_raw manque (snapshot /1) ou vaut 0', () => {
    expect(weightingVolumeText(readSnapshot(`${COLLECT_DIR}/snapshots/2026-11-12.json`))).toBeNull();
    const zero = structuredClone(collect);
    zero.segments['1000']!.windows['7']!.totals.sides_raw = 0;
    expect(weightingVolumeText(zero)).toBeNull();
    const missing = structuredClone(collect);
    delete missing.segments['1000']!.windows['7']!.totals.sides_raw;
    expect(weightingVolumeText(missing)).toBeNull();
  });
  it('rendu : **gras** et `code` découpés, le reste tel quel', () => {
    expect(richParts('**Usage** : a (`USAGE_MIN_DECKS`), b.')).toEqual([
      { kind: 'strong', text: 'Usage' }, { kind: 'text', text: ' : a (' }, { kind: 'code', text: 'USAGE_MIN_DECKS' }, { kind: 'text', text: '), b.' },
    ]);
    expect(richParts(weightingText(collect))[0]).toEqual({ kind: 'strong', text: 'Pondération' });
  });
});

describe('S4 : plus aucune trace de l’ancien plafond dans le site', () => {
  const OLD = /plafond|les plus récents|sides_capped|capped_share/i;
  const sources = (dir: string): string[] =>
    readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
      const path = join(dir, e.name);
      if (e.isDirectory()) return sources(path);
      return /\.(ts|astro|mjs|css)$/.test(e.name) && !/\.test\.ts$/.test(e.name) ? [path] : [];
    });
  it('site/src (hors tests) : 0 occurrence, commentaires compris', () => {
    const files = sources('src');
    expect(files.length).toBeGreaterThan(10);
    const hits = files.filter((f) => OLD.test(readFileSync(f, 'utf-8')));
    expect(hits).toEqual([]);
  });
  it('la page Méthode passe par les textes de method.ts (T1–T9, T2b)', () => {
    const page = readFileSync('src/pages/methode.astro', 'utf-8');
    for (const id of ['T1', 'T2', 'T2b', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9']) expect(page).toContain(`data-method="${id}"`);
  });
});
