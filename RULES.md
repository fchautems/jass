# Règles jouées

## Profil romand par défaut

Quatre joueurs, neuf cartes chacun, deux équipes fixes 0 et 2 contre 1 et 3. Depuis la place 0, l’ordre est 0, 3, 2, 1. Le 7 de carreau détermine le premier choisisseur. Ensuite ce rôle tourne d’un siège dans le même sens. Il choisit l’atout ou **chibre** une fois à son partenaire. Celui-ci doit choisir. Le premier choisisseur garde l’entame. Le gagnant de chaque pli entame le suivant. Ces conventions de départ sont celles du projet.

### Valeur des cartes

L’ordre dans chaque ligne va de la carte la plus forte à la plus faible. Les parenthèses donnent les points.

| Mode | Cartes |
|---|---|
| Atout | V (20), 9 (14), A (11), R (4), D (3), 10 (10), 8 (0), 7 (0), 6 (0) |
| Autre couleur | A (11), R (4), D (3), V (2), 10 (10), 9 (0), 8 (0), 7 (0), 6 (0) |
| Obenabe | A (11), R (4), D (3), V (2), 10 (10), 9 (0), 8 (8), 7 (0), 6 (0) |
| Undenufe | 6 (11), 7 (0), 8 (8), 9 (0), 10 (10), V (2), D (3), R (4), A (0) |

Une couleur d’atout bat toute autre couleur. Sans coupe, seul un joueur ayant fourni peut gagner. Obenabe et Undenufe sont sans atout. On fournit si possible. Dans chaque mode les cartes valent 152 points, plus 5 pour le dernier pli. Voir les [bases Swisslos](https://www.swisslos.ch/fr/jass/informations/les-regles-du-jass/bases-du-jass.html) et le [règlement du championnat, sections 2.03 à 2.05](https://static.swisslos.ch/media/fr/swisslos/jass/ssm/r%C3%A8glement-official-championnat-suisse-de-chibre.pdf).

### Fourniture et coupe

- On peut couper même avec la couleur demandée. Avec la couleur, on fournit ou on coupe. Sans elle, on peut aussi défausser. Si l’atout est demandé, le bour (valet d’atout) seul peut être retenu.
- Pour une entame hors atout, une sous-coupe se juge par rapport au **plus fort** atout déjà posé. Le profil historique `forced` l’interdit tant qu’un autre coup est possible. Avec `all_trumps`, elle est permise dès qu’il ne reste que des atouts, selon le règlement du championnat. Avec `free`, elle est toujours permise si la coupe est permise. L’option `cut_with_suit=false` oblige à fournir quand on peut.
- Sur une entame à l’atout, aucune obligation de monter. Les coups offerts à l’humain et aux agents sont calculés par la même fonction.

La version 2.0.5 de [jass-kit](https://pypi.org/project/jass-kit/) accepte parfois une coupe intermédiaire après deux coupes. Par exemple, après une entame cœur, 7 puis valet de carreau atout, elle peut accepter l’as de carreau avec d’autres couleurs en main. Ici le valet est maître et l’as serait une sous-coupe. Le contrôle différentiel de `scripts/compare_jass_kit.py` identifie et dénombre cette seule divergence admise.

### Annonces, stöck et sortie

- À sa première carte, chaque joueur révèle ses annonces. Dans une couleur, l’ordre des suites va du 6 à l’as. Une suite **maximale** de 3 cartes vaut 20, de 4 vaut 50, de 5 vaut **100 une seule fois**. Deux suites disjointes sont possibles. Le projet conserve le plafond de 100 au-delà de cinq cartes. Certains barèmes suisses augmentent ensuite, comme celui de [Ramseier](https://www.ramseier.ch/fr/coulisses/lejass-vraiment-suisse/).
- Carrés de 10, dames, rois, as à 100, de 9 à 150, de valets à 200. Le projet permet le chevauchement d’une suite et d’un carré. Après le premier pli, la meilleure annonce départage les équipes par points, longueur, hauteur, priorité à l’atout, puis ordre de révélation. Toute l’équipe gagnante marque ses annonces. Ces mêmes conventions locales restent actives si l’on combine annonces et modes sans atout.
- Le roi et la dame d’atout détenus ensemble valent 20 points indépendants, révélés à la pose du second. Aucun stöck sans atout.
- Gagner les neuf plis donne la prime de match de 100, soit 257 avant annonces. Un multiplicateur s’applique à tout le total de la donne, bonus compris. Les plis affichés restent sur 157.
- La partie se termine **après la donne** à partir de 1 000 points. Si les deux équipes y parviennent, le total supérieur gagne, l’égalité exacte est un nul. Cette décision antérieure diffère des priorités de sortie et du nombre de tours du [Chibre en ligne Swisslos](https://www.swisslos.ch/fr/jass/informations/les-regles-du-jass/le-chibre.html).

## Profils fournis

| Nom | Écarts au romand |
|---|---|
| `romand` | Profil de référence |
| `pique` | Pique ×2, cible 1 500 |
| `tournoi` | Six contrats, sous-coupe avec uniquement des atouts, sans annonces, stöck ni prime de match. Profil de rejeu à 157, sortie locale conservée |
| `ouvert` | Six contrats, couleurs noires ×2, modes sans atout ×3, cible 2 500, sous-coupe comme au tournoi |
| `strict` | Chibre interdit, coupe seulement en l’absence de la couleur |
| `libre` | Sous-coupe libre, sans annonces ordinaires, avec stöck |

Un fichier JSON peut remplacer le nom d’un profil pour l’entraînement ou l’évaluation. Les champs absents prennent la valeur romande. Les six multiplicateurs suivent l’ordre carreau, cœur, pique, trèfle, Obenabe et Undenufe. Si `pique_double` est vrai, le facteur pique est fixé à 2.

```json
{
  "target_score": 1500, "chibre": true, "announcements": true,
  "stoeck": false, "cut_with_suit": true, "undercut": "forced",
  "obenabe": true, "undenufe": true, "match_bonus": 100,
  "multipliers": [1, 1, 2, 1, 2, 2]
}
```
