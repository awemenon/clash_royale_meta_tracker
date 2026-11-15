/** S4 (GDD §10.8) : textes de la page Méthode qui dépendent du snapshot ou de la spec (M44). */
import { collectIntervalH, hoursText } from './freshness';
import type { Snapshot } from './types';

/** Limite « rang approché » (S4, texte exact D67) : valeur lue dans `thresholds`, jamais écrite en dur. */
export function rankLimitText(snapshot: Snapshot): string {
  const interval = collectIntervalH(snapshot);
  return interval === null
    ? "Le rang d'un joueur n'est connu qu'à l'intervalle de collecte près"
    : `Le rang d'un joueur n'est connu qu'à ${hoursText(interval)} près (intervalle de collecte)`;
}

/** Suite de la limite du rang (explication, hors texte exact). */
export const RANK_LIMIT_DETAIL = 'Un joueur qui entre ou sort du segment entre deux relevés peut être mal classé.';

/** S4 (4) : les trois premières limites de M44, chacune écrite (spec v2.7). */
export const REFERENCE_LIMITS = [
  "l'incertitude de la référence est négligée (elle porte sur tous les decks du segment, donc sur bien plus de parties que la carte) ;",
  'une carte très jouée pèse dans sa propre référence, ce qui rapproche son écart de 0 ;',
  'la strate hors segment mélange des adversaires de forces différentes (joueurs sans rang et joueurs classés au-delà du segment).',
] as const;

/** S4 (5) : quatrième limite de M44 (v2.7, D67). */
export const LEVEL_ARCHETYPE_LIMIT =
  "L'écart ne tient pas compte du niveau des cartes ni des archétypes : les niveaux n'entrent dans aucune statistique et la référence est un deck moyen du segment, quel que soit le deck où la carte est jouée.";
