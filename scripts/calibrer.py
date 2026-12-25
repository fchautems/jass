"""Calibrage hors série sur des copies mémoire des poids, sans écrire de checkpoint."""

import argparse
import statistics
import time
from tempfile import TemporaryDirectory

import torch

from jass_chibre.arena import rollout
from jass_chibre.checkpoints import Run
from jass_chibre.learning import update
from jass_chibre.network import load_model
from jass_chibre.options import profile
from jass_chibre.series import active


def bench(path, device, n, lot, repeat):
    times = []
    with TemporaryDirectory() as tmp:
        run = Run(tmp, device=device)
        model = load_model(path, run.device)
        run.model = load_model(path, run.device)
        if run.device.type == "cuda":
            torch.cuda.reset_peak_memory_stats()
        for j in range(repeat + 1):
            run.model.load_state_dict(model.state_dict())
            run.new_optimizer(0.0001)
            jobs = [
                dict(
                    seed=i + j * 10000,
                    options=profile("romand"),
                    policies=("apprenant", ("ancien", "heuristique", "apprenant", "apprenant")[i % 4]),
                )
                for i in range(n)
            ]
            start = time.perf_counter()
            arrays, _ = rollout(jobs, run.model, model, run.device, 31 + j)
            update(run, arrays, 3, lot)
            if run.device.type == "cuda":
                torch.cuda.synchronize()
            if j:
                times.append(time.perf_counter() - start)
        peak = torch.cuda.max_memory_allocated() // 1048576 if run.device.type == "cuda" else 0
        return round(n / statistics.median(times), 1), str(run.device), n, lot, peak


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--modele", default=active() / "best.pt")
    p.add_argument("--repetitions", type=int, default=2)
    args = p.parse_args()
    results = []
    for dev in ["cpu", "cuda"] if torch.cuda.is_available() else ["cpu"]:
        for tables, lot in [(192, 1024), (384, 1024), (768, 2048)]:
            try:
                row = bench(args.modele, dev, tables, lot, args.repetitions)
                results.append(row)
                print("donnes/s, périphérique, tables, lot, pic PyTorch Mio", row, flush=True)
            except torch.cuda.OutOfMemoryError:
                print("Mémoire GPU insuffisante", tables, lot)
    speed, dev, n, lot, _ = max(results)
    print(f"Configuration la plus rapide mesurée : --device {dev} --tables {n} --lot {lot}")
