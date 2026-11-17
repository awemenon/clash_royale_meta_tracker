// Thème d'affichage (M45, D77, D79) : choix du thème et scripts en ligne de Layout.astro.
// Les scripts sont des chaînes littérales (aucune dépendance, aucun fichier chargé) : la clé `theme` et
// les valeurs `light`/`dark` y sont écrites en clair ; theme.test.ts vérifie qu'elles correspondent
// aux constantes SITE_THEME_* et que les scripts suivent `resolveTheme`.

export type Theme = 'light' | 'dark';

/**
 * Thème à appliquer. `stored` : valeur lue dans `localStorage` (null si absente ou stockage
 * indisponible) ; une valeur autre que `light`/`dark` est traitée comme une absence (D79 (4)).
 * `prefersLight` : résultat de `prefers-color-scheme: light` (null si inconnu). Sans choix ni
 * préférence claire : sombre (D75, D77 (1)).
 */
export function resolveTheme(stored: unknown, prefersLight: boolean | null): Theme {
  if (stored === 'light' || stored === 'dark') return stored;
  return prefersLight === true ? 'light' : 'dark';
}

/** Thème suivant au clic du bouton. */
export function nextTheme(current: unknown): Theme {
  return current === 'light' ? 'dark' : 'light';
}

/**
 * Script en ligne du `<head>`, exécuté avant le rendu : pose `data-theme` sur `<html>` (pas de flash).
 * Même règle que `resolveTheme`. Toute lecture est protégée : sans stockage ni matchMedia, sombre.
 */
export const THEME_BOOT_SCRIPT =
  "(function(){var d=document.documentElement,s=null,l=false;" +
  "try{s=window.localStorage.getItem('theme')}catch(e){}" +
  "try{l=window.matchMedia('(prefers-color-scheme: light)').matches}catch(e){}" +
  "d.setAttribute('data-theme',s==='light'||s==='dark'?s:(l?'light':'dark'))})();";

/**
 * Script en ligne placé juste après le bouton : le rend visible (il porte `hidden` dans le HTML,
 * donc absent sans JavaScript), bascule au clic et mémorise le choix. Tant que le visiteur n'a rien
 * choisi, le thème suit les changements de la préférence système.
 */
export const THEME_TOGGLE_SCRIPT =
  "(function(){var d=document.documentElement,b=document.getElementById('theme-toggle');if(!b)return;" +
  "b.hidden=false;" +
  "b.addEventListener('click',function(){var n=d.getAttribute('data-theme')==='light'?'dark':'light';" +
  "d.setAttribute('data-theme',n);try{window.localStorage.setItem('theme',n)}catch(e){}});" +
  "try{var m=window.matchMedia('(prefers-color-scheme: light)'),f=function(){var s=null;" +
  "try{s=window.localStorage.getItem('theme')}catch(e){}" +
  "if(s!=='light'&&s!=='dark')d.setAttribute('data-theme',m.matches?'light':'dark')};" +
  "if(m.addEventListener)m.addEventListener('change',f)}catch(e){}})();";
