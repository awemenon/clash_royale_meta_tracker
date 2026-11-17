# Site CR Meta Tracker

Site Astro statique (ARCHITECTURE §11). Il lit au build les JSON de `../data/` produits par
`python -m tracker.analyze` ; il ne contacte aucune base et n'a aucune clé.

```bash
npm ci
SITE_ALLOW_FIXTURE=1 npm run build   # construit sur la fixture test/fixtures/collect
npm test                             # vitest
npm run check:dist                   # aucun tag joueur, mention Supercell
```

## Données

- **Production** (`main`, `cr-meta-tracker.vercel.app`) : `data/` doit exister, sinon le build est
  refusé (D63 (2)). Les données sont commitées chaque jour par `site-data.yml`.
- **Prévisualisation Vercel** (branches de travail, accès réservé au compte Vercel) : la variable
  `SITE_ALLOW_FIXTURE = 1`, déclarée pour l'environnement *Preview* seulement, permet de construire
  sur les données d'exemple, signalées par le bandeau « Données synthétiques d'exemple » (D74).
  Ne jamais la déclarer pour *Production*.
