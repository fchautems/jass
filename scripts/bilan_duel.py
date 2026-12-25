"""Résumé de fichiers de duels indépendants, en conservant l'appariement."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from jass_chibre.evaluation import _interval, summarize


def _read(paths):
    rows = []
    for path in paths:
        rows.extend(json.loads(line) for line in path.read_text(encoding="utf8").splitlines())
    configurations = {(r["adversaire"], r["modele"], r["aux"], r["tirages"], r.get("version", "V2.0")) for r in rows}
    ids = {tuple(r.get("identite", [])) for r in rows}
    if len(configurations) != 1 or len(ids) != 1 or len({r["seed"] for r in rows}) != len(rows):
        raise ValueError("Doublon, fichiers vides ou configurations différentes")
    fields = ("adversaire", "modele", "aux", "tirages", "version")
    return rows, dict(zip(fields, next(iter(configurations)), strict=True))


def paired(rows, reference):
    """L'unité est la graine, avec les deux positions conservées dans chaque expérience."""
    base, config = _read(reference)
    by_seed = {r["seed"]: r["ecarts"] for r in base}
    if config["adversaire"] != rows[0]["adversaire"] or by_seed.keys() != {r["seed"] for r in rows}:
        raise ValueError("La comparaison exige les mêmes distributions et le même adversaire")
    a = np.asarray([r["ecarts"] for r in rows], dtype=float)
    b = np.asarray([by_seed[r["seed"]] for r in rows], dtype=float)
    if a.shape != b.shape:
        raise ValueError("Chaque paire doit contenir deux marges")
    points = (a - b).mean(axis=1)
    scores = (np.sign(a) - np.sign(b)).mean(axis=1) / 2
    return dict(
        reference=config,
        gain_points=float(points.mean()),
        ic_points=_interval(points),
        gain_score=float(scores.mean()),
        ic_score=_interval(scores),
    )


def report(paths, reference=None):
    rows, config = _read(paths)
    results = summarize([r["ecarts"] for r in rows])
    for key in ("nous", "stamm"):
        results[key + "_secondes_par_donne"] = sum(r[key] for r in rows) / (2 * len(rows))
    if reference:
        results["comparaison"] = paired(rows, reference)
    return {**config, **results}


def publish(result, paths, name):
    from jass_chibre.dashboard import REPORTS

    if not name or not name.replace("-", "").isalnum():
        raise ValueError("Nom de bilan attendu, lettres, chiffres et tirets")
    model = Path(result["modele"]).resolve(strict=True)
    date = datetime.fromtimestamp(max(p.stat().st_mtime for p in paths), UTC)
    REPORTS.mkdir(parents=True, exist_ok=True)
    with (REPORTS / f"{name}.json").open("x", encoding="utf8") as stream:
        json.dump(dict(result, modele=str(model), date=date.isoformat()), stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("fichiers", nargs="+", type=Path)
    parser.add_argument("--reference", nargs="+", type=Path, help="Duel de référence à distributions identiques")
    parser.add_argument("--suivi", help="Enregistrer ce bilan dans le suivi local, sous ce nom unique")
    args = parser.parse_args()
    result = report(args.fichiers, args.reference)
    if args.suivi:
        publish(result, args.fichiers, args.suivi)
    print(json.dumps(result, indent=2, ensure_ascii=False))
