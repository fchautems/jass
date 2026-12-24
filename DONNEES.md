# Données, droits et reproductibilité

## Ce que le programme utilise

Sans fichier humain autorisé, la préparation fabrique des démonstrations du bot heuristique et les identifie comme telles dans le manifeste. On peut aussi enregistrer **uniquement sur ce PC** les donnes terminées à la table. Le moteur a besoin des 36 cartes pour les rejouer, mais la cible d’imitation locale est uniquement la décision de la place humaine. La collecte est désactivée par défaut. Les sources restent dans `donnees/` et les entraînements dans `runs/`, hors Git.

Ne pas publier de fichiers, de statistiques individuelles, de corpus transformés ni de modèles dérivés sans droits correspondants. Ne transférer sur un GPU externe que les éléments dont le traitement distant est permis. Le téléchargement est distinct du calcul. Il n’existe aucun envoi automatique des coups.

## Audit du 24 décembre 2026

| Ressource | Vérification | Décision |
|---|---|---|
| [Donnes HSLU](https://github.com/fierc3/DL4G-HSLU/tree/main/Data/games) | Arbre Git à `b7bf6ef`, 19 archives `.txt.gz`. Format de lignes JSON contrôlé sur un en-tête décompressé | Pas de licence explicite identifiée pour ces données |
| [Statistiques](https://github.com/fierc3/DL4G-HSLU/blob/main/Data/stat/player_all_stat.json) | 548 838 octets. Liste avec `id`, `nr`, `mean`, `std` | Même réserve. Ne pas classer les joueurs sur les résultats de test |
| [Atouts](https://github.com/xXTime-OnXx/dl4g-jass-bot/blob/main/data/2018_10_18_trump.csv) | `3a73859`, 29 435 104 octets. 39 colonnes sans en-tête. Les neuf bits de main, l’indicateur de passe et les valeurs 0 à 6 ont été vérifiés sur le début | Même réserve |
| [Description du corpus](https://github.com/dariohug/stammtisch/blob/main/data/README.md) et [script de référence](https://github.com/dariohug/stammtisch/blob/main/scripts/fetch_data.sh) | Volumes annoncés de 1 821 878 donnes de 2017–2018 et 359 825 décisions d’atout, sans recomptage intégral local | [Le site de l’auteur](https://dariohug.ch/stammtisch/) indique une autorisation pour ses travaux. Aucune extension de celle-ci à ce dépôt n’a été identifiée |

L’inventaire et les formats ont été vérifiés sans enregistrer le corpus humain. Le classement nominal des joueurs et l’utilisation générale des archives restent conditionnés à une base d’utilisation établie. La licence GPL du code jass-kit présent dans un sous-dossier ne couvre pas par elle-même les données. Aucun contact avec les auteurs.

## Import autorisé

La commande `python jass.py telecharger --autorisation F:\chemin\droits.json` s’utilise seulement si on dispose effectivement des droits. Le fichier local, hors Git, doit contenir une référence documentée (`reference`), la valeur booléenne `entrainement_autorise` et une liste `fichiers` parmi `donnes`, `atouts`, `statistiques`. La déclaration n’octroie aucun droit. Le programme ne sait pas vérifier une convention. Il récupère uniquement les catégories listées aux révisions Git figées, contrôle les fichiers, conserve les sommes SHA-256 et reprend après interruption. Il refuse d’écraser un fichier différent.

Pour des fichiers obtenus légalement par ailleurs, indiquer directement leur dossier local.

```powershell
.\.venv\Scripts\python.exe jass.py preparer --humains donnees/sources --minimum 500 --top 0.10 --donnes 0
```

- Le champ `game` des archives contient le contrat, le donneur, l’indicateur `forehand` (0 après chibre) et neuf plis de quatre cartes. Le premier joueur est le voisin de droite du donneur. L’ordre des codes est D, H, S, C puis A, K, Q, J, 10, 9, 8, 7, 6. Contrats de 0 à 5 dans cet ordre suivi d’Obenabe et Undenufe. Les cartes sont redistribuées et triées avant rejeu. Les décisions n’ont jamais accès à leur ordre futur. Profil `tournoi` à 157 points, sans bonus, scores de partie inconnus mis à zéro.
- CSV `*trump.csv` avec 36 bits, indicateur de chibre préalable (1 après passe), identifiant et choix (6 pour chibrer). Contrôle des neuf cartes et du masque incluant l’interdiction de re-chibrer. En l’absence de données de classement et pour exploiter *tous* les joueurs, indiquer explicitement `--minimum 0 --top 1`.
- Une donne est identifiée par ses quatre mains initiales triées, indépendamment des sièges. Les doublons sont éliminés. La partition déterministe par empreinte est de 80 %, 10 %, 10 % en espérance. Toutes les décisions d’une donne restent ensemble. Les donnes locales d’une même partie partagent un identifiant. Pour le CSV, toute main identique à une main des archives est écartée puis la séparation est faite par main.
- La note de sélection est la moyenne des points de plis de l’équipe du joueur sur les seules donnes d’entraînement. On garde par défaut le meilleur décile parmi ceux avec au moins 500 donnes d’entraînement. C’est une approximation qui dépend aussi des partenaires. `--stats-independantes` remplace ce calcul uniquement si les statistiques proviennent d’une période distincte et documentée. Le fichier global des miroirs n’est **jamais** appliqué automatiquement.
- Les décisions forcées n’apportent pas d’information de choix. Elles sont rejouées mais exclues de la perte et de la précision. Les données sont découpées en blocs compressés, sans identifiants individuels, avec empreinte, effectifs et provenance. `donnees/actif.json` pointe sur la dernière préparation terminée. L’ancien corpus reste intact si la nouvelle préparation échoue. Les identifiants sélectionnés ne sont pas exportés.
- La préparation de toutes les archives n’a pas été chronométrée. Deux passages servent à valider et classer, puis à encoder les décisions retenues. Vérifier l’espace libre sur le disque du projet pour l’index temporaire et les blocs avant un import de grande taille.

## Choix techniques

- [Stammtisch](https://github.com/dariohug/stammtisch) associe un moteur C++, imitation, recherche sur distributions plausibles et évaluation sur donnes dupliquées. Son format d’actions et sa méthode de contrôle différentiel sont utiles. Les sources et les poids sans licence de réemploi claire ne sont pas incorporés.
- [JassAI](https://github.com/luegl/JassAI) entraîne par PPO avec deux réseaux et un adversaire fixe. L’auteur relève une spécialisation contre cet adversaire. Ici un tronc commun apprend les contrats et les cartes face à plusieurs adversaires.
- [JassTheRipper](https://github.com/JoelNiklaus/JassTheRipper) (MIT) fournit une référence Java pour la recherche Monte-Carlo. [gym-jass](https://github.com/JoelNiklaus/gym-jass) (MIT) synchronise client et serveur. Leur ajout imposerait une seconde exécution des règles et une autre pile d’exécution.
- [jass-kit 2.0.5](https://pypi.org/project/jass-kit/) (GPLv3 dans la distribution) sert d’oracle externe optionnel de développement. Voir [les différences](RULES.md). Le moteur et ses conventions de jeu restent communs à l’interface et à l’entraînement.
- PyTorch fournit les couches, le calcul des gradients, AdamW et la sérialisation. Un réseau invariant à la permutation des couleurs hors attributs de règles traite séparément chacune des quatre couleurs avec les mêmes poids. Il combine le contexte global, les cartes candidates et une estimation de valeur. L’identité du joueur est relative au siège actif. La vue comprend main, historique public ordonné, pli en cours, annonces révélées, stöck déjà marqué, scores, règles et multiplicateurs. L’API de décision n’accepte aucune autre main.
