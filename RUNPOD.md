# Passer du PC à un pod et revenir

**Aucune location automatique.** Le double-clic sur `RUNPOD.bat` fait un diagnostic local. Les exemples ci-dessous partent du dossier du projet dans PowerShell. Ils supposent que le propriétaire du compte a décidé d’utiliser un pod dédié, déjà créé et démarré. Ne jamais saisir de clé d’API dans ce dépôt, un argument de commande, un journal ou le chat.

## 1. Avant de louer

1. Terminer le lot en cours avec **Sauvegarder et arrêter**. Arrêter également le perfectionnement auxiliaire s’il tourne. Vérifier la présence de `last.pt` dans la série active (`runs/principal` par défaut, puis le dossier désigné dans `runs/actif.json` le cas échéant). Lors d’une imitation interrompue le corpus actif exact est aussi nécessaire.
2. Vérifier le coût, le stockage et la durée maximale dans la console. Prévoir une limite d’arrêt chez le fournisseur, indépendante du script. Le temps de création, d’attente et d’envoi consomme déjà du budget.
3. Simuler l’enveloppe locale. Les valeurs sont des **exemples**, sans valeur de tarif. Remplacer le prix horaire en USD et le budget réellement restant.

```powershell
.\RUNPOD.bat plan --prix 0.80 --budget 0.40 --secondes 2700
```

Ici le superviseur prévoit 1 800 secondes au maximum à partir de son démarrage, dont 90 secondes réservées à la fin du calcul, au contrôle et à l’arrêt. Le plafond est le minimum de la durée demandée et de la partie entière de 3 600 × budget restant / tarif horaire. Un prix nul ou une enveloppe insuffisante empêchent le lancement.

Ce mécanisme est **une estimation locale**, pas un plafond de facturation. Il ne mesure ni les coûts avant le lancement du superviseur, ni les variations tarifaires, ni le volume après arrêt. Si le processus disparaît, si le réseau ou l’autorisation échoue, vérifier et arrêter le pod dans la [console RunPod](https://console.runpod.io/pods). L’arrêt libère le GPU, le volume peut rester payant. La suppression définitive est volontairement exclue. Voir [gestion des pods](https://docs.runpod.io/pods/manage-pods) et [stockage](https://docs.runpod.io/pods/storage/types).

## 2. Environnement Linux conseillé

- Pod **arrêtable** avec un GPU NVIDIA récent et plusieurs cœurs CPU. Choisir un modèle officiel PyTorch, Python 3.11 ou 3.12, PyTorch 2.6 ou plus récent, NumPy, un pilote compatible et des noyaux adaptés au GPU loué. Vérifier les [versions PyTorch](https://pytorch.org/get-started/previous-versions/). Garder la pile CUDA de l’image Linux. La distribution Windows pour Pascal n’est pas transférée.
- Volume persistant monté dans `/workspace`. Prévoir une place suffisante pour l’archive, sa décompression, les générations, le retour et éventuellement les blocs d’imitation. Préférer un **volume disk** sur un pod dont l’arrêt est disponible. Ce flux ne supprime aucun pod. Le disque temporaire du conteneur peut disparaître à l’arrêt.
- Accès [SSH complet sur TCP avec SCP](https://docs.runpod.io/pods/configuration/use-ssh), identité de serveur vérifiée au préalable, clé privée conservée hors dépôt. Le proxy SSH basique sans SCP ne convient pas. Les scripts exigent un hôte déjà reconnu par OpenSSH. Ne jamais désactiver cette vérification pour résoudre une erreur d’accès.
- La session SSH doit exposer `RUNPOD_POD_ID` et le mécanisme d’arrêt propre au pod, via la [clé de portée pod](https://docs.runpod.io/pods/templates/environment-variables) ou [runpodctl](https://docs.runpod.io/runpodctl/overview). Aucun secret personnel n’est recopié depuis le PC. Vérifier l’accès dans le terminal du pod avant de lancer le calcul.

## 3. Transférer et superviser

Recopier l’IP publique, le port TCP de SSH, l’identifiant du pod et le chemin de **sa propre clé SSH** depuis la connexion vérifiée. Le nom de session désigne un dossier distant neuf. Ces exemples utilisent une adresse réservée à la documentation.

```powershell
$cible = @('--hote','192.0.2.1','--port','22001','--pod','IDENTIFIANT','--session','essai01','--cle','F:\Cles\runpod')
.\RUNPOD.bat deployer @cible
.\RUNPOD.bat lancer @cible --prix 0.80 --budget 0.40 --secondes 1800 --workers 4 --suivre
```

- `deployer` prépare une archive locale, envoie le code et les sauvegardes par SCP, vérifie le SHA-256 à distance, décompresse et contrôle la disponibilité de CUDA. Aucun environnement Windows, aucune archive humaine, aucun journal de partie ni fichier de clés. La liste positive inclut les mesures agrégées. Ajouter `--avec-corpus` uniquement pour une imitation en cours et si le traitement distant des **blocs transformés** est autorisé. Par défaut ces blocs sont exclus. S’il y a une erreur avant `lancer`, le pod est encore actif, sans notre superviseur.
- `lancer` exécute le superviseur dans `/workspace/jass-essai01`. La reprise garde le modèle, les paramètres de la phase, l’optimiseur et les scores. En imitation, elle termine les époques prévues puis s’arrête. En RL, elle s’entraîne pendant la durée disponible. Sur GPU récent, essayer 4 processus de simulation, puis mesurer le débit. Avec plusieurs processus, la simulation et l’inférence des trajectoires s’effectuent sur CPU, les gradients sur CUDA. Avec un seul processus, inférence groupée et gradients utilisent le GPU.
- Le superviseur reste sur le pod après déconnexion du PC. Les sauvegardes sont demandées toutes les 20 s entre lots. À l’échéance, le superviseur peut interrompre un lot anormalement long. Le dernier état complet reste disponible. Un fil de surveillance demande l’arrêt avant la fin de l’enveloppe, y compris si le traitement bloque. Tous les chemins normaux et les erreurs de calcul passent par une demande d’arrêt du seul identifiant vérifié. Contrôler la console après chaque essai.
- `--suivre` laisse le PC récupérer le résultat pendant une fenêtre allant jusqu’à 45 s avant l’arrêt. Sans cette option, ou si le transfert est trop lent, le paquet `retour.zip` reste sur le volume. Si le pod est arrêté, un nouvel accès au volume peut nécessiter un redémarrage **facturable**, que le script ne lance jamais. Le fichier `travail.log` reste sur le volume pour diagnostic.

## 4. Récupérer, vérifier et jouer

```powershell
.\RUNPOD.bat etat @cible
.\RUNPOD.bat recuperer @cible
.\REPRENDRE.bat --run runs/retour-essai01 --donnes 512
.\JOUER.bat --run runs/retour-essai01
```

Les deux premières commandes demandent une connexion à un pod actif et sont inutiles après un retour automatique réussi. La récupération vérifie les empreintes puis le chargement du réseau sur CPU. Elle refuse de remplacer un dossier existant. La distribution de PyTorch et le nombre de processus peuvent modifier les arrondis et les trajectoires futures. Aucun compteur ni état d’optimiseur n’est remis à zéro au transfert.

Pour une **sauvegarde locale** réversible sans réseau, utiliser des noms neufs.

```powershell
.\RUNPOD.bat paquet --session copie01
.\RUNPOD.bat restaurer --archive .local/transferts/depart-copie01.zip --dest runs/copie01
```

Testé sur PC avec une vraie sauvegarde et une reprise CPU. La supervision, la demande d’arrêt et les erreurs réseau sont testées avec des substituts locaux. Aucun test sur une machine RunPod réelle ni sur une image Linux n’est revendiqué.

## V2

Le paquet inclut les sources C++ et les états auxiliaires enregistrés dans la série, sous `v2/gen-XXXXXX`. Les fichiers d’essai dans `.local` restent sur le PC. Si le temps disponible pour l’apprentissage atteint 120 secondes après la réserve, le superviseur essaie de compiler le noyau sur le pod avec CMake et un compilateur C++20 déjà installés. Il contrôle ensuite l’encodage sur 48 donnes. La limite de préparation de 45 secondes est déduite du temps disponible. Sans outils ou si la validation échoue, l’apprentissage emploie l’encodeur Python. Ce parcours a été vérifié par simulation du superviseur et par extraction locale du paquet. Aucun pod réel n’a été lancé.
