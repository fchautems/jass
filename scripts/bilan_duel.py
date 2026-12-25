"""Résumé de fichiers de duels indépendants, en conservant l'appariement."""

import argparse
import json
from pathlib import Path

from jass_chibre.evaluation import summarize


def report(paths):
    rows = []
    for path in paths:
        rows.extend(json.loads(line) for line in path.read_text(encoding="utf8").splitlines())
    configurations = {(r["adversaire"], r["modele"], r["aux"], r["tirages"]) for r in rows}
    if len(configurations) != 1 or len({r["seed"] for r in rows}) != len(rows):
        raise ValueError("Doublon, fichiers vides ou configurations différentes")
    results = summarize([r["ecarts"] for r in rows])
    for key in ("nous", "stamm"):
        results[key + "_secondes_par_donne"] = sum(r[key] for r in rows) / (2 * len(rows))
    return {**dict(zip(("adversaire", "modele", "aux", "tirages"), next(iter(configurations)), strict=True)), **results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("fichiers", nargs="+", type=Path)
    print(json.dumps(report(parser.parse_args().fichiers), indent=2, ensure_ascii=False))
