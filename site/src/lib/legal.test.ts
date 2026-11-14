import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { FAN_SITE_NOTICE, SUPERCELL_NOTICE } from './legal';

// S5 : le texte du site doit être celui du GDD, mot pour mot.
const gdd = readFileSync('../docs/GDD.md', 'utf-8');
const s5 = gdd.split('\n').find((line) => line.startsWith('| S5 |'))!;
const quotes = [...s5.matchAll(/« (.+?) »/g)].map((m) => m[1]!.replaceAll('**', ''));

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
});
