"""Paquets portables sur liste positive. Les données des joueurs restent hors de l'archive."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = re.compile(r"(?:last|best|gen-[0-9]{6,}|avant-rl|imitation(?:-best)?|possession-continue)\.pt|mesures\.jsonl")
APPLICATION = ("jass.py", "pyproject.toml", "scripts/transfert.py", "scripts/pod_job.py",
               "native/CMakeLists.txt", "native/jass.cpp", "native/features.hpp", "scripts/validate_native.py")
AUXILIARY = re.compile(r"v2/gen-[0-9]{6,}/(?:(?:auxiliaire|possession|candidat)\.pt|mesures\.jsonl)")
MODULES = ("__init__.py", "actions.py", "arena.py", "bots.py", "checkpoints.py", "cli.py", "dashboard.py",
           "dashboard.html", "dashboard.css", "dashboard.js",
           "contracts.py", "fast_features.py", "hardware.py", "joint.py", "native.py", "search.py", "teacher.py",
           "dataset.py", "endgame.py", "engine.py", "evaluation.py", "features.py", "imitation.py", "learning.py", "model.py",
           "network.py", "options.py", "records.py", "rules.py", "series.py", "sources.py", "table.css", "validation.py", "webapp.py")
PREFIX = "runs/principal/"


def checksum(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def bundle(run, output, *, deploy=False, corpus=None):
    run, output = Path(run), Path(output)
    if not (run / "last.pt").is_file():
        raise ValueError("Il faut une sauvegarde last.pt pour ce transfert")
    output.parent.mkdir(parents=True, exist_ok=True)
    files = {PREFIX + p.name: p for p in run.iterdir() if WEIGHTS.fullmatch(p.name)}
    aux = run / "v2"
    if aux.is_dir() and not aux.is_symlink():
        for directory in aux.glob("gen-*"):
            if directory.is_symlink() or not directory.is_dir():
                continue
            for path in directory.iterdir():
                name = path.relative_to(run).as_posix()
                if AUXILIARY.fullmatch(name):
                    files[PREFIX + name] = path
    if deploy:
        for name in (*APPLICATION, *("src/jass_chibre/" + module for module in MODULES)):
            files[name] = ROOT / name
    if corpus:
        if not deploy:
            raise ValueError("Le corpus préparé reste sur la machine source lors du retour")
        source = Path(corpus)
        active = json.loads((source / "actif.json").read_text(encoding="utf-8"))
        sub = active["dossier"]
        if not re.fullmatch(r"corpus-[a-f0-9]{12}", sub):
            raise ValueError("Nom de corpus invalide")
        path = source / sub
        files["donnees/actif.json"] = source / "actif.json"
        files[f"donnees/{sub}/manifest.json"] = path / "manifest.json"
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        for group in manifest["files"].values():
            for shard in group:
                name = shard["file"]
                if not re.fullmatch(r"(train|validation|test)-[0-9]+\.npz", name):
                    raise ValueError("Nom de bloc invalide")
                if checksum(path / name) != shard["sha256"]:
                    raise ValueError("Bloc invalide")
                files[f"donnees/{sub}/{name}"] = path / name
    tmp = output.with_suffix(".partial")
    try:
        manifest = {}
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            for name, path in sorted(files.items()):
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"Fichier absent ou lien refusé ({name})")
                manifest[name] = checksum(path)
                archive.write(path, name)
            archive.writestr("transfert.json", json.dumps(manifest, sort_keys=True))
        verify(tmp)
        os.replace(tmp, output)
    finally:
        tmp.unlink(missing_ok=True)
    return checksum(output)


def verify(path):
    with zipfile.ZipFile(path) as archive:
        index = json.loads(archive.read("transfert.json"))
        if (len(index) + 1 != len(archive.infolist()) or PREFIX + "last.pt" not in index
                or set(index) | {"transfert.json"} != set(archive.namelist())):
            raise ValueError("Inventaire du transfert invalide")
        for name, digest in index.items():
            if not re.fullmatch("[A-Za-z0-9_./-]+", name) or ".." in name or name.startswith("/"):
                raise ValueError("Chemin invalide")
            with archive.open(name) as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(f"Somme de contrôle incorrecte ({name})")
        return index


def restore(path, dest):
    """Ne restaure jamais le code reçu ni des données brutes. Dossier cible neuf uniquement."""
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(f"{dest} existe déjà. Choisir une destination neuve.")
    index = verify(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".retour-") as tmp:
        folder = Path(tmp) / "modele"
        folder.mkdir()
        with zipfile.ZipFile(path) as archive:
            for name in index:
                base = name.removeprefix(PREFIX)
                if name.startswith(PREFIX) and (WEIGHTS.fullmatch(base) or AUXILIARY.fullmatch(base)):
                    (folder / base).parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(name) as f, (folder / base).open("wb") as out:
                        shutil.copyfileobj(f, out)
        from jass_chibre.network import load_model, read_state
        state = read_state(folder / "last.pt")
        load_model(folder / "last.pt")
        for generation in state["training"].get("pool", []):
            if not WEIGHTS.fullmatch(generation) or not (folder / generation).is_file():
                raise ValueError("Une génération d’entraînement manque dans l’archive")
        if state["training"]["phase"] == "rl" and not (folder / "best.pt").is_file():
            raise ValueError("Modèle de référence manquant")
        folder.rename(dest)
    return state["training"]["step"]
