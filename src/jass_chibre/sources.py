"""Acquisition explicite, séparée de la préparation et de l'entraînement."""
from __future__ import annotations

import gzip
import json
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path

from .dataset import file_hash, read_stats, write_json

# Rien ne s'exécute à l'import. Figer les révisions évite de suivre une branche mobile.
BASE = "https://raw.githubusercontent.com/"
GAMES = BASE + "fierc3/DL4G-HSLU/b7bf6eff2a15807396f4d227bce31f9b48de0a90/Data/"
TRUMP = BASE + "xXTime-OnXx/dl4g-jass-bot/3a73859dee0ef7d884a5862cf5e3c280ee2d68a6/data/"
CATALOG = {
    "donnes": [GAMES + f"games/jass_game_{n:04d}.txt.gz" for n in range(1, 20)],
    "statistiques": [GAMES + "stat/player_all_stat.json"],
    "atouts": [TRUMP + "2018_10_18_trump.csv"],
}


def permitted(authorization: Path):
    doc = json.loads(Path(authorization).read_text(encoding="utf-8-sig"))
    keys = doc.get("fichiers", [])
    if (doc.get("entrainement_autorise") is not True or not str(doc.get("reference", "")).strip()
            or not isinstance(keys, list) or not keys or not set(keys).issubset(CATALOG)):
        raise ValueError("Préciser l’autorisation et son périmètre dans le fichier local. Voir DONNEES.md.")
    return keys


def acquire(authorization: Path, folder=Path("donnees/sources")):
    keys = permitted(authorization)
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    receipt = folder / "reception.json"
    known = json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else {}
    for key in keys:
        for url in CATALOG[key]:
            path = folder / url.rsplit("/", 1)[-1]
            if path.is_file() and known.get(path.name) == file_hash(path):
                continue
            if path.exists():
                raise ValueError(f"Fichier local différent, conservé intact ({path.name})")
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                target = Path(tmp) / path.name
                with urllib.request.urlopen(url, timeout=90) as response, target.open("wb") as f:
                    shutil.copyfileobj(response, f)
                if key == "donnes":
                    with gzip.open(target) as f:
                        while f.read(1024*1024):
                            pass  # contrôle du CRC gzip
                elif key == "statistiques":
                    read_stats(target)
                elif target.stat().st_size != 29435104:
                    raise ValueError("CSV tronqué")
                known[path.name] = file_hash(target)
                os.replace(target, path)
                write_json(receipt, known)
            print("Reçu et contrôlé", path.name, flush=True)
    return known
