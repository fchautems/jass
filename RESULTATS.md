# Mesures du 24 décembre 2026

Le modèle local a suivi un **entraînement court de validation**. Le gain le plus net vient de la recherche en fin de donne. Il reste à démontrer qu’un entraînement PPO plus long apporte un progrès durable. Les comparaisons ci-dessous opposent des programmes. La place humaine a été pilotée par un script uniquement pour vérifier le fonctionnement de l’interface.

## Parties romandes à 1 000 points

Deux copies du candidat contre deux copies du bot heuristique, sur 120 paires de parties. Même graine 70007 et mêmes séries de distributions de départ. Dans chaque paire, les équipes échangent leurs places. Les parties s’arrêtent indépendamment dès que le seuil est atteint à la fin d’une donne.

| Candidat | Victoires | Taux | Écart final moyen | Intervalle à 95 % de l’écart | Donnes jouées |
|---|---:|---:|---:|---:|---:|
| Réseau actuel et recherche sur 12 répartitions | 142 / 240 | 59,17 % | +48,99 | [+35,13, +62,84] | 2 369 |
| Même réseau seul | 117 / 240 | 48,75 % | −11,20 | [−25,02, +2,62] | 2 362 |

Sur **400 autres paires de donnes**, graine 98273, la recherche apporte +4,65 points par donne contre le même réseau seul, intervalle [+3,47, +5,83]. Contre le bot heuristique, elle obtient +3,34 [+0,99, +5,68]. Cette option est activée à la table et désactivée en entraînement. Pour la mesurer, préciser `--fin 12`.

La recherche ne reçoit que la vue du joueur. Elle répartit les cartes inconnues selon les obligations de jeu déduites des plis et les annonces révélées. Elle tire au plus 12 répartitions compatibles et résout chacune des fins de donne par équipe. Cette approximation suppose un jeu optimal à cartes ouvertes **dans chaque hypothèse**. Les adversaires réels et leur manière de jouer ne sont pas connus. La recherche privilégie les points de la donne et la prime de match.

## Réseau seul par variante

Chaque cellule de victoires est sur 300 donnes pour un adversaire, soit 150 paires, graine 1234567. L’écart et son intervalle concernent le bot heuristique. Les multiplicateurs changent l’échelle des points selon la variante.

| Profil | Face à aléatoire | Face à simple | Face à heuristique | Écart moyen | Intervalle à 95 % |
|---|---:|---:|---:|---:|---:|
| Romand | 237 | 173 | 152 | −0,08 | [−4,34, +4,18] |
| Pique double | 235 | 172 | 151 | −2,50 | [−7,92, +2,91] |
| Tournoi | 246 | 178 | 145 | −2,36 | [−6,26, +1,54] |
| Ouvert | 232 | 172 | 147 | −11,40 | [−21,51, −1,29] |
| Strict | 225 | 179 | 149 | −0,35 | [−3,17, +2,47] |
| Libre | 249 | 178 | 146 | −0,88 | [−4,82, +3,06] |

En romand, l’écart atteint +62,89 contre aléatoire et +17,57 contre simple. Le profil ouvert est le plus fragile face à l’heuristique. Les variantes ont été introduites progressivement, avec moins de pratique pour celles de fin de liste.

## Qu’a appris le modèle ?

- Le bot heuristique a produit 1 024 donnes sur les six profils. La répartition est de 797 donnes d’entraînement, 120 de validation et 107 de test. Sur 28 752 décisions libres, 22 397 servent à entraîner le réseau. Aucune archive Swisslos n’a servi à ajuster ses poids. Les essais d’import humain utilisent des données synthétiques et le format du journal de table. Voir [l’audit des sources](DONNEES.md).
- Six époques d’imitation sur GTX 1070 Ti 8 Go avec PyTorch 2.7.1+cu118 et Python 3.12.10. À la sixième époque, le réseau prédit le choix du bot sur 93,13 % des cartes et 86,59 % des décisions d’atout en validation. La plus faible perte moyenne de validation des deux types de choix est atteinte à la quatrième époque. C’est ce réseau qui initialise le RL.
- Après 2 304 donnes de PPO sur 192 tables, le modèle atteint 690 mises à jour au total. Sur le jeu de test d’imitation, il reproduit 86,42 % des choix de cartes (2 865 exemples) et 86,43 % des choix d’atout ou de chibre (140 exemples). Ce taux mesure l’accord avec le bot.
- Sur 384 paires fixes contre l’heuristique, les générations 0, 1, 2 et 3 ont respectivement −0,66, −1,14, −1,01 et −0,80 point par donne. La sélection automatique conserve la génération 0 dans `best.pt`. Sur une autre série de 1 200 paires, graine 173803, la génération 3 obtient +1,31 [+0,01, +2,60] contre la 0, avec 49,83 % de victoires. Elle obtient −0,94 [−2,39, +0,51] contre l’heuristique. Ces résultats ne suffisent pas à conclure à une amélioration stable.

Les intervalles sont calculés sur les moyennes des deux positions de chaque paire, avec une approximation de Student. Ils portent sur une comparaison donnée, sans correction pour les multiples adversaires. Le score relatif compte les nuls pour moitié et l’Elo applique un léger lissage. Une promotion demande au moins 30 paires et un intervalle de points non dégénéré entièrement positif face au champion. Les tirages de sélection sont distincts du repère fixe. Pour une décision après entraînement intensif, refaire une comparaison indépendante sur des graines inédites.

## Reproduire le protocole

Dans un dossier neuf avec `INSTALLER.bat` exécuté, utiliser les commandes suivantes. Le matériel, les versions et le parallélisme peuvent modifier les arrondis et les trajectoires. Préserver le jeu de test d’imitation pour le bilan final.

```powershell
.\PREPARER_DONNEES.bat --donnes 1024 --sans-local
.\PREENTRAINER.bat --epoques 6
.\ENTRAINER.bat --donnes 1536 --tables 192 --palier 384 --generation 768 --selection 96
.\REPRENDRE.bat --donnes 768
.\EVALUER.bat --device cpu --profils tous --paires 150 --test-imitation
.\EVALUER.bat --device cpu --serie --paires 384
.\EVALUER.bat --device cpu --contre best.pt,heuristique --paires 1200 --seed 173803
.\EVALUER.bat --device cpu --contre last.pt,heuristique --paires 400 --seed 98273 --fin 12
.\EVALUER.bat --device cpu --contre heuristique --parties --paires 120 --seed 70007
.\EVALUER.bat --device cpu --contre heuristique --parties --paires 120 --seed 70007 --fin 12
```

## Tests complémentaires

- **Moteur** — 12 000 donnes simulées sur les six profils. 10 000 donnes supplémentaires avec [jass-kit 2.0.5](https://pypi.org/project/jass-kit/), en dépendance de test facultative isolée. Les 552 différences de masque sur 360 000 poses correspondent au même cas de sous-coupe. Aucun écart de vainqueur ou de points de pli contrôlé. Voir [RULES.md](RULES.md). Ces contrôles utilisent des simulations.
- **Apprentissage** — paramètres avant et après les deux phases, sauvegarde au milieu d’une époque, comparaison CPU à limites de lots identiques, collecte sur deux processus, chargement croisé CPU et CUDA. Une copie de la série principale a repris après transfert aux étapes 693, 696 puis 699. Le paquet a été restauré dans un dossier neuf.
- **Interface** — les neuf lanceurs Windows ont été exercés. Chrome sans fenêtre a joué une partie complète avec les modèles, le choix de chibrer et le journal de test, puis vérifié la relance en mode strict et les courbes. Avec la recherche, 90 cartes à la place humaine en dix donnes et score final 1 048 à 842. Pour reproduire ce test optionnel avec Playwright Python installé, définir `PYTHONPATH` sur `src` puis lancer `python scripts/test_navigateur.py --chrome "chemin\vers\chrome.exe"` après les deux phases d’apprentissage.
- **Limites** — aucune location. Transfert et récupération contrôlés localement, supervision et erreurs testées avec des substituts. Ni distribution Linux distante ni arrêt réel d’un pod vérifiés. Aucun résultat contre des humains et aucun entraînement intensif.
