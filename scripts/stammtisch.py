"""Duel local sur la version WebAssembly publiée de Stammtisch, en donnes dupliquées."""

import argparse
import json
import random
import subprocess
import time
from dataclasses import replace
from pathlib import Path

from jass_chibre.actions import CARDS, apply_action, legal_actions
from jass_chibre.engine import DealState
from jass_chibre.evaluation import summarize
from jass_chibre.network import NeuralPlayer
from jass_chibre.options import profile
from jass_chibre.search import choose, library
from jass_chibre.teacher import attach


def duel(args):
    ai = NeuralPlayer(args.modele)
    if args.aux:
        attach(ai.model, args.aux)
    if args.tirages and not library():
        raise RuntimeError("Compiler d’abord le moteur C++")
    proc = subprocess.Popen(
        ["node", str(Path(__file__).with_suffix(".cjs").resolve())],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        cwd=args.dossier,
    )

    def send(*values):
        proc.stdin.write(json.dumps(values) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("Stammtisch indisponible")
        return json.loads(line)

    def play(seed, t):
        seat, legal, _, _, hands, _, _ = send("start", seed, t)
        # Seul l'arbitre voit les mains des quatre joueurs.
        d = DealState(
            {s: [CARDS[i] for i in h] for s, h in enumerate(hands)},
            seat,
            chooser=seat,
            options=replace(profile("tournoi"), match_bonus=100),
        )
        initial = (hands, seat)
        elapsed = [0.0, 0.0]
        for _ in range(38):
            view = d.view_for(d.actor, (0, 0))
            if d.actor != seat or sorted(legal_actions(view)) != sorted(legal):
                raise ValueError(f"Désaccord de règles sur {seed}")
            ours = seat % 2 == t
            start = time.perf_counter()
            if ours:
                act = choose(view, ai, args.tirages, 1) if args.tirages else ai(view)
                row = send("play", act)
            else:
                row = send("bot", args.adversaire)
                act = row[2]
            elapsed[0 if ours else 1] += time.perf_counter() - start
            apply_action(d, act)
            seat, legal, _, scores, _, _, played = row
            if scores is not None:
                if not d.finished or played != 36 or list(scores) != [d.deal_points_by_team[i] for i in range(2)]:
                    raise ValueError(f"Désaccord de score sur {seed}")
                return scores[t] - scores[1 - t], initial, elapsed
        raise RuntimeError("Donne inachevée")

    results = []
    try:
        with args.sortie.open("x", encoding="utf8") as f:
            for i in range(args.debut, args.debut + args.paires):
                seed = random.Random(args.graine + i).getrandbits(32)
                a, h, x = play(seed, 0)
                b, g, y = play(seed, 1)
                if h != g:
                    raise RuntimeError("Donnes divergentes")
                results.append([a, b])
                print(
                    json.dumps(
                        dict(
                            i=i,
                            seed=seed,
                            ecarts=[a, b],
                            nous=x[0] + y[0],
                            stamm=x[1] + y[1],
                            adversaire=args.adversaire,
                            modele=str(args.modele),
                            aux=str(args.aux),
                            tirages=args.tirages,
                        )
                    ),
                    file=f,
                    flush=True,
                )
        print(summarize(results))
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--modele", type=Path, required=True)
    p.add_argument("--aux", type=Path)
    p.add_argument("--dossier", type=Path, default=Path(".local/stamm"))
    p.add_argument(
        "--adversaire",
        choices=["net", "net:strong", "heuristic", "pimc", "pimc:roll=strong"],
        default="pimc:roll=strong",
    )
    p.add_argument("--graine", type=int, default=813981000)
    p.add_argument("--debut", type=int, default=0)
    p.add_argument("--paires", type=int, default=32)
    p.add_argument("--tirages", type=int, default=16)
    p.add_argument("--sortie", type=Path, required=True)
    args = p.parse_args()
    if args.paires < 1 or not 0 <= args.tirages <= 128:
        p.error("Effectifs invalides")
    duel(args)
