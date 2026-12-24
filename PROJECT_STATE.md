# Reprise du Jass romand

Branche `codex/ia-chibre-romand` issue de `10123c5` (main synchronisée), 24 décembre 2026.

## Audit initial

- Moteur Python, bots, serveur web et deux lanceurs préservés. Aucun état de projet antérieur. Les 22 tests passent sur la base. Deux assertions valident à tort le cumul de sous-suites.
- Décisions du dépôt à conserver dans le profil romand (commits `4368563`, `c004bd3`, `6eb8a9b`, `3a432d1`) — sens antihoraire, points de plis séparés, coupe même si on a la couleur, match et sortie en fin de donne.
- Windows, Python 3.12.10, GTX 1070 Ti 8 Go, pilote 560.94. Le Python global a PyTorch CPU. Environnement de travail isolé sous `.venv`. Le lanceur `py` ne trouve pas Python sur cette machine.
- Miroirs HSLU et projets de référence examinés, détails dans [DONNEES.md](DONNEES.md). Aucune autorisation explicite repérée pour entraîner sur les archives Swisslos. Ni données ni poids ni secrets dans Git. Aucune prise de contact ni dépense.

## Moteur validé

- Six profils et variantes JSON dans `options.py`. Barème, exceptions et divergences dans [RULES.md](RULES.md). Une suite de cinq donne exactement 100. Vue publique enrichie de l’historique des cartes visibles et des règles. Identifiants compatibles HSLU dans `actions.py`.
- 43 tests passés. `python -m jass_chibre.validation --donnes 12000` avec `PYTHONPATH=src`, graine 42. 2 000 donnes par profil, 432 000 poses, 4 991 chibres, invariants vérifiés.
- Contrôle supplémentaire avec `scripts/compare_jass_kit.py --donnes 10000` et jass-kit 2.0.5 dans le chemin Python de test. 360 000 décisions et calculs de fin de pli. 552 divergences de masque, toutes de la catégorie décrite dans RULES. Aucun écart sur les vainqueurs et les points contrôlés. Le paquet GPL n’est ni copié ni requis par le jeu.

## Données et représentation

- [DONNEES.md](DONNEES.md) décrit l’audit des références, les réserves d’utilisation et le format. Aucune archive humaine enregistrée ni exploitée en apprentissage. Import et contrôle d’intégrité testés sur fixtures synthétiques aux formats JSON gzip, CSV et statistiques, accès réseau simulé pour le test de récupération.
- PyTorch 2.7.1+cu118 sur F: reconnaît la GTX 1070 Ti et passe un calcul avant et arrière, ainsi qu’une première inférence du réseau de 79 023 paramètres. 50 tests passés, dont interchangeabilité des mains cachées, permutation des couleurs, masquage et rechargement.
- Démonstrations heuristiques, données autorisées et journal des coups locaux partagent la même chaîne. Les lanceurs utilisent les mêmes entrées que la ligne de commande Python.

## Apprentissage et évaluation

- 55 tests passés. Les tests incluent arrêt en cours d’époque, reprise de PPO avec état de l’optimiseur et tirages, conservation des générations, contrôle des deux têtes de politique et de la valeur, évaluation en donnes et en parties. Sur CPU, les poids finaux interrompus et continus concordent au bit près à limites de lots identiques.
- Essais isolés dans `.local`. Après quatre époques sur 180 donnes de démonstration produites par le bot, précision de validation des cartes de 53,7 à 69,9 % sur 605 décisions. Norme du changement des paramètres 7,56. 128 donnes de PPO sur GPU puis 64 sur CPU, poids identiques au transfert, évolution de norme 0,282 sur CPU. Aucune conclusion de supériorité sur ces petits échantillons.
- Mesure exploratoire locale en FP32, mini-lots de 1 024, médiane des trois derniers lots sur quatre hors démarrage. 32, 96 et 192 tables donnent respectivement 158, 198 et 171 donnes/s sur CPU, 108, 171 et 201 sur GTX. Débit dépendant des positions, du profil et de la machine.

## Parcours Windows et table

- 58 tests. Installation sur F: via INSTALLER, 1 024 démonstrations (797, 120 et 107 donnes par ensemble), 22 397 décisions libres d’entraînement, six époques puis 1 536 + 768 donnes PPO par les lanceurs. Sauvegarde locale dans `runs/principal`, étape 690, 18 parties complètes réparties parmi les tables en cours. Le champion de sélection reste la génération zéro.
- EVALUER sur les six profils et cinq adversaires à 150 paires. Réseau actuel romand contre aléatoire +62,89 points par donne, contre simple +17,57, contre heuristique −0,08 avec IC 95 % [−4,34, +4,18]. Résultats archivés localement dans `runs/principal/mesures.jsonl`. Deux processus de collecte CPU testés dans un dossier séparé, reprise sur GPU.
- Dans Chrome sans fenêtre, partie courte à six contrats puis partie romande à 1 000 points en dix donnes (1 059 contre 1 111). 90 cartes à la place humaine pilotées par le script. Redémarrage en profil strict, collecte de test temporaire et tableau de bord contrôlés. Artefacts locaux sous `.local/verification`.

## RunPod préparé, aucune location

- `RUNPOD.bat` lance un diagnostic hors ligne par défaut. [RUNPOD.md](RUNPOD.md) décrit les transferts sur liste positive, le contrôle SSH, les sauvegardes et la supervision autonome d’un pod déjà démarré. Aucun démarrage de ressource payante, aucune suppression de volume.
- 62 tests passés. Empreintes et exclusions vérifiées. Archive réelle locale de l’étape 690 restaurée dans un dossier neuf, puis reprise de 16 donnes sur CPU jusqu’à 693. Arrêt et panne du superviseur simulés avec des substituts locaux, sans compte ni pod réel. La tarification reste estimée à partir du prix saisi.

## Recherche de fin de donne et niveau

- 69 tests passent. Sur 60 positions des six profils, la répartition réelle figure parmi les mondes compatibles avec la vue publique. La recherche sur les trois derniers plis échantillonne jusqu’à 12 répartitions, optimise chaque fin de donne par équipe et départage les égalités avec le réseau. Option désactivable dans la table et facultative en évaluation.
- Sur 400 paires romandes (graine 98273), gain de +4,65 points par donne contre le même réseau nu, IC 95 % [3,47, 5,83]. Sur 120 paires à 1 000 points (graine 70007) contre le bot heuristique, 142/240 victoires avec recherche, 117/240 sans. Par défaut la table joue avec `last.pt` et recherche, la référence de sélection `best.pt` reste disponible séparément.
- `EVALUER.bat --serie` mesure les générations sur un même repère fixe. Les quatre générations restent proches de l’heuristique. Aucun avantage humain démontré. Copie locale restaurée puis reprise avec PyTorch 2.15 CPU et 2.7.1 CUDA, étapes 693 → 696 → 699.

## Reprise sur le PC

- 72 tests passent. `REPRENDRE.bat` prolonge la série active. `PREENTRAINER.bat` après une phase RL ou pour un corpus différent démarre une série séparée en important les poids. Le choix est enregistré dans `runs/actif.json` après sauvegarde. La série d’origine reste accessible par `--run runs/principal`.
- Les limites courtes en nombre de parties utilisent un nombre réduit de tables. La reprise du RL conserve le réglage des lots sauf modification explicite. Une imitation interrompue peut aussi s’arrêter à la validation entre deux blocs.
- À vérifier avant livraison — exécution depuis une archive Git propre, avec les dépendances isolées du projet.
