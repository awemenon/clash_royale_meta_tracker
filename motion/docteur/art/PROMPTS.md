# Prompts des poses du Dr Moustache

Poses à générer pour « Le Diagnostic du Dr Moustache » (D130). Une fois générées, déposer les images ici
sous les noms indiqués (`source/chatte_<pose>.jpg`) : elles seront détourées et branchées dans `docteur.html`.

## Règles communes (à respecter pour chaque image)

- **Donner `source/chatte_neutre.jpg` en image de référence** et demander de ne changer que ce qui est décrit.
- Format **carré 1024 × 1024**, **fond vert uni** (#3CBF1E environ), sans ombre portée ni dégradé.
- **Même cadrage** : buste centré, même taille, tête au même endroit, avant-bras et mains posés à plat sur une ligne
  horizontale vers le bas de l'image (le bureau du décor sera dessous).
- Même personnage : chatte tricolore (blanc, roux, gris-brun), yeux ambrés, blouse blanche, tunique turquoise,
  stéthoscope gris autour du cou. Même style : dessin animé, contours nets, aplats doux.
- Rien d'autre dans l'image : pas de bureau, pas de texte, pas d'accessoire non demandé.

Le bloc ci-dessous est commun à tous les prompts ; chaque pose ajoute sa ligne « Pose ».
Les prompts sont en anglais, la langue que les générateurs d'images suivent le mieux.

```
Same character, same framing and same size as the reference image: a friendly anthropomorphic calico cat doctor
(white, ginger and grey-brown fur, amber eyes), white lab coat with rolled sleeves, teal scrubs, grey stethoscope
around the neck. Bust centered, forearms and paws resting flat on an invisible desk line near the bottom.
Clean cartoon style, bold outlines, soft flat shading. Plain solid chroma-key green background (#3CBF1E),
no shadow, no gradient, no desk, no text, square 1024x1024.
```

## Priorité 1 : animation de base

### 1. `chatte_parle` : en train de parler
Alterne avec la pose neutre pendant qu'elle parle (environ 60 % de la vidéo).
```
Pose: exactly the same as the reference, mouth open mid-sentence (relaxed, friendly, showing a small pink tongue),
eyes open, same smile shape around the mouth. Only the mouth changes.
```

### 2. `chatte_cligne` : yeux fermés (clignement)
```
Pose: exactly the same as the reference, both eyes gently closed (relaxed curved eyelids with lashes), mouth in the
same closed smile. Only the eyes change.
```

### 3. `chatte_clin` : clin d'œil
```
Pose: exactly the same as the reference, winking: her left eye (on the viewer's right) closed with a playful curve,
the other eye open, slightly bigger smile. Only the face changes.
```

## Priorité 2 : gestes

### 4. `chatte_salut1` et `chatte_salut2` : coucou (2 images)
Alternées pour faire un coucou animé à l'ouverture et à la fin.
```
Pose (salut1): same as the reference, but her right paw (on the viewer's left) raised beside her head, palm open,
waving hello, fingers tilted slightly outward; the other paw stays on the desk line. Happy open-mouth smile.
```
```
Pose (salut2): identical to salut1 but the raised paw tilted the other way (slightly inward), as the second frame of
a waving animation. Everything else unchanged.
```

### 5. `chatte_tampon` : tampon levé
Moment où le tampon NERF ou BUFF s'abat sur la fiche.
```
Pose: same as the reference, her right paw (on the viewer's left) raised holding a wooden rubber stamp with a red
handle, ready to stamp; the other paw stays on the desk line. Determined, confident expression, slight smile.
```

### 6. `chatte_ecoute` : stéthoscope aux oreilles
Pendant que le moniteur trace la courbe.
```
Pose: same as the reference, stethoscope earpieces in her ears, holding the chest piece forward in her right paw
(on the viewer's left) as if listening to a patient; the other paw on the desk line. Focused expression, eyes
looking slightly up and to the right, mouth closed.
```

## Priorité 3 : expressions

### 7. `chatte_serieuse` : sérieuse, inquiète
Annonce d'un nerf.
```
Pose: exactly the same as the reference, worried and serious expression: eyebrows raised in the middle, slight
frown, mouth closed in a small flat line. Only the face changes.
```

### 8. `chatte_satisfaite` : sourire satisfait
Prescription d'un buff.
```
Pose: exactly the same as the reference, satisfied warm expression: eyes half-closed with a gentle smile, cheeks
slightly raised, mouth closed in a wide smile. Only the face changes.
```

### 9. `chatte_surprise` : surprise
```
Pose: exactly the same as the reference, surprised: eyes wide open, pupils small, eyebrows high, mouth open in a
small round "oh", ears perked up. Only the face changes.
```

## Option : tenue de bloc opératoire

Pour les scènes de nerf, au bloc. Il en faut au minimum deux images (neutre et qui parle) pour que l'animation marche
dans cette tenue.

### 10. `chatte_bloc_neutre`
```
Pose: same as the reference, but dressed for surgery: teal surgical cap covering the top of her head between the
ears (ears stay visible), surgical mask pulled down under her chin, same lab coat and stethoscope. Neutral friendly
expression, mouth closed.
```

### 11. `chatte_bloc_parle`
```
Pose: identical to chatte_bloc_neutre, mouth open mid-sentence. Only the mouth changes.
```

## Vérifier avant d'envoyer

- [ ] Superposer l'image à `source/chatte_neutre.jpg` : la tête et les mains doivent tomber au même endroit (un décalage
      se verrait en vidéo quand les poses alternent).
- [ ] Fond vert uni partout, y compris entre les bras et le corps.
- [ ] Mêmes couleurs de pelage et de blouse que la référence.
