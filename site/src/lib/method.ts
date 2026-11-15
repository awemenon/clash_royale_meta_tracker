/** S4 (GDD §10.8) : textes de la page Méthode qui dépendent du snapshot ou de la spec (M44). */
import { collectIntervalH, hoursText } from './freshness';
import type { Snapshot } from './types';

/** Limite « rang approché » : à `COLLECT_INTERVAL_H` h près, valeur lue dans le snapshot (D59 (3)). */
export function rankLimitText(snapshot: Snapshot): string {
  const interval = collectIntervalH(snapshot);
  const near =
    interval === null
      ? "à l'intervalle de collecte près"
      : `à ${hoursText(interval)} près (intervalle de collecte, COLLECT_INTERVAL_H)`;
  return `Le rang d'un joueur n'est connu qu'${near} : un joueur qui entre ou sort du segment entre deux relevés peut être mal classé.`;
}

/** Limites de M44, publiées en S4 (les trois de la spec, dans son ordre). */
export const REFERENCE_LIMITS = [
  "l'incertitude de la référence est négligée (elle porte sur tous les decks du segment, donc sur bien plus de parties que la carte) ;",
  'une carte très jouée pèse dans sa propre référence, ce qui rapproche son écart de 0 ;',
  'la strate « hors segment » mélange des adversaires de forces différentes.',
] as const;
