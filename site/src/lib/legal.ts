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

/** S5, section « Vie privée » (GDD v2.7, D63 (4), (5)), deux premiers paragraphes, mot pour mot. */
export const PRIVACY_NOTICE =
  'Aucun compte, aucun cookie, aucun traceur ni publicité. Aucune donnée de joueur (tag, nom, rang) n\'est publiée : seuls des agrégats par carte.';
export const PRIVACY_ICONS_NOTICE =
  "Les icônes des cartes sont chargées depuis le serveur d'images de Supercell (api-assets.clashroyale.com) : en affichant une page qui les montre, votre navigateur lui demande ces images, et ce serveur voit donc votre adresse IP. Le site ne lui transmet rien d'autre (ni cookie, ni adresse de la page consultée).";
/** S5, « Vie privée », troisième paragraphe (GDD v2.9, D77, M45) : la préférence de thème, mot pour mot. */
export const PRIVACY_THEME_NOTICE =
  'Le seul élément enregistré dans votre navigateur est votre choix de thème (clair ou sombre), dans son stockage local, sous la clé « theme ». Il reste sur votre appareil, n\'est jamais transmis et n\'est pas un cookie. Sans ce choix, ou si le stockage est bloqué, le site suit le réglage de votre système.';
