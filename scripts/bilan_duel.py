"""Résumé de fichiers de duels indépendants, en conservant l'appariement."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from jass_chibre.evaluation import summarize


def report(paths):
    rows = []
    for path in paths:
        rows.extend(json.loads(line) for line in path.read_text(encoding="utf8").splitlines())
    configurations = {(r["adversaire"], r["modele"], r["aux"], r["tirages"], r.get("version", "V2.0")) for r in rows}
    ids = {tuple(r.get("identite", [])) for r in rows}
    if len(configurations) != 1 or len(ids) != 1 or len({r["seed"] for r in rows}) != len(rows):
        raise ValueError("Doublon, fichiers vides ou configurations différentes")
    results = summarize([r["ecarts"] for r in rows])
    for key in ("nous", "stamm"):
        results[key + "_secondes_par_donne"] = sum(r[key] for r in rows) / (2 * len(rows))
    fields = ("adversaire", "modele", "aux", "tirages", "version")
    return {**dict(zip(fields, next(iter(configurations)), strict=True)), **results}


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
    parser.add_argument("--suivi", help="Enregistrer ce bilan dans le suivi local, sous ce nom unique")
    args = parser.parse_args()
    result = report(args.fichiers)
    if args.suivi:
        publish(result, args.fichiers, args.suivi)
    print(json.dumps(result, indent=2, ensure_ascii=False))
