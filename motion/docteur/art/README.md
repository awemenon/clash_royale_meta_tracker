# Art du « Diagnostic du Dr Moustache » (cabinet médical et bloc opératoire, présenté par la Chatte)

Images générées par IA par l'humain (2026-12-03), sources dans `source/`.
- `cabinet.jpg` (buffs, salle d'attente, ordonnance) et `bloc.jpg` (nerfs) : agrandis en 1080 × 1920 depuis `source/`
  (768 × 1365). Écran du cabinet ≈ x 184–896, y 364–850 ; écran du bloc ≈ x 100–980, y 342–868. Bureau à gauche (D119).
- `chatte_*.png` : 14 poses fournies par l'humain (2026-12-03), fond vert détouré par `detourer.py` (qui affiche le
  décalage de la tête par rapport à la pose neutre : ≤ 2 px, sauf écoute 12 px et surprise 4 px). RGBA 1024², même
  cadrage que les autres présentateurs. Poses : neutre, parle, cligne, clin, salut1 / salut2, tampon (levé),
  tampon_frappe, serieuse, ecoute (stéthoscope aux oreilles), satisfaite, surprise (pas encore utilisée),
  bloc_neutre / bloc_parle (tenue de bloc, scènes de nerf).
- La Chatte est placée 60 px plus à droite que les autres présentateurs (x = −90) pour que le tampon reste dans l'image.
- Prompts de génération : `PROMPTS.md`.
