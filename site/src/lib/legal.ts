/**
 * S5 : textes obligatoires, mot pour mot (GDD §10.8). Un test les compare au GDD.
 * `FAN_SITE_NOTICE_PARTS` découpe la 2e phrase pour mettre « non officiel » et
 * « non commercial » en gras sans changer le texte.
 */
export const SUPERCELL_NOTICE =
  "This content is not affiliated with, endorsed, sponsored, or specifically approved by Supercell and Supercell is not responsible for it. For more information see Supercell's Fan Content Policy: www.supercell.com/fan-content-policy.";

export const FAN_CONTENT_POLICY_URL = 'https://www.supercell.com/fan-content-policy';
export const FAN_CONTENT_POLICY_TEXT = 'www.supercell.com/fan-content-policy';

export const FAN_SITE_NOTICE_PARTS: { text: string; strong: boolean }[] = [
  { text: 'Site de fan ', strong: false },
  { text: 'non officiel', strong: true },
  { text: ' et ', strong: false },
  { text: 'non commercial', strong: true },
  {
    text: ' : gratuit, sans publicité, sans compte ni paiement. Clash Royale est une marque de Supercell. Données : API officielle Clash Royale, via le proxy RoyaleAPI.',
    strong: false,
  },
];

export const FAN_SITE_NOTICE = FAN_SITE_NOTICE_PARTS.map((p) => p.text).join('');
