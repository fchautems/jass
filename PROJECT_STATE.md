# Reprise du Jass romand

Branche `codex/ia-chibre-romand` issue de `10123c5` (main synchronisée), 24 décembre 2026.

## Audit initial

- Moteur Python, bots, serveur web et deux lanceurs préservés. Aucun état de projet antérieur. Les 22 tests passent sur la base. Deux assertions valident à tort le cumul de sous-suites.
- Décisions du dépôt à conserver dans le profil romand (commits `4368563`, `c004bd3`, `6eb8a9b`, `3a432d1`) — sens antihoraire, points de plis séparés, coupe même si on a la couleur, match et sortie en fin de donne.
- Windows, Python 3.12.10, GTX 1070 Ti 8 Go, pilote 560.94. Le Python global a PyTorch CPU. Environnement de travail isolé sous `.venv`. Le lanceur `py` ne trouve pas Python sur cette machine.
- Vérification des miroirs HSLU et des projets de référence en cours. Aucune autorisation explicite repérée pour entraîner sur les archives Swisslos. Ni données ni poids ni secrets dans Git. Aucune prise de contact ni dépense.

## Moteur validé

- Six profils et variantes JSON dans `options.py`. Barème, exceptions et divergences dans [RULES.md](RULES.md). Une suite de cinq donne exactement 100. Vue publique enrichie de l’historique des cartes visibles et des règles. Identifiants compatibles HSLU dans `actions.py`.
- 43 tests passés. `python -m jass_chibre.validation --donnes 12000` avec `PYTHONPATH=src`, graine 42. 2 000 donnes par profil, 432 000 poses, 4 991 chibres, invariants vérifiés.
- Contrôle supplémentaire avec `scripts/compare_jass_kit.py --donnes 10000` et jass-kit 2.0.5 dans le chemin Python de test. 360 000 décisions et calculs de fin de pli. 552 divergences de masque, toutes de la catégorie décrite dans RULES. Aucun écart sur les vainqueurs et les points contrôlés. Le paquet GPL n’est ni copié ni requis par le jeu.

## Données et représentation

- [DONNEES.md](DONNEES.md) décrit l’audit des références, les réserves d’utilisation et le format. Aucune archive humaine enregistrée ni exploitée en apprentissage. Import et contrôle d’intégrité testés sur fixtures synthétiques aux formats JSON gzip, CSV et statistiques, accès réseau simulé pour le test de récupération.
- PyTorch 2.7.1+cu118 sur F: reconnaît la GTX 1070 Ti et passe un calcul avant et arrière, ainsi qu’une première inférence du réseau de 79 023 paramètres. 50 tests passés, dont interchangeabilité des mains cachées, permutation des couleurs, masquage et rechargement.
- Démonstrations heuristiques, données autorisées et journal des coups locaux partagent la même chaîne. Pour cette étape intermédiaire, les modules sont appelables par Python et les commandes de la documentation arrivent avec les lanceurs.

## Prochaines étapes

2. Imitation et apprentissage par équipe.
3. Reprise, évaluation appariée, interface, suivi, lanceurs et transfert RunPod.
4. Vérification finale des parcours et limites. L’entraînement intensif revient à l’utilisateur.
