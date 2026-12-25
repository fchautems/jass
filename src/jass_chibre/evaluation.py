"""Rencontres dupliquées. L'unité statistique est la paire de distributions."""
from __future__ import annotations

import math
import random
from pathlib import Path
from time import perf_counter

import numpy as np

from .arena import Table, play_batch
from .bots import BOT_NAMES
from .network import load_model

# Quantiles bilatéraux 95 % (degrés de liberté 1..30).
_T = (0, 12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201,
      2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069,
      2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def _interval(pairs):
    n = len(pairs)
    if n < 2:
        return None
    sem = float(np.std(pairs, ddof=1) / math.sqrt(n))
    t = _T[n - 1] if n <= 31 else (2.042 if n < 61 else 2.001 if n <= 120 else 1.980)
    mean = float(np.mean(pairs))
    return [mean - t * sem, mean + t * sem]


def summarize(margins):
    values = np.asarray(margins, dtype=np.float64)
    if values.ndim != 2 or values.shape[1] != 2 or not len(values):
        raise ValueError("Chaque distribution doit être jouée dans les deux positions")
    scores = (np.sign(values) + 1) / 2
    p = (float(scores.sum()) + 0.5) / (scores.size + 1)
    bounds = _interval(scores.mean(1))
    return {
        "paires": len(values), "rencontres": values.size, "victoires": int((values > 0).sum()),
        "nuls": int((values == 0).sum()), "taux_victoire": float((values > 0).mean()),
        "score_relatif": float(scores.mean()), "ic_score": [max(0, bounds[0]), min(1, bounds[1])] if bounds else None,
        "ecart": float(values.mean()), "ic_points": _interval(values.mean(1)),
        "elo_relatif": round(400 * math.log10(p / (1-p)), 1),
    }


def evaluate(candidate, rival, options, pairs=100, seed=1234567, device="cpu", batch_size=128, full=False, endgame=0,
             pair_means=None, v2=0, on_progress=None):
    """Chaque camp reçoit les deux lots de mains, à entame et série de tirages identiques."""
    if pairs < 1 or batch_size < 1:
        raise ValueError("Effectifs positifs requis")
    models = {}

    def policy(item, label):
        if isinstance(item, str) and item in BOT_NAMES:
            return item
        models[label] = load_model(Path(item), device) if isinstance(item, (str, Path)) else item
        return label

    a, b = policy(candidate, "candidat"), policy(rival, "reference")
    if v2:
        from .native import library
        if endgame or a != "candidat" or not 1 <= v2 <= 128:
            raise ValueError("La V2 demande un réseau, 1 à 128 tirages et aucune option --fin")
        if library() is None:
            raise RuntimeError("Lancer COMPILER_V2.bat avant la recherche V2")
    if endgame and (a != "candidat" or not 1 <= endgame <= 128):
        raise ValueError("La recherche de fin de donne nécessite un modèle et de 1 à 128 échantillons")
    rng = random.Random(seed)
    margins = np.zeros((pairs, 2), dtype=np.float64)
    seeds = [rng.getrandbits(63) for _ in range(pairs)]
    played = 0
    start = perf_counter()
    for offset in range(0, pairs, batch_size):
        # La série des graines est indépendante du nombre de décisions des agents.
        pending = [(idx, swap, random.Random(seeds[idx]), (0, 0), None)
                   for idx in range(offset, min(pairs, offset + batch_size)) for swap in (0, 1)]
        while pending:
            tables = [Table(options, series.getrandbits(63), (b, a) if swap else (a, b), score, starter)
                      for idx, swap, series, score, starter in pending]
            play_batch(tables, models, device, endgame=endgame, v2=v2)
            played += len(tables)
            following = []
            for table, (idx, swap, series, _, _) in zip(tables, pending, strict=True):
                score, starter, finished = table.finish()
                if full and not finished:
                    following.append((idx, swap, series, score, starter))
                else:
                    margins[idx, swap] = score[swap] - score[1-swap]
            pending = following
        if on_progress is not None:
            on_progress(min(offset + batch_size, pairs), pairs)
    elapsed = max(perf_counter() - start, 1e-9)
    if pair_means is not None:
        pair_means.extend(margins.mean(axis=1))
    return {**summarize(margins), "unite": "partie" if full else "donne", "graine": seed,
            "donnes_jouees": played, "donnes_s": round(played / elapsed, 2)}


def progress(current, baseline):
    """Les deux versions affrontent le même bot sur chaque paire de donnes."""
    if not len(current) or len(current) != len(baseline):
        raise ValueError("Distributions non comparables")
    differences = np.asarray(current) - np.asarray(baseline)
    return {"gain_initial": float(differences.mean()), "ic_gain": _interval(differences)}


class Benchmark:
    """Conserve en mémoire les résultats appariés de G0 pour un seul protocole."""

    def __init__(self, folder, options, pairs, seed, device):
        self.initial = folder / "gen-000000.pt"
        self.options = options
        self.kwargs = dict(options=options, pairs=pairs, seed=seed, device=device)
        self.baseline = []
        self.first = None

    def measure(self, candidate):
        if self.first is None:
            self.first = evaluate(self.initial, "heuristique", **self.kwargs, pair_means=self.baseline)
        if candidate == self.initial:
            current, report = self.baseline, self.first
        else:
            current = []
            report = evaluate(candidate, "heuristique", **self.kwargs, pair_means=current)
        return {**report, **progress(current, self.baseline), "regles": self.options.to_dict(),
                "depart": {"ecart": self.first["ecart"], "taux_victoire": self.first["taux_victoire"],
                           "ic_points": self.first["ic_points"]}}


def can_promote(result):
    ci = result["ic_points"]
    return result["paires"] >= 30 and ci is not None and ci[1] > ci[0] > 0
