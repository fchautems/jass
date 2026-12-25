"""Commandes communes à Windows et Linux. Le jeu simple ne dépend pas de PyTorch."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

from .bots import BOT_NAMES
from .options import PROFILES, profile
from .series import activate, active, next_folder


def parser():
    p = argparse.ArgumentParser(description="Chibre romand — table, apprentissage et comparaisons")
    commands = p.add_subparsers(dest="command", required=True, title="commandes")
    prepare = commands.add_parser("preparer", help="Construire les blocs d’imitation")
    prepare.add_argument("--donnees", type=Path, default=Path("donnees"))
    prepare.add_argument("--humains", type=Path, help="Dossier d’archives dont l’usage est autorisé")
    prepare.add_argument("--local", type=Path, help="Donnes terminées enregistrées par la table")
    prepare.add_argument("--sans-local", action="store_true")
    prepare.add_argument("--stats-independantes", type=Path)
    prepare.add_argument("--minimum", type=int, default=500)
    prepare.add_argument("--top", type=float, default=0.1)
    prepare.add_argument("--donnes", type=int, help="Nombre de démonstrations heuristiques")
    prepare.add_argument("--bloc", type=int, default=4096)
    prepare.add_argument("--seed", type=int, default=2026)
    prepare.add_argument("--profils", default="tous")
    fetch = commands.add_parser("telecharger", help="Récupération avec autorisation documentée")
    fetch.add_argument("--autorisation", type=Path, required=True)
    fetch.add_argument("--dossier", type=Path, default=Path("donnees/sources"))
    for name, helptext in (("preentrainer", "Imiter les décisions préparées"),
                           ("entrainer", "Apprendre en jouant par équipes"),
                           ("reprendre", "Continuer le dernier état complet"),
                           ("evaluer", "Comparer les joueurs sur des distributions dupliquées"),
                           ("diagnostic", "Tester le calcul sur cette machine")):
        c = commands.add_parser(name, help=helptext)
        c.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
        c.add_argument("--threads", type=int, default=2, help="Fils de calcul PyTorch")
        c.add_argument("--run", type=Path, help="Dossier de la série (par défaut la série active)")
        c.add_argument("--seed", type=int, default=1234567 if name == "evaluer" else 42)
        if name == "diagnostic":
            continue
        if name in ("preentrainer", "reprendre", "evaluer"):
            c.add_argument("--donnees", type=Path, default=Path("donnees"))
        if name == "evaluer":
            c.add_argument("--modele", default="auto")
            c.add_argument("--contre", default="auto", help="Bots ou fichiers .pt séparés par des virgules")
            c.add_argument("--profils", default="romand")
            c.add_argument("--paires", type=int, default=100)
            c.add_argument("--serie", action="store_true", help="Comparer toutes les générations à un bot fixe")
            c.add_argument("--fin", type=int, default=0, help="Répartitions à étudier dans les trois derniers plis")
            c.add_argument("--v2", type=int, default=0, help="Recherche V2 du candidat, 1 à 128 tirages")
            c.add_argument("--parties", action="store_true", help="Jouer jusqu’à la cible")
            c.add_argument("--test-imitation", action="store_true", help="Ouvrir le jeu de test final")
            continue
        c.add_argument("--secondes", type=float, help="Arrêt propre à la fin du lot")
        c.add_argument("--sans-navigateur", action="store_true", help="Ne pas ouvrir le suivi graphique")
        c.add_argument("--sauvegarde", type=float, default=30, help="Intervalle en secondes")
        c.add_argument("--lr", type=float, help="Taux initial de la phase")
        if name != "reprendre":
            c.add_argument("--depuis", type=Path, help="Importer les poids pour une nouvelle série")
        if name == "preentrainer":
            c.add_argument("--epoques", type=int, default=4)
            c.add_argument("--lot", type=int, default=256)
        else:
            c.add_argument("--donnes", type=int, help="Donnes supplémentaires")
            c.add_argument("--parties", type=int, help="Parties supplémentaires terminées")
            c.add_argument("--continu", action="store_true", help="Jusqu’à Ctrl+C")
            mode = c.add_mutually_exclusive_group()
            mode.add_argument("--avec-deduction", dest="deduction", action="store_true", default=None,
                              help="Apprendre aussi à localiser les cartes (automatique en continu)")
            mode.add_argument("--sans-deduction", dest="deduction", action="store_false", default=None,
                              help="Entraîner uniquement le joueur et conserver la déduction")
            c.add_argument("--workers", type=int, help="Processus de simulation")
            c.add_argument("--tables", type=int, help="Tables par collecte")
            c.add_argument("--lot", type=int)
            c.add_argument("--passes", type=int)
            c.add_argument("--palier", type=int)
            c.add_argument("--generation", type=int)
            c.add_argument("--selection", type=int, help="Paires pour promouvoir une génération")
            c.add_argument("--profils")
    for name in ("jouer", "statistiques"):
        c = commands.add_parser(name, help="Ouvrir la table" if name == "jouer" else "Voir les mesures locales")
        c.add_argument("--port", type=int, default=8000 if name == "jouer" else 8001)
        if name == "statistiques":
            c.add_argument("--automatique", action="store_true", help=argparse.SUPPRESS)
        c.add_argument("--sans-navigateur", action="store_true")
        c.add_argument("--run", type=Path)
    return p


def profiles(arg):
    if arg == "tous":
        return PROFILES.copy()
    items = [name.strip() for name in arg.split(",") if name.strip()]
    if not items:
        raise ValueError("Liste vide de profils")
    return {name: profile(name) for name in items}


def _prepare(a):
    from .dataset import prepare
    local = a.local or a.donnees / "table.jsonl"
    if a.sans_local or (not a.local and not local.exists()):
        local = None
    count = a.donnes if a.donnes is not None else (0 if a.humains else 1024)
    print(f"Préparation de {count} démonstrations du bot. Journal local {local or 'désactivé'}.", flush=True)
    dest, manifest = prepare(a.donnees, count=count, seed=a.seed, variants=profiles(a.profils), human_dir=a.humains,
                             local=local, minimum=a.minimum, top=a.top, independent_stats=a.stats_independantes,
                             shard_size=a.bloc)
    print("Corpus prêt dans", dest.resolve())
    print(json.dumps({k: manifest[k] for k in ("sources", "decisions", "controle")}, ensure_ascii=False, indent=2))


def _train(a, automatic):
    from .checkpoints import Run, Stop, writer
    from .imitation import pretrain
    from .learning import learn
    from .network import read_state
    if a.sauvegarde < 0 or not math.isfinite(a.sauvegarde):
        raise ValueError("Intervalle invalide")
    if a.secondes is not None and not math.isfinite(a.secondes):
        raise ValueError("Durée invalide")
    if a.command == "reprendre" and not (a.run / "last.pt").is_file():
        raise ValueError("Aucune sauvegarde. Lancer d’abord PREENTRAINER ou ENTRAINER.")
    origin = getattr(a, "depuis", None)
    fork = False
    if a.command == "preentrainer" and automatic and (a.run / "last.pt").exists():
        from .dataset import current_dataset
        previous = read_state(a.run / "last.pt")["training"]
        if not (a.donnees / "actif.json").exists():
            raise ValueError("Lancer PREPARER_DONNEES pour constituer le corpus.")
        if previous["phase"] == "rl" or previous.get("dataset") != current_dataset(a.donnees)[1]["id"]:
            origin = origin or a.run / "last.pt"
    if origin:
        if automatic:
            a.run = next_folder()
            fork = True
        if (a.run / "last.pt").exists():
            raise ValueError("Pour importer des poids, choisir un dossier --run neuf")
        print("Nouvelle série à partir de", origin, "sans modifier la précédente.")
    base = read_state(origin) if origin else None
    with writer(a.run), Stop(a.secondes) as stop:
        run = Run(a.run, device=a.device, seed=a.seed, threads=a.threads, hidden=base["hidden"] if base else 96)
        if base:
            run.model.load_state_dict(base["model"])
            run.meta["origine"] = origin.name
        print("Entraînement sur", run.device, "dans", a.run.resolve(), flush=True)
        if os.environ.get("JASS_SUIVI") == "1" and not a.sans_navigateur:
            from .dashboard import follow
            run.visual = True
            print("Suivi graphique ouvert automatiquement. Pour arrêter, utilisez « Sauvegarder et arrêter » "
                  "dans le navigateur ou Ctrl+C ici.", flush=True)
            follow(a.run)
        if a.command == "preentrainer" or (a.command == "reprendre" and run.meta["phase"] == "imitation"):
            if not (a.donnees / "actif.json").exists():
                raise ValueError("Corpus absent. Lancer PREPARER_DONNEES.")
            epoch = run.meta["epoch"]
            target = run.meta.get("target", epoch)
            stop.watch(run, "epoch", epoch, target-epoch if target > epoch else getattr(a, "epoques", 4))
            pretrain(run, a.donnees, stop, epochs=getattr(a, "epoques", 4), batch=256 if a.lot is None else a.lot,
                     lr=a.lr if a.lr is not None else (0.0003 if base else 0.002),
                     save_every=a.sauvegarde, resume=a.command == "reprendre")
        else:
            if a.continu and any(v is not None for v in (a.secondes, a.donnes, a.parties)):
                raise ValueError("Choisir un entraînement continu ou une limite")
            count = a.donnes
            if count is None and a.parties is None and a.secondes is None and not a.continu:
                count = 2048
            cfg = run.meta.get("config", {})
            overrides = {"parallel": a.tables, "minibatch": a.lot, "epochs": a.passes,
                         "stage": a.palier, "gate": a.selection, "workers": a.workers}
            if run.meta["phase"] == "rl":
                if a.profils and {k: v.to_dict() for k, v in profiles(a.profils).items()} != cfg["profiles"]:
                    raise ValueError("Pour changer les profils, créer une série avec --depuis et un --run neuf.")
                if a.generation is not None and a.generation != cfg["generation"]:
                    cfg["generation"] = a.generation
                    run.meta["next_generation"] = run.meta["deals"] + a.generation
                if a.lr is not None:
                    if not math.isfinite(a.lr) or a.lr <= 0:
                        raise ValueError("Taux invalide")
                    for group in run.optim.param_groups:
                        group["lr"] = a.lr
                cfg.update({k: v for k, v in overrides.items() if v is not None})
                print("Reprise des profils", ", ".join(cfg["profiles"]), f"sur {cfg['parallel']} tables", flush=True)
            else:
                cfg = {"parallel": 192 if run.device.type == "cuda" else 96, "minibatch": 1024,
                       "epochs": 3, "stage": 2048, "gate": 64, "workers": 1,
                       "generation": 2048 if a.generation is None else a.generation}
                cfg.update({k: v for k, v in overrides.items() if v is not None})
            if count is not None:
                stop.watch(run, "deals", run.meta["deals"], count)
            elif a.parties is not None:
                stop.watch(run, "games", run.meta.get("games", 0), a.parties)
            elif a.secondes is not None:
                stop.watch(run, "time", 0, a.secondes)
            else:
                stop.watch(run, "continuous", run.meta["deals"], None, interval=cfg["generation"],
                           upcoming=run.meta.get("next_generation", cfg["generation"]))
            learn(run, stop, profiles=profiles(a.profils or "tous"), deals=count, games=a.parties,
                  deduction=True if a.continu and a.deduction is None else a.deduction,
                  workers=cfg.get("workers", 1), parallel=cfg["parallel"], minibatch=cfg["minibatch"],
                  epochs=cfg["epochs"], lr=a.lr if a.lr is not None else 0.0003, stage=cfg["stage"],
                  generation=cfg["generation"], gate=cfg["gate"], save_every=a.sauvegarde)
        if fork:
            activate(a.run)
            print("Les prochains double-clics utiliseront cette série.")
        print(f"État complet enregistré à l’étape {run.meta['step']} dans {run.path.resolve()}")


def _resolve(name, run):
    if name in BOT_NAMES:
        return name
    path = Path(name)
    if not path.is_file():
        path = run / path
    if not path.is_file() or path.suffix != ".pt":
        raise ValueError(f"Modèle introuvable {name}")
    return path


def _evaluate(a):
    from .checkpoints import log_event
    from .dataset import current_dataset
    from .evaluation import Benchmark, evaluate
    from .imitation import accuracy
    from .network import configure, load_model, read_state
    device = configure(a.device, a.threads, a.seed)
    if a.serie:
        from .learning import BENCHMARK_SEED
        if a.fin or a.v2 or a.parties or a.test_imitation or a.contre != "auto" or a.modele != "auto":
            raise ValueError("La série compare les générations seules à l’heuristique sur des donnes fixes")
        generations = sorted(a.run.glob("gen-*.pt"))
        if not generations:
            raise ValueError("Aucune génération RL à comparer")
        for key, opts in profiles(a.profils).items():
            benchmark = Benchmark(a.run, opts, a.paires, BENCHMARK_SEED, device)
            for filename in generations:
                state = read_state(filename)
                stats = benchmark.measure(filename)
                log_event(a.run, {"type": "repere", "modele": filename.name, "contre": "heuristique",
                                   "generation": state["generation"], "donnes": state["deals"],
                                   "profil": key, **stats})
                print(f"{key} · {filename.name} · {stats['ecart']:+.2f} points · "
                      f"{stats['taux_victoire']:.1%} de victoires", flush=True)
        return
    name = a.modele if a.modele != "auto" else ("last.pt" if (a.run / "last.pt").exists() else "heuristique")
    if a.v2 and a.modele == "auto":
        name = "best.pt"
    item = _resolve(name, a.run)
    candidate = load_model(item, device) if isinstance(item, Path) else item
    aux = None
    if a.v2:
        from .teacher import attach, auxiliary_path
        if not isinstance(item, Path):
            raise ValueError("Un réseau est requis pour évaluer la V2")
        aux = auxiliary_path(item.parent, candidate.snapshot["generation"])
        if aux:
            attach(candidate, aux)
        print(f"V2 · {a.v2} tirages · auxiliaire {aux or 'désactivé'}", flush=True)
    if a.test_imitation:
        if not isinstance(item, Path):
            raise ValueError("Un réseau est requis pour tester l’imitation")
        data = current_dataset(a.donnees)
        state = read_state(item)
        if state.get("training", {}).get("dataset", state.get("dataset")) != data[1]["id"]:
            raise ValueError("Le corpus de test ne correspond pas à l’entraînement")
        report = accuracy(candidate, data, "test", device)
        print(log_event(a.run, dict(type="test", modele=name, resultats=report, corpus=data[1]["id"])))
    rivals = [r.strip() for r in a.contre.split(",")]
    if a.contre == "auto" and a.v2:
        rivals = [name]
    elif a.contre == "auto":
        rivals = ["aleatoire", "simple", "heuristique"]
        historic = sorted(a.run.glob("gen-*.pt"))
        if historic:
            rivals.append(historic[0].name)
        if len(historic) > 2:
            rivals.append(historic[-2].name)
        rivals = [r for r in rivals if r != name]
    for key, opts in profiles(a.profils).items():
        for label in rivals:
            opponent = candidate if a.v2 and name == label else _resolve(label, a.run)
            def progress(done, total, key=key, label=label):
                print(f"{key} contre {label} · {done} / {total} paires terminées", flush=True)
            result = evaluate(candidate, opponent, opts, a.paires, a.seed, device, full=a.parties, endgame=a.fin,
                              v2=a.v2, batch_size=2 if a.v2 else 128, on_progress=progress if a.v2 else None)
            display = f"{name} + fin {a.fin}" if a.fin else name
            if a.v2:
                gen = candidate.snapshot.get("generation")
                display = f"{'G'+str(gen) if gen is not None else name} · V2 · {a.v2} tirages"
                result.update(v2=a.v2, possession=aux is not None, reseau=name)
                if name == label:
                    label = f"G{gen} · réseau seul" if gen is not None else name
            log_event(a.run, {"type": "evaluation", "profil": key, "modele": display, "contre": label,
                              **getattr(candidate, "snapshot", {}),
                              "regles": opts.to_dict(), **result})
            ci = result["ic_points"]
            uncertainty = f"IC 95 % [{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else "IC non estimable"
            print(f"{key} | {display} contre {label} | {a.paires} paires de {result['unite']}s | "
                  f"{result['taux_victoire']:.1%} gagnées | {result['ecart']:+.2f} points | {uncertainty} | "
                  f"Elo relatif {result['elo_relatif']:+.1f}", flush=True)


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        automatic = getattr(a, "run", None) is None
        if hasattr(a, "run") and automatic:
            a.run = active()
        if a.command == "jouer":
            from .webapp import run
            run(port=a.port, browser=not a.sans_navigateur, folder=a.run)
        elif a.command == "statistiques":
            from .dashboard import serve
            serve(a.run, port=a.port, browser=not a.sans_navigateur, automatic=a.automatique)
        elif a.command == "preparer":
            _prepare(a)
        elif a.command == "telecharger":
            from .sources import acquire
            acquire(a.autorisation, a.dossier)
        elif a.command == "evaluer":
            _evaluate(a)
        elif a.command == "diagnostic":
            import torch

            from .network import configure
            device = configure(a.device, a.threads, a.seed)
            print("Python", sys.version.split()[0], "PyTorch", torch.__version__, "calcul", device)
            if device.type == "cuda":
                print(torch.cuda.get_device_name(), "CUDA", torch.version.cuda, "calcul et gradient validés")
        else:
            _train(a, automatic)
    except (OSError, ValueError, RuntimeError, ImportError, TypeError, KeyError) as exc:
        print(f"Erreur — {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Arrêt demandé.")
    return 0
