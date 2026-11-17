import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { FAN_SITE_NOTICE, PRIVACY_ICONS_NOTICE, PRIVACY_NOTICE, PRIVACY_THEME_NOTICE, SUPERCELL_NOTICE } from './legal';

// S5 : le texte du site doit être celui du GDD, mot pour mot.
const gdd = readFileSync('../docs/GDD.md', 'utf-8');
const s5 = gdd.split('\n').find((line) => line.startsWith('| S5 |'))!;
const quotes = [...s5.matchAll(/« (.+?) »/g)].map((m) => m[1]!.replaceAll('**', ''));
// Le 3e paragraphe (v2.9) contient lui-même « theme » : on le délimite par le texte qui l'entoure.
const THEME_START = "suivi d'un troisième paragraphe exact : « ";
const THEME_END = ' » Les deux premiers paragraphes sont inchangés.';
const themeQuote = s5.slice(s5.indexOf(THEME_START) + THEME_START.length, s5.indexOf(THEME_END));
const mentions = readFileSync('src/pages/mentions.astro', 'utf-8');

describe('mentions Supercell', () => {
  it('GDD lisible', () => {
    expect(quotes.length).toBeGreaterThanOrEqual(2);
  });
  it('politique de contenu de fans, mot pour mot', () => {
    expect(SUPERCELL_NOTICE).toBe(quotes[0]);
  });
  it('mention de site de fan, mot pour mot', () => {
    expect(FAN_SITE_NOTICE).toBe(quotes[1]);
  });
  it('Vie privée (v2.7), mot pour mot, dont les icônes servies par api-assets.clashroyale.com', () => {
    expect(quotes[2]).toBe('Vie privée');
    expect(PRIVACY_NOTICE).toBe(quotes[3]);
    expect(PRIVACY_ICONS_NOTICE).toBe(quotes[4]);
  });
  it('Vie privée (v2.9, D77), troisième paragraphe sur le thème, mot pour mot', () => {
    expect(s5.indexOf(THEME_START)).toBeGreaterThan(0);
    expect(s5.indexOf(THEME_END)).toBeGreaterThan(s5.indexOf(THEME_START));
    expect(PRIVACY_THEME_NOTICE).toBe(themeQuote);
    expect(PRIVACY_THEME_NOTICE).toContain('« theme »');
  });
  it('/mentions : section « Vie privée » avec les trois paragraphes, dans l’ordre', () => {
    const section = mentions.slice(mentions.indexOf('<h2>Vie privée</h2>'));
    const paras = [...section.matchAll(/<p data-privacy[^>]*>\{(\w+)\}<\/p>/g)].map((m) => m[1]);
    expect(paras).toEqual(['PRIVACY_NOTICE', 'PRIVACY_ICONS_NOTICE', 'PRIVACY_THEME_NOTICE']);
  });
});
