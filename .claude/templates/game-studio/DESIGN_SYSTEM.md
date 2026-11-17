# Design system — <Titre du jeu>

> Propriétaire unique : **ui-designer** (seul à modifier ce fichier, `src/ui/tokens.*` et `src/ui/components/`).
> Garant de son application : **director**.
> Découle de `docs/studio/VISION.md` (expérience visée, piliers) et de la direction artistique du GDD.
> Version : 1 — <date>

## 1. Principes
<3 à 5 principes, ex. : « le jeu d'abord : l'interface ne masque jamais l'action ».>

## 2. Tokens
Source de vérité : `src/ui/tokens.*`. Aucune couleur, police ou taille codée en dur ailleurs.

### Couleurs
| Token | Valeur | Usage | Contraste sur `surface` |
|-------|--------|-------|--------------------------|
| `color.surface` | | fond des panneaux | — |
| `color.text` | | texte principal | |
| `color.accent` | | action principale | |
| `color.danger` | | dégâts, erreur | |
| `color.success` | | soin, réussite | |

### Typographie
| Token | Police | Taille | Graisse | Usage |
|-------|--------|--------|---------|-------|

### Espacements, rayons, ombres
| Token | Valeur |
|-------|--------|

### Animation
| Token | Durée | Courbe | Usage |
|-------|-------|--------|-------|

## 3. Composants
| Composant | Fichier | Variantes | États couverts |
|-----------|---------|-----------|----------------|
| Bouton | `src/ui/components/…` | primaire, secondaire, icône | normal, survol, focus, appuyé, désactivé |

## 4. Écrans
### <Écran, ex. HUD en jeu>
- **Composants :**
- **Disposition :**
- **Petit écran / tactile :**

## 5. Maquettes
Canevas Design dans Claude : <lien, ou « non publié »> — publié par le directeur ; le code reste la référence.

| Écran | Maquette | Captures | Artboard du canevas |
|-------|----------|----------|---------------------|
| Menu | `docs/design/screens/menu.html` | `docs/design/captures/menu--bureau.png`, `menu--mobile.png` | `docs/design/canvas/project/Main.dc.html` |

## 6. Accessibilité
- [ ] Contraste du texte ≥ 4,5:1 (gros texte et éléments graphiques ≥ 3:1)
- [ ] Information jamais portée par la couleur seule
- [ ] Cibles tactiles ≥ 44 px, focus visible, menus navigables au clavier
- [ ] Option « réduire les animations » respectée

## 7. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | <date> | Création | Cadrage | — |
