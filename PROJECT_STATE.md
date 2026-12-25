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
- Contrôle depuis `git archive 93dbdba`, code extrait sur F: dans un dossier neuf, dépendances du même environnement Python isolé. Table sans dépendances via `python -S`, 72 tests passés, puis 48 démonstrations, 1 époque, PPO de 24 + 12 donnes, comparaison à 5 adversaires. Paquet restauré à l’étape 13 dans un nouveau dossier, reprise jusqu’à 16 avec 37 donnes. La série utilisateur n’a pas été modifiée.
- Sauvegarde initiale privée vérifiée sur le PC dans `.local/transferts/depart-origine-690.zip`. Le fichier `last.pt` de cette archive est identique à celui de la série au moment de la livraison. Pour en retrouver une copie indépendante, exécuter `.\RUNPOD.bat restaurer --archive .local/transferts/depart-origine-690.zip --dest runs/origine690` puis `.\JOUER.bat --run runs/origine690`. Ce mode reste local.

## Reprise continue en un double-clic

- `REPRENDRE_EN_CONTINU.bat` transmet `--continu` à `REPRENDRE.bat`. Le lanceur court ajoute toujours 2 048 donnes en RL. Une reprise ne lance jamais deux entraînements simultanés sur la même série.
- Essai Windows sur une copie CPU indépendante de 36 donnes. Après 2 112 donnes supplémentaires, envoi de Ctrl+C dans la console isolée. Fin du lot, message de sauvegarde et relecture de `last.pt` à 2 244 donnes, étape 76. Reprise par le lanceur court pour une donne, 2 245 donnes à l’étape 77.

## Suivi et arrêt graphique

- Les lanceurs d’apprentissage ouvrent le tableau local actualisé toutes les 1,5 seconde. Indicateurs de session, progression contre un bot fixe, gain apparié sur G0, duel direct, évaluations et détails. Le bouton d’arrêt est lié à la session en cours, sur la boucle locale. Confirmation après écriture, puis reprise normale. Sous Windows, l’écoute exclusive évite d’afficher l’ancien serveur sur le même port.
- 75 tests passés. Dans Chrome sur copie CPU, ouverture automatique depuis le lanceur continu avec capture de son URL, arrêt au bouton à 256 donnes et reprise à 257. Autre test du bouton sur serveur séparé à 236 puis 237 donnes. La série personnelle reste indépendante des essais.
- Après entraînement local par le propriétaire, duel romand sans recherche, 300 paires de parties à 1 000, graine 71623008. G85 remporte 491/600 parties face à G0, puis 395/600 face à G27. Écart moyen contre G27 de +95,71 points, intervalle à 95 % [+84,99, +106,42]. Ce résultat porte sur ces versions précises. Les [mesures initiales](RESULTATS.md) décrivent le point de départ.

## Pour continuer

1. Le [guide](README.md) et les [mesures](RESULTATS.md) décrivent les lanceurs et les expériences. Sur le PC d’origine, utiliser directement `JOUER.bat` ou `REPRENDRE.bat`. Après une récupération Git seule, installer et reconstituer une série ou restaurer une sauvegarde personnelle. Les poids et corpus ne font pas partie du dépôt.
2. L’entraînement intensif est réservé à l’utilisateur. Après plusieurs générations, comparer leurs résultats à adversaire fixe puis sur de nouvelles paires, surtout pour le profil ouvert. La supériorité à long terme du PPO reste à établir. Aucun essai contre des joueurs humains.
3. Pour l’imitation humaine, utiliser le journal local volontaire ou des archives dûment autorisées. Aucun entraînement sur les miroirs Swisslos. Le parcours Linux, le transfert SSH et l’arrêt sur pod réel restent à valider lors d’une session expressément décidée par le propriétaire. La partie mobile reste hors périmètre.

## V2 — branche codex/jass-v2
Voir [V2.md](V2.md) pour la reprise, les mesures et les limites.

## 25 décembre 2026 · V2 sur codex/jass-v2

Voir [V2.md](V2.md) pour les huit étapes, les mesures et les commandes. V1 be43c93 archivée localement, série principale intacte à G9394 et champion G9368. Reprise PPO validée dans une copie. Le suivi et le jeu utilisent les lanceurs habituels. Noyau C++ recompilable via COMPILER_V2.bat. Essais face à Stammtisch encore inconclusifs. Les anciens résultats contre G0 restent dans l'historique.

## V2.1 · 25 décembre

Voir la section 9 de V2.md. Ajout des lanceurs PERFECTIONNER_V2, EVALUER_V2 et DEFIER_STAMMTISCH. Validation de l'arrêt depuis le navigateur et de la reprise auxiliaire. 88 tests réussis. Le champion reste G9368 et la série principale reste inchangée. L'expérience d'atout moins performante n'est pas utilisée. Une série indépendante de confirmation contre Stammtisch est lancée sur les indices 1000 à 1383 dans .local/stamm/v21-confirmation-{0,1,2}.jsonl.

## Encodage et transfert V2.1

Validation isolée du noyau étendu dans build/v2-qa. Les essais de transfert portable et les 21 tests ciblant l'apprentissage, l'encodeur et le superviseur simulé passent. Recompiler le dossier principal avec COMPILER_V2.bat après la fin des duels qui utilisent la DLL. La copie de la série dans .local/qa-v2-reprise ne sert qu'aux essais.

## Contrôles de la distillation

Deux candidats issus de G9368 évalués sur 4 096 donnes, essais et résultats dans V2.md §11. Aucun promu. Les empreintes de last.pt, best.pt, gen-009368.pt et mesures.jsonl de runs/principal correspondent à l'archive originale. Partie complète automatisée dans Edge sur F avec sélection du partenaire G9368 par numéro, V2 à 12 tirages et adversaires best.pt, deux donnes, 134 à 220. La table précise la génération et le niveau de recherche.

## Livraison locale V2.1

Bibliothèque build/v2 recompilée. 93 tests, Ruff et contrôles de la table réussis. Résultats et débit mesuré dans V2.md §12. Pas de preuve que la V2 surpasse Stammtisch PIMC fort à 32 tirages. Autres mesures en cours sur F, .local/stamm/v21-comparaison64-*.jsonl sur les mêmes 384 distributions et .local/stamm/v21-net32-0.jsonl sur les 256 premières distributions du test V1 contre net:strong.

## État final · 25 décembre 2026

Les comparaisons précédentes sont terminées. Détail dans V2.md §13. Avec G9368 et l'auxiliaire de 128 lots, 272/512 contre le réseau fort de Stammtisch et 394/768 contre PIMC fort à 64 tirages. L'avantage sur PIMC reste à confirmer. Six bilans locaux visibles dans Évaluations. Vérifications sur le serveur HTTP final dans Edge de 360 à 1 440 pixels et partie à 64 tirages terminée. 93 tests passés et Ruff sans erreur. Aucun entraînement ou duel laissé actif. Série personnelle inchangée. Relancer JOUER.bat ou STATISTIQUES.bat. Pour la prochaine étude, garder ces distributions comme référence et réserver des graines inédites pour valider une nouvelle politique.

## V2.2 · Entraînement conjoint du 25 décembre 2026

REPRENDRE_EN_CONTINU.bat active les deux apprentissages sur les mêmes donnes. Les compteurs et courbes de déduction sont dans Entraînement. Le même bouton sauvegarde et arrête les deux réseaux. Voir V2.md §14 pour le protocole, les résultats et les limites. Tests sur copies dans .local/duo-avec, duo-sans et duo-ui. 95 tests réussis, Ruff et contrôle JavaScript validés. Contrôle d’arrêt dans Edge puis reprise CPU à deux processus après CUDA. Les empreintes de last.pt, best.pt, gen-009368.pt et mesures.jsonl de la série principale sont restées identiques à l’archive. Aucun calcul laissé actif. La prochaine reprise de la série personnelle initialisera la déduction avec les poids V2 disponibles. Pour mesurer le gain en jeu, comparer les auxiliaires à joueur et budget de recherche fixes, puis confirmer sur de nouvelles distributions.
