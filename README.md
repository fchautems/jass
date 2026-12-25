# Jass suisse · Chibre romand

Jouez à quatre, avec un partenaire et deux adversaires pilotés par l’ordinateur. Le programme se lance en local dans le navigateur. Un même réseau apprend à choisir l’atout, à chibrer et à jouer les cartes selon les règles de la table.

**Sur un PC déjà équipé d’une sauvegarde**, double-cliquez sur **`JOUER.bat`** pour jouer ou sur **`REPRENDRE.bat`** pour prolonger l’entraînement. Les deux utilisent la série active. La sauvegarde, les parties privées et les modèles restent sur votre disque. Une copie Git seule ne les contient pas.

## Première installation sur Windows

1. Placez le projet sur le disque qui doit héberger le jeu et ses sauvegardes, son environnement Python, ses données et les fichiers temporaires. Par exemple `F:\_Projets\jass`. Installez Python 3.12 x64 avec l’option PATH si nécessaire. L’installateur accepte Python 3.11 à 3.13.
2. Lancez **`INSTALLER.bat`**. Prévoyez une connexion et plusieurs Go libres pour PyTorch. La fenêtre indique le périphérique réellement testé. L’installateur crée `.venv`, vérifie le calcul et lance les tests. Il laisse le Python système et le pilote en place.
3. Pour obtenir votre premier modèle, lancez successivement **`PREPARER_DONNEES.bat`**, **`PREENTRAINER.bat`**, puis **`ENTRAINER.bat`**. Attendez la fin de chaque étape. Sans corpus humain autorisé, la première étape produit 1 024 démonstrations du bot heuristique. L’imitation dure par défaut quatre époques. Le premier entraînement par équipes ajoute 2 048 donnes.
4. Pour la [V2](V2.md), lancez **`COMPILER_V2.bat`** avec CMake et Visual Studio C++ x64 installés. À refaire après une modification du moteur natif. Sur le PC de développement, la bibliothèque est déjà compilée.
5. Ouvrez **`JOUER.bat`**. La table privilégie le champion et la recherche V2 à 12 tirages, avec repli sur la V1 si la bibliothèque est absente. Sans modèle, les bots classiques restent disponibles. Dans **Nouvelle partie**, choisissez la variante, le partenaire, les adversaires, le rythme et la recherche. La partie romande s’arrête après la donne où une équipe atteint 1 000 points.

Laissez la fenêtre de commande de la table ouverte pendant la partie. Si le navigateur ne s’ouvre pas, allez sur [la table locale](http://127.0.0.1:8000/). Pour changer de port, utilisez `.\JOUER.bat --port 8010` depuis PowerShell dans le dossier du projet. Les anciens lanceurs `run_jass.bat` et `run_jass.py` restent disponibles.

## Continuer à entraîner

| Double-clic | Effet |
|---|---|
| `REPRENDRE.bat` | Termine une imitation interrompue ou ajoute 2 048 donnes à l’apprentissage par équipes. Après une imitation terminée, passe à cette seconde phase. |
| **`REPRENDRE_EN_CONTINU.bat`** | Entraîne le jeu et la déduction sur les mêmes donnes jusqu’au clic sur **Sauvegarder et arrêter**. Si une imitation était interrompue, la reprise finit d’abord cette phase puis s’arrête. Relancez le même fichier pour passer au jeu en continu. |
| `ENTRAINER.bat` | Démarre ou prolonge l’apprentissage par équipes. Sans imitation préalable, part de poids aléatoires. |
| `STATISTIQUES.bat` | Affiche [les courbes locales](http://127.0.0.1:8001/) et les résultats enregistrés. Peut rester ouvert pendant l’entraînement. |
| `EVALUER.bat` | Évalue le réseau seul sur le Chibre romand face aux bots et, si disponibles, aux anciennes générations. |
| `PERFECTIONNER_V2.bat` | Expérience séparée de déduction pour le champion, sur 32 lots de 192 donnes. Facultatif. La table donne priorité au meilleur réseau de déduction issu de l’entraînement commun. |
| `EVALUER_V2.bat` | Oppose le champion avec recherche au même champion sans recherche sur 48 paires romandes. Les résultats apparaissent dans Évaluations. |
| `DEFIER_STAMMTISCH.bat` | Joue 32 paires à 32 tirages contre le mode fort, en local. Requiert Node et les fichiers officiels indiqués dans [V2.md](V2.md). |
| `RUNPOD.bat` | Vérifie la préparation locale du transfert. Aucune location ni dépense automatique. |

Pour régler la durée, ouvrez PowerShell dans le dossier du projet et choisissez **une** commande.

```powershell
.\REPRENDRE.bat --secondes 1800
.\REPRENDRE.bat --donnes 10000
.\REPRENDRE.bat --parties 100
.\REPRENDRE.bat --continu
.\REPRENDRE.bat --avec-deduction --donnes 10000
.\REPRENDRE.bat --continu --sans-deduction
```

**Un seul double-clic suffit pour les deux réseaux.** Le mode continu reprend le dernier joueur et son optimiseur. Le champion reste protégé. À la première activation, la déduction reprend les meilleurs poids disponibles de la série ou l’auxiliaire local de la V2. Les deux apprentissages sont ensuite enregistrés ensemble dans `last.pt`. Une reprise limitée conserve le réglage de la série. L’option `--sans-deduction` met le second réseau en pause sans effacer ses progrès.

Dans **Entraînement**, la précision indique la proportion de cartes encore chez les trois autres joueurs attribuées au bon siège sur 96 donnes fixes de validation. La perte mesure la qualité des probabilités. La table V2 recharge à la prochaine partie la version ayant la perte la plus basse. Les duels restent nécessaires pour savoir si le niveau de jeu progresse.

Pour la GTX 1070 Ti du PC de développement, le réglage le plus rapide du dernier calibrage était `.\REPRENDRE.bat --continu --device cuda --tables 768 --lot 2048`. Ces paramètres modifient les lots de la série et restent enregistrés à la reprise. Le changement de taille des lots peut modifier l’apprentissage. Pour garder la configuration actuelle, utilisez simplement `REPRENDRE_EN_CONTINU.bat`.

Le suivi s’ouvre automatiquement dans le navigateur avec les lanceurs Windows de préentraînement, d’entraînement et de reprise. Pour arrêter, cliquez sur **Sauvegarder et arrêter** puis attendez **Arrêté · modèle sauvegardé**. Fermer l’onglet laisse le calcul en cours. Pour le retrouver, lancez `STATISTIQUES.bat`. Le port habituel est 8001, avec choix d’un port libre si ce dernier est occupé. Le serveur automatique se ferme après deux minutes sans consultation.

**L’arène du Jass** affiche les 100 dernières générations par défaut. La courbe violette lisse les mesures face au même bot sur les mêmes distributions. L’écart entre les deux moitiés de la période indique la tendance. Pour vérifier un gain, relancez une évaluation sur de nouvelles distributions. Le dernier duel de sélection compare le candidat au champion en place. Une petite majorité de victoires peut laisser le titre au champion si l’avantage en points reste incertain. G0 demeure dans l’historique. Une donne comprend neuf plis.

En secours, faites **Ctrl+C une fois** dans la fenêtre d’entraînement et attendez **État complet enregistré**. Utilisez `--sans-navigateur` pour lancer sans ouvrir le suivi.

Les limites de temps s’appliquent entre les lots. Une évaluation en cours peut prendre un peu plus de temps. Les sauvegardes sont automatiques toutes les 30 secondes entre les lots, aux générations et en fin d’exécution. Le verrou de la série évite deux écritures d’entraînement concurrentes.

### Quelle sauvegarde utiliser ?

- `runs/principal` est le dossier initial. `runs/actif.json` désigne la série active lorsqu’il existe. `--run runs/principal` permet de revenir explicitement à la première série pour une commande.
- `last.pt` est l’état de reprise complet avec poids, optimiseur, progression, tirages et scores des tables. Conservez **tout le dossier** pour garder aussi les adversaires et les mesures. L’imitation interrompue nécessite en plus son corpus exact dans `donnees`.
- `best.pt` est le champion des comparaisons en RL. `gen-*.pt` conserve les générations, dont la génération zéro au début du RL. `imitation-best.pt` est le meilleur réseau d’après la validation supervisée. Pour jouer avec un autre modèle, choisissez-le dans **Nouvelle partie**. Relancez la table après entraînement pour charger les nouveaux poids.
- Pour un essai indépendant à partir de poids existants, utilisez un nom neuf. La commande suivante initialise un nouvel optimiseur et laisse l’ancienne série intacte.

```powershell
.\ENTRAINER.bat --depuis runs/principal/last.pt --run runs/essai --profils romand,pique --donnes 4096
.\JOUER.bat --run runs/essai
```

### Apprendre de ses propres parties

Cochez **Enregistrer mes donnes sur ce PC pour l’imitation** dans **Nouvelle partie**. Seules les donnes terminées sont conservées. Les choix de la place humaine servent de cibles. L’enregistrement seul ne change pas le modèle. Après plusieurs parties, relancez la préparation puis le préentraînement. Par défaut, le journal local est ajouté aux démonstrations. Pour l’utiliser seul, lancez `.\PREPARER_DONNEES.bat --donnes 0 --local donnees/table.jsonl`. Il faut assez de parties pour alimenter l’ensemble d’entraînement.

Après un entraînement par équipes ou en cas de changement de corpus, un double-clic sur `PREENTRAINER.bat` crée une série distincte avec les poids actuels. Les prochains double-clics utilisent la nouvelle série après sauvegarde. Conservez les dossiers antérieurs. Pour les archives externes, les droits à vérifier et le filtre des joueurs, lisez [Données et droits](DONNEES.md).

## Mesurer le niveau

```powershell
.\EVALUER.bat --profils tous --paires 150
.\EVALUER.bat --serie --paires 384
.\EVALUER.bat --contre heuristique --parties --paires 120 --fin 12 --seed 70007 --device cpu
```

La première commande examine chaque variante séparément. La deuxième rejoue les générations face au même adversaire sur les mêmes tirages. La troisième évalue la configuration de la table sur 240 parties complètes, en échangeant les équipes pour chaque paire. Les parties complètes sont plus lentes que les donnes isolées. L’option `--test-imitation` sert au contrôle final sur le corpus réservé. Évitez de choisir les réglages sur ce test.

Lisez surtout l’écart de points et son intervalle à 95 %, puis les victoires. Une perte d’entraînement qui baisse ne prouve pas que le réseau joue mieux. Le niveau Elo est relatif au seul adversaire évalué. [Résultats, limites et commandes de validation](RESULTATS.md).

## Réglages et architecture

- Un seul réseau PyTorch partage ses poids entre les couleurs. Il reçoit la main du joueur, l’historique public, les annonces révélées, les scores et les règles. Les actions illégales sont masquées. Le moteur, le rejeu et la table utilisent la même vue du joueur.
- L’imitation donne davantage de poids aux décisions d’atout, plus rares. Le RL utilise PPO avec une politique et une valeur communes, une récompense par équipe sur le différentiel de points et un bonus de fin de partie. Les partenaires apprennent ensemble. Les adversaires alternent entre le modèle courant, d’anciennes générations et des bots.
- Par défaut, le premier profil est `romand`. Un profil de plus devient accessible toutes les 2 048 donnes (`--palier`). Une fois plusieurs profils disponibles, le premier reçoit environ la moitié des donnes. L’ordre se règle au lancement avec `--profils romand,pique,tournoi,ouvert,strict,libre`. Pour changer les règles d’une série déjà engagée, démarrez un essai avec `--depuis`. Voir [Règles et profils JSON](RULES.md).
- Sur GTX 1070 Ti, l’installation automatique utilise PyTorch 2.7.1 avec CUDA 11.8. `.\INSTALLER.bat --device cpu` force l’installation CPU. `--device cpu` sur une commande d’entraînement suffit pour calculer sur CPU avec la version CUDA installée. `.\.venv\Scripts\python.exe jass.py diagnostic` contrôle le calcul.
- En RL, les réglages initiaux sont 192 tables sur CUDA ou 96 sur CPU, des mini-lots de 1 024 décisions et jusqu’à 3 passes. `--tables`, `--lot`, `--passes` et `--workers` permettent de les adapter. Avec un processus, les décisions sont groupées sur le périphérique choisi. Avec plusieurs processus, la simulation et les décisions passent sur CPU et les gradients restent sur le périphérique choisi. Comparez les donnes par seconde avant d’augmenter le nombre de processus.
- `--generation` règle l’intervalle entre générations et `--selection` le nombre de paires de sélection. Le premier profil sert à la sélection. Les réglages RL sont sauvegardés avec la série. La [série de validation](RESULTATS.md) emploie des intervalles plus courts pour tester les six profils et la sélection en quelques minutes. Pour espacer les évaluations sur cette série, utilisez par exemple `.\REPRENDRE.bat --generation 4096 --selection 96 --donnes 16384`. `--help` détaille les paramètres de chaque lanceur.

## Transfert, tests et reprise du projet

Le [guide RunPod](RUNPOD.md) décrit la copie locale vérifiée, l’envoi sur un pod Linux déjà démarré, la durée, le budget estimatif, l’arrêt demandé au fournisseur et la récupération dans un nouveau dossier. Pour un essai sur Linux avec PyTorch et NumPy installés, les mêmes commandes passent par `python jass.py`, par exemple `python jass.py reprendre --device cpu --donnes 64` dans un dossier restauré.

Les modules de jeu et de décision sont séparés des interfaces. Le cœur ne dépend pas du navigateur. Les tests se lancent depuis la racine du projet.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe -m jass_chibre.validation --donnes 12000
```

[État du projet](PROJECT_STATE.md) · [Règles](RULES.md) · [Données](DONNEES.md) · [Résultats](RESULTATS.md) · [RunPod](RUNPOD.md)
