/**
 * Recherche de carte, paramètre `q` (GDD M48) : nettoyage, normalisation et correspondance par
 * nom. Filtre seulement (P2) : aucune métrique, aucun calcul sur les données.
 */
import { SITE_SEARCH_MAX_LENGTH } from '../config';
import { int } from './format';

/** Diacritiques combinants (U+0300 à U+036F), retirés après la décomposition NFD. */
const DIACRITICS = /[\u0300-\u036f]/g;
/** Tout caractère hors de `[a-z0-9]` (espaces, points, traits d'union, apostrophes compris). */
const NOT_ALNUM = /[^a-z0-9]/g;

/** M48 `norm(x)` : NFD, sans diacritiques, minuscules (sans locale), seulement `[a-z0-9]`. */
export function norm(text: string): string {
  return text.normalize('NFD').replace(DIACRITICS, '').toLowerCase().replace(NOT_ALNUM, '');
}

/** Valeur affichée : sans espaces en tête ni en fin, chaque suite d'espaces réduite à une espace. */
export function cleanQuery(raw: string): string {
  return raw.trim().replace(/\s+/g, ' ');
}

/**
 * Valeur de recherche valide (affichée), ou `null` si la valeur est vide ou invalide : après
 * nettoyage, 1 à `SITE_SEARCH_MAX_LENGTH` caractères et `norm(q)` non vide. Une valeur invalide
 * est ignorée, sans erreur (vue sans recherche).
 */
export function validQuery(raw: string | null | undefined, max = SITE_SEARCH_MAX_LENGTH): string | null {
  if (raw === null || raw === undefined) return null;
  const q = cleanQuery(raw);
  const length = Array.from(q).length;
  if (length < 1 || length > max || norm(q) === '') return null;
  return q;
}

/** Une carte correspond si `norm(q)` est contenu dans `norm(nom)`. */
export function matches(name: string, q: string): boolean {
  return norm(name).includes(norm(q));
}

/** Guillemets français autour de `{q}`, avec espaces insécables (conventions de M47). */
const quoted = (q: string) => `«\u00a0${q}\u00a0»`;

/** Ligne d'état de S2 (M48), sans le lien « Toutes les cartes » qui la suit. */
export function searchStatusText(q: string, n: number): string {
  if (n === 0) return `Aucune carte ne correspond à ${quoted(q)}.`;
  return `Recherche : ${quoted(q)} (${int(n)} carte${n > 1 ? 's' : ''}).`;
}

/** Libellé du champ (S1 et S2), du bouton (S1) et du lien de retour (S2), M48. */
export const SEARCH_LABEL = 'Chercher une carte';
export const SEARCH_BUTTON = 'Chercher';
export const SEARCH_CLEAR = 'Toutes les cartes';
