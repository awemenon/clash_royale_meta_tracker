import { describe, expect, it } from 'vitest';
import * as config from '../config';
import { nextTheme, resolveTheme, THEME_BOOT_SCRIPT, THEME_TOGGLE_SCRIPT, type Theme } from './theme';

// D79 (3) : constantes ajoutées à config.ts par le lot L65 ; tant qu'elles n'existent pas, on compare
// aux valeurs littérales de D77.
const cfg = config as Record<string, unknown>;
const KEY = (cfg.SITE_THEME_STORAGE_KEY ?? 'theme') as string;
const VALUES = (cfg.SITE_THEME_VALUES ?? ['light', 'dark']) as readonly string[];
const DEFAULT = (cfg.SITE_THEME_DEFAULT ?? 'dark') as string;

interface Env {
  stored?: string | null;
  storageThrows?: boolean;
  prefersLight?: boolean | null;
  initialTheme?: string;
}

/** Exécute un script en ligne dans un faux navigateur minimal. */
function run(script: string, env: Env = {}) {
  const attrs: Record<string, string> = {};
  if (env.initialTheme) attrs['data-theme'] = env.initialTheme;
  const store = new Map<string, string>();
  if (env.stored != null) store.set(KEY, env.stored);
  const writes: Array<[string, string]> = [];
  const listeners: Record<string, () => void> = {};
  const mediaListeners: Array<() => void> = [];
  const media = { matches: env.prefersLight === true, addEventListener: (_: string, f: () => void) => mediaListeners.push(f) };
  const button = { hidden: true, addEventListener: (t: string, f: () => void) => { listeners[t] = f; } };
  const documentElement = {
    setAttribute: (k: string, v: string) => { attrs[k] = v; },
    getAttribute: (k: string) => attrs[k] ?? null,
  };
  const localStorage = {
    getItem: (k: string) => { if (env.storageThrows) throw new Error('SecurityError'); return store.get(k) ?? null; },
    setItem: (k: string, v: string) => { if (env.storageThrows) throw new Error('QuotaExceeded'); store.set(k, v); writes.push([k, v]); },
  };
  const window = {
    localStorage,
    matchMedia: (q: string) => {
      if (env.prefersLight === null) throw new Error('no matchMedia');
      expect(q).toBe('(prefers-color-scheme: light)');
      return media;
    },
  };
  const document = { documentElement, getElementById: (id: string) => (id === 'theme-toggle' ? button : null) };
  new Function('window', 'document', script)(window, document);
  return { attrs, button, writes, click: () => listeners.click?.(), media, mediaListeners, store };
}

describe('resolveTheme (M45, D77, D79)', () => {
  it('choix mémorisé valide : il l’emporte sur la préférence système', () => {
    expect(resolveTheme('light', false)).toBe('light');
    expect(resolveTheme('dark', true)).toBe('dark');
  });
  it('sans choix : préférence système, sinon sombre', () => {
    expect(resolveTheme(null, true)).toBe('light');
    expect(resolveTheme(null, false)).toBe('dark');
    expect(resolveTheme(null, null)).toBe('dark');
  });
  it('valeur stockée invalide traitée comme une absence', () => {
    for (const v of ['', 'Light', 'auto', 'sombre', '1', undefined, 42]) {
      expect(resolveTheme(v, true)).toBe('light');
      expect(resolveTheme(v, null)).toBe('dark');
    }
  });
  it('nextTheme alterne', () => {
    expect(nextTheme('dark')).toBe('light');
    expect(nextTheme('light')).toBe('dark');
    expect(nextTheme(null)).toBe('light');
  });
});

describe('constantes SITE_THEME_* (D79 (3))', () => {
  it('clé et valeurs écrites en littéral dans les scripts en ligne', () => {
    expect(KEY).toBe('theme');
    expect([...VALUES].sort()).toEqual(['dark', 'light']);
    expect(DEFAULT).toBe('dark');
    for (const script of [THEME_BOOT_SCRIPT, THEME_TOGGLE_SCRIPT]) {
      expect(script).toContain(`localStorage.getItem('${KEY}')`);
      for (const v of VALUES) expect(script).toContain(`'${v}'`);
    }
    expect(THEME_TOGGLE_SCRIPT).toContain(`localStorage.setItem('${KEY}'`);
    expect(resolveTheme(null, null)).toBe(DEFAULT);
  });
});

describe('script du <head>', () => {
  const stored: Array<string | null> = [null, 'light', 'dark', 'auto', ''];
  const prefs: Array<boolean | null> = [true, false, null];
  it('pose data-theme selon resolveTheme, dans tous les cas', () => {
    for (const s of stored) for (const p of prefs) {
      expect(run(THEME_BOOT_SCRIPT, { stored: s, prefersLight: p }).attrs['data-theme']).toBe(resolveTheme(s, p));
    }
  });
  it('stockage indisponible : préférence système, sans erreur', () => {
    expect(run(THEME_BOOT_SCRIPT, { storageThrows: true, prefersLight: true }).attrs['data-theme']).toBe('light');
    expect(run(THEME_BOOT_SCRIPT, { storageThrows: true, prefersLight: null }).attrs['data-theme']).toBe('dark');
  });
});

describe('script du bouton', () => {
  it('rend le bouton visible, bascule et mémorise', () => {
    const r = run(THEME_TOGGLE_SCRIPT, { initialTheme: 'dark' });
    expect(r.button.hidden).toBe(false);
    r.click();
    expect(r.attrs['data-theme']).toBe('light');
    r.click();
    expect(r.attrs['data-theme']).toBe('dark');
    expect(r.writes).toEqual([[KEY, 'light'], [KEY, 'dark']]);
  });
  it('stockage indisponible : la bascule marche quand même', () => {
    const r = run(THEME_TOGGLE_SCRIPT, { initialTheme: 'light', storageThrows: true });
    r.click();
    expect(r.attrs['data-theme']).toBe('dark');
  });
  it('suit la préférence système tant qu’aucun choix valide n’est mémorisé', () => {
    const follow = (stored: string | null): Theme => {
      const r = run(THEME_TOGGLE_SCRIPT, { initialTheme: 'dark', stored, prefersLight: false });
      r.media.matches = true;
      r.mediaListeners.forEach((f) => f());
      return r.attrs['data-theme'] as Theme;
    };
    expect(follow(null)).toBe('light');
    expect(follow('bogus')).toBe('light');
    expect(follow('dark')).toBe('dark');
  });
});
