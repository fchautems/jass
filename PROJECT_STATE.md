# Reprise du Jass romand

Branche `codex/ia-chibre-romand` issue de `10123c5` (main synchronisée), 24 décembre 2026.

## Audit initial

- Moteur Python, bots, serveur web et deux lanceurs préservés. Aucun état de projet antérieur. Les 22 tests passent sur la base. Deux assertions valident à tort le cumul de sous-suites.
- Décisions du dépôt à conserver dans le profil romand (commits `4368563`, `c004bd3`, `6eb8a9b`, `3a432d1`) — sens antihoraire, points de plis séparés, coupe même si on a la couleur, match et sortie en fin de donne.
- Windows, Python 3.12.10, GTX 1070 Ti 8 Go, pilote 560.94. Le Python global a PyTorch CPU. Environnement de travail isolé sous `.venv`. Le lanceur `py` ne trouve pas Python sur cette machine.
- Vérification des miroirs HSLU et des projets de référence en cours. Aucune autorisation explicite repérée pour entraîner sur les archives Swisslos. Ni données ni poids ni secrets dans Git. Aucune prise de contact ni dépense.

## Prochaines étapes

1. Moteur configurable, règles sourcées, test de 10 000 donnes.
2. Vue publique, politiques, préparation contrôlée, imitation et apprentissage par équipe.
3. Reprise, évaluation appariée, interface, suivi, lanceurs et transfert RunPod.
4. Vérification finale des parcours et limites. L’entraînement intensif revient à l’utilisateur.
