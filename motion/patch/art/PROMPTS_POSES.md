# Prompts — poses de la Renarde (Le Verdict du Patch)

Présentatrice du « Verdict du Patch ». Chaque prompt est complet : le copier tel quel. (Les prompts de la Fouine restent dans `motion/curios/art/PROMPTS_POSES.md`.)

**Règles pour toutes les images**
- Toujours joindre `motion/patch/art/source/renarde_reference.jpg` comme référence (la Renarde neutre déjà recadrée ; ne pas utiliser `renarde_neutre.jpg`, dont le cadrage est trop grand) (plus l'image précédente quand c'est indiqué : images intermédiaires et variantes bouche ouverte).
- Résultat attendu : JPEG ou PNG **1024 × 1024**, fond vert uni, à déposer dans `motion/patch/art/source/` sous le nom `renarde_<clé>.jpg`.
- Cadrage de la référence : pointe des oreilles à y ≈ 94, bord du bureau à y ≈ 827, bas des pattes à y ≈ 879, buste centré sur x = 512 ; même carrure (épaules étroites) que la référence. Une image dont la tête ou le buste a bougé ou changé de taille est à refaire (ou je la recadre si l'écart est faible).
- Générer dans l'ordre du tableau : chaque intermédiaire s'appuie sur l'image qui la précède.

**27 images**

| # | Clé | Pose | Usage | Références à joindre |
|---|---|---|---|---|
| 1 | `juge` | Juge | annonce du verdict ; début du coup de marteau | `renarde_reference.jpg` |
| 2 | `marteau_arme` | Marteau — armé (anticipation) | séquence marteau, image 2/5 (≈ 6 images à 30 i/s) | `renarde_reference.jpg + renarde_juge.jpg` |
| 3 | `marteau_descente` | Marteau — descente | séquence marteau, image 3/5 (2 images seulement) | `renarde_reference.jpg + renarde_marteau_arme.jpg` |
| 4 | `marteau` | Marteau — impact | séquence marteau, image 4/5 (≈ 4 images + secousse en code) | `renarde_reference.jpg + renarde_marteau_descente.jpg` |
| 5 | `marteau_rebond` | Marteau — rebond | séquence marteau, image 5/5 (≈ 8 images, puis retour à juge) | `renarde_reference.jpg + renarde_marteau.jpg` |
| 6 | `pointe_gauche_mi` | Pointer à gauche — mi-chemin | entre neutre et pointe_gauche | `renarde_reference.jpg` |
| 7 | `pointe_gauche` | Pointer à gauche | désigner une carte ou le tableau à côté d'elle | `renarde_reference.jpg` |
| 8 | `pointe_gauche_parle` | Pointer à gauche — bouche ouverte | désigner une carte ou le tableau à côté d'elle (alterner avec pointe_gauche pour parler) | `renarde_reference.jpg + renarde_pointe_gauche.jpg` |
| 9 | `pointe_haut_mi` | Pointer en haut — mi-chemin | entre neutre et pointe_haut | `renarde_reference.jpg` |
| 10 | `pointe_haut` | Pointer en haut | désigner l'écran au-dessus d'elle | `renarde_reference.jpg` |
| 11 | `pointe_haut_parle` | Pointer en haut — bouche ouverte | désigner l'écran au-dessus d'elle (alterner avec pointe_haut pour parler) | `renarde_reference.jpg + renarde_pointe_haut.jpg` |
| 12 | `pouce_mi` | Pouce — mi-chemin | entre neutre et pouce_haut / pouce_bas | `renarde_reference.jpg` |
| 13 | `pouce_haut` | Pouce levé | buff ou pari réussi | `renarde_reference.jpg` |
| 14 | `pouce_bas` | Pouce baissé | nerf ou pari raté | `renarde_reference.jpg` |
| 15 | `carte_sort` | Carte — sortie | entre neutre et carte | `renarde_reference.jpg` |
| 16 | `carte` | Carte | présenter une carte (incrustée en code dans le rectangle blanc) | `renarde_reference.jpg` |
| 17 | `carte_parle` | Carte — bouche ouverte | présenter une carte (incrustée en code dans le rectangle blanc) ; alterner avec carte pour parler | `renarde_reference.jpg + renarde_carte.jpg` |
| 18 | `reflechit` | Réfléchit | « est-ce assez ? » | `renarde_reference.jpg` |
| 19 | `sceptique` | Sceptique | nerf discutable (Valkyrie) | `renarde_reference.jpg` |
| 20 | `sceptique_parle` | Sceptique — bouche ouverte | nerf discutable (Valkyrie) ; alterner avec sceptique pour parler | `renarde_reference.jpg + renarde_sceptique.jpg` |
| 21 | `carnet` | Carnet | noter les paris | `renarde_reference.jpg` |
| 22 | `triomphe_arme` | Triomphe — préparation | entre neutre et triomphe | `renarde_reference.jpg` |
| 23 | `triomphe` | Triomphe | pari gagné | `renarde_reference.jpg + renarde_triomphe_arme.jpg` |
| 24 | `grimace` | Grimace | pari raté, assumé | `renarde_reference.jpg` |
| 25 | `haussement_mi` | Haussement — mi-chemin | entre neutre et haussement | `renarde_reference.jpg` |
| 26 | `haussement` | Haussement d'épaules | « trop tôt pour le dire » | `renarde_reference.jpg + renarde_haussement_mi.jpg` |
| 27 | `chuchote` | Chuchote | confidence, secret | `renarde_reference.jpg` |

## 1. `juge` — Juge

Usage : annonce du verdict ; début du coup de marteau. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: solemn judge expression, slight confident smile, mouth closed, holding a small wooden judge's gavel raised at shoulder height in her right hand (image left), left hand resting flat on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 2. `marteau_arme` — Marteau — armé (anticipation)

Usage : séquence marteau, image 2/5 (≈ 6 images à 30 i/s). Références : `renarde_reference.jpg + renarde_juge.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: winding up to strike, the small wooden gavel raised high above her head in her right hand (image left), elbow bent, upper body leaning back very slightly, eyes narrowed with determination, mouth closed in a tight smile. Left hand still resting flat on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no motion lines). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Gavel head at least 8% below the top edge. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 3. `marteau_descente` — Marteau — descente

Usage : séquence marteau, image 3/5 (2 images seulement). Références : `renarde_reference.jpg + renarde_marteau_arme.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: caught halfway down in a fast downward swing, NOT holding the gavel upright: her right hand (image left) at chest height, slightly in front of her body, forearm angled downward, the gavel shaft tilted almost horizontal with the gavel head leading the motion and pointing down toward the desk, about a hand's width above the desk edge, left of the center of her body. Eyes half shut with effort, teeth clenched in a determined grin, not laughing. Left hand still resting flat on the desk exactly as in the reference. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no motion blur, no speed lines). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 4. `marteau` — Marteau — impact

Usage : séquence marteau, image 4/5 (≈ 4 images + secousse en code). Références : `renarde_reference.jpg + renarde_marteau_descente.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: striking the desk with the small wooden gavel held in her right hand only (image left), gavel head hitting the desk edge just left of the center of her body, at the bottom of the bust. Her left hand stays resting flat on the desk exactly as in the reference and does not touch the gavel. Eyes squeezed shut with determination, mouth wide open as if shouting "Verdict!". Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no motion lines, no impact effects, no dust). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 5. `marteau_rebond` — Marteau — rebond

Usage : séquence marteau, image 5/5 (≈ 8 images, puis retour à juge). Références : `renarde_reference.jpg + renarde_marteau.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: just after striking the desk, the small wooden gavel bounced back up a little, held loosely just above the desk edge in her right hand (image left), wrist relaxed, eyes opening again, satisfied confident closed-mouth smile, chin slightly raised. Left hand still resting flat on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no impact effects). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 6. `pointe_gauche_mi` — Pointer à gauche — mi-chemin

Usage : entre neutre et pointe_gauche. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: starting to point toward the left side of the image: right arm (image left) halfway raised, elbow bent, hand at chest height with the index finger beginning to extend, head starting to turn toward the left, mouth closed. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 7. `pointe_gauche` — Pointer à gauche

Usage : désigner une carte ou le tableau à côté d'elle. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: pointing with her right index finger (image left) toward the left side of the image, arm extended sideways but kept inside the frame, head turned slightly toward the pointing direction, eyes looking at it, confident smile, mouth closed. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Only the arm moves; the torso must not shift. Fingertip at least 8% away from the left edge. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 8. `pointe_gauche_parle` — Pointer à gauche — bouche ouverte

Usage : désigner une carte ou le tableau à côté d'elle (alterner avec pointe_gauche pour parler). Références : `renarde_reference.jpg + renarde_pointe_gauche.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: pointing with her right index finger (image left) toward the left side of the image, arm extended sideways but kept inside the frame, head turned slightly toward the pointing direction, eyes looking at it, confident smile, mouth open mid-sentence, as if talking. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Only the arm moves; the torso must not shift. Fingertip at least 8% away from the left edge. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 9. `pointe_haut_mi` — Pointer en haut — mi-chemin

Usage : entre neutre et pointe_haut. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: right hand (image left) rising toward her head, at shoulder height, index finger beginning to extend upward, eyes starting to look up, mouth closed. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 10. `pointe_haut` — Pointer en haut

Usage : désigner l'écran au-dessus d'elle. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: pointing straight up with her right index finger (image left), hand raised beside her head at ear level, eyes looking up, enthusiastic expression, mouth closed. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Raised fingertip at least 8% below the top edge. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 11. `pointe_haut_parle` — Pointer en haut — bouche ouverte

Usage : désigner l'écran au-dessus d'elle (alterner avec pointe_haut pour parler). Références : `renarde_reference.jpg + renarde_pointe_haut.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: pointing straight up with her right index finger (image left), hand raised beside her head at ear level, eyes looking up, enthusiastic expression, mouth open mid-sentence, as if talking. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Raised fingertip at least 8% below the top edge. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 12. `pouce_mi` — Pouce — mi-chemin

Usage : entre neutre et pouce_haut / pouce_bas. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: right hand (image left) rising to chest height as a closed fist, thumb still tucked in, attentive expression, mouth closed. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 13. `pouce_haut` — Pouce levé

Usage : buff ou pari réussi. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: big thumbs up with her right hand (image left) held at chest height in front of her shirt, happy closed-mouth smile, one eyebrow raised playfully. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 14. `pouce_bas` — Pouce baissé

Usage : nerf ou pari raté. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: thumbs down with her right hand (image left) held at chest height in front of her shirt, disappointed pout, eyebrows tilted, ears slightly lowered. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 15. `carte_sort` — Carte — sortie

Usage : entre neutre et carte. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: lifting a blank playing card, a perfectly flat, upright, untilted rectangle with a 285:420 ratio, about 22% of the image height, filled with flat pure white, no drawing, no text, no border decoration, fingers only on its edges, held with both hands low at chest height, its bottom third still hidden behind the desk edge, looking at the camera with a teasing smile, mouth closed. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 16. `carte` — Carte

Usage : présenter une carte (incrustée en code dans le rectangle blanc). Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: holding up a blank playing card, a perfectly flat, upright, untilted rectangle with a 285:420 ratio, about 22% of the image height, filled with flat pure white, no drawing, no text, no border decoration, fingers only on its edges, facing the camera with both hands at shoulder height, slightly to the left of her face (image left). Proud presenting smile, mouth closed. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 17. `carte_parle` — Carte — bouche ouverte

Usage : présenter une carte (incrustée en code dans le rectangle blanc) ; alterner avec carte pour parler. Références : `renarde_reference.jpg + renarde_carte.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: holding up a blank playing card, a perfectly flat, upright, untilted rectangle with a 285:420 ratio, about 22% of the image height, filled with flat pure white, no drawing, no text, no border decoration, fingers only on its edges, facing the camera with both hands at shoulder height, slightly to the left of her face (image left). Proud presenting smile, mouth open mid-sentence, as if talking. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 18. `reflechit` — Réfléchit

Usage : « est-ce assez ? ». Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: thinking, right paw under her chin (image left), eyes looking up and to the side, mouth slightly pursed, head tilted a little. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no thought bubble). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 19. `sceptique` — Sceptique

Usage : nerf discutable (Valkyrie). Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: arms crossed over her chest, one eyebrow strongly raised, half-lidded skeptical eyes, lopsided doubtful smile, mouth closed. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 20. `sceptique_parle` — Sceptique — bouche ouverte

Usage : nerf discutable (Valkyrie) ; alterner avec sceptique pour parler. Références : `renarde_reference.jpg + renarde_sceptique.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: arms crossed over her chest, one eyebrow strongly raised, half-lidded skeptical eyes, lopsided doubtful smile, mouth open mid-sentence, as if talking. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 21. `carnet` — Carnet

Usage : noter les paris. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: writing in a small leather notebook held open on the desk with her left paw (image right), a quill pen in her right paw (image left), looking at the camera with a mischievous smile as if taking a bet. Notebook pages blank. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 22. `triomphe_arme` — Triomphe — préparation

Usage : entre neutre et triomphe. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: both fists clenched in front of her chest, shoulders hunched up with excitement, eyes wide and sparkling, lips pressed in a held-back grin, just before bursting with joy. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 23. `triomphe` — Triomphe

Usage : pari gagné. Références : `renarde_reference.jpg + renarde_triomphe_arme.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: both fists raised in victory beside her head at ear height, elbows bent, big open-mouth joyful grin, eyes closed happily. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no confetti, no sparkles). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Both fists at least 8% away from the top and side edges. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 24. `grimace` — Grimace

Usage : pari raté, assumé. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: embarrassed grimace, teeth clenched in an awkward smile, one eye squinting, right paw scratching the back of her head (image left), ears slightly flattened. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line, no sweat drop). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 25. `haussement_mi` — Haussement — mi-chemin

Usage : entre neutre et haussement. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Animation in-between frame: only the arm(s) and the facial expression change, everything else stays identical to the previous frame given as reference. Pose: shoulders starting to rise, both hands lifting off the desk with palms beginning to turn up, eyebrows starting to rise, neutral mouth. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 26. `haussement` — Haussement d'épaules

Usage : « trop tôt pour le dire ». Références : `renarde_reference.jpg + renarde_haussement_mi.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: shrugging, shoulders raised, both palms open and turned up at waist height on each side, eyebrows raised, small uncertain smile. Symmetrical pose. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Both hands at least 8% away from the side edges. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```

## 27. `chuchote` — Chuchote

Usage : confidence, secret. Références : `renarde_reference.jpg`.

```
Same character as the reference image: anthropomorphic female red fox, warm orange-red fur, white muzzle, cheeks and chest, black-tipped pointed ears, amber-gold eyes with a sharp, clever, slightly mischievous look. Outfit: fitted black satin waistcoat with small gold buttons over a crisp white shirt with the sleeves rolled up just below the elbows, shiny gold sleeve garters on both upper arms, thin gold pocket-watch chain across the waistcoat; nothing behind the ears, no pencil. Same body proportions, shoulder width and silhouette as the reference. Same art style: clean cartoon illustration, bold dark outlines, soft cel shading. Pose: whispering a secret, right paw raised beside her mouth (image left), leaning very slightly toward the camera with the head kept at the same height and size, eyes glancing sideways, conspiratorial smile. Other hand resting on the desk. Framing (mandatory): square 1024×1024 image, flat uniform chroma-key green background (pure #33CC11, no gradient, no shadow, no floor, no desk line). Exactly the same framing, scale and camera as the reference: front view, eye level, no zoom, no tilt. Torso, head and shoulders at the same position and size as the reference, perfectly centered horizontally, top of the ear tips at about 9% from the top edge, desk edge at about 81% height, bottom of the paws at about 86% height. Everything fully inside the frame with at least 8% margin on every side: ears, hands, fingers and props never cropped.
```
