"""Préparation locale par blocs. Pas d'API de téléchargement implicite."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import tempfile
import uuid
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np

from .actions import BID, legal_actions
from .features import VERSION, WIDTH, encode
from .options import PROFILES
from .records import SPLITS, digest, hand_key, records, split_for, synthetic, trump_rows


def file_hash(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_json(path: Path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_stats(path: Path):
    stats = {}
    for row in json.loads(path.read_text(encoding="utf-8-sig")):
        key = str(row["id"])
        n, mean, spread = int(row["nr"]), float(row["mean"]), float(row["std"])
        if n < 0 or not math.isfinite(mean) or not math.isfinite(spread) or spread < 0 or key in stats:
            raise ValueError("Statistiques invalides ou joueur dupliqué")
        stats[key] = (n, mean)
    return stats


def select_players(stats, minimum=500, top=0.1):
    if minimum < 0 or not 0 < top <= 1:
        raise ValueError("Seuils de sélection invalides")
    ranking = sorted(((-score, pid) for pid, (n, score) in stats.items() if n >= minimum))
    return {pid for _, pid in ranking[:math.ceil(len(ranking) * top)]}


class Shards:
    def __init__(self, folder, size):
        self.folder = folder
        self.size = size
        self.buffers = {s: [] for s in SPLITS}
        self.files = {s: [] for s in SPLITS}
        self.counts = defaultdict(Counter)
        self.labels = Counter()

    def add(self, split, source, view, legal, action):
        if len(legal) < 2:
            return
        x, mask = encode(view, legal)
        if not mask[action] or not np.isfinite(x).all():
            raise ValueError("Observation ou cible invalide")
        self.buffers[split].append((x, mask, action))
        self.counts[split]["atout" if action >= BID else "carte"] += 1
        self.labels[source] += 1
        if len(self.buffers[split]) >= self.size:
            self.flush(split)

    def flush(self, split):
        buf = self.buffers[split]
        if not buf:
            return
        x, m, y = zip(*buf, strict=False)
        name = f"{split}-{len(self.files[split]):06d}.npz"
        path = self.folder / name
        # Demi-précision sur disque, calcul en FP32. Les masques occupent six octets.
        np.savez_compressed(path, x=np.asarray(x, dtype=np.float16),
                            m=np.packbits(np.asarray(m), axis=1), y=np.asarray(y, dtype=np.uint8))
        self.files[split].append(dict(file=name, rows=len(buf), sha256=file_hash(path)))
        buf.clear()


def _human_files(directory):
    return sorted(Path(directory).rglob("*.txt.gz")) if directory else []


def prepare(root=Path("donnees"), *, count=512, seed=2026, variants=None, human_dir=None,
            local=None, minimum=500, top=0.1, independent_stats=None, shard_size=4096):
    """Constitue une nouvelle version. Une erreur ne remplace jamais le corpus utilisable."""
    root = Path(root)
    if count < 0 or shard_size < 1 or minimum < 0 or not 0 < top <= 1:
        raise ValueError("Paramètres de préparation invalides")
    if human_dir and not Path(human_dir).is_dir():
        raise ValueError("Dossier source introuvable")
    if local and not Path(local).is_file():
        raise ValueError("Journal de jeu introuvable")
    root.mkdir(parents=True, exist_ok=True)
    variants = variants or PROFILES
    source_paths = _human_files(human_dir)
    csv_files = sorted(Path(human_dir).rglob("*trump.csv")) if human_dir else []
    if human_dir and not (source_paths or csv_files):
        raise ValueError("Aucune archive ni fichier d’atout dans le dossier autorisé")
    paths = source_paths + csv_files + ([Path(local)] if local else [])
    checksums = {p: file_hash(p) for p in paths}
    with tempfile.TemporaryDirectory(dir=root, prefix=".preparation-") as temp:
        work = Path(temp)
        output = work / "blocs"
        output.mkdir()
        writer = Shards(output, shard_size)
        meta = Counter()
        stats = defaultdict(lambda: [0, 0])
        with closing(sqlite3.connect(work / "index.sqlite")) as db:
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("CREATE TABLE deals (id BLOB PRIMARY KEY, grp BLOB) WITHOUT ROWID")
            db.execute("CREATE TABLE hands (id BLOB PRIMARY KEY) WITHOUT ROWID")
            db.execute("CREATE TABLE bids (id BLOB PRIMARY KEY) WITHOUT ROWID")

            def register(rec):
                identity, group = rec.identity, rec.group
                if not db.execute("INSERT OR IGNORE INTO deals VALUES(?,?)", (identity, group)).rowcount:
                    meta["doublons"] += 1
                    return None
                if csv_files:
                    db.executemany("INSERT OR IGNORE INTO hands VALUES(?)",
                                   [(hand_key(h),) for h in rec.deal.hands.values()])
                split = split_for(group)
                meta["donnes_" + split] += 1
                return split

            if local:
                for rec in records(Path(local), "local"):
                    split = register(rec)
                    if split:
                        rec.replay(lambda v, legal, a, s=split: writer.add(s, "joueur_local", v, legal, a))

            # Statistiques calculées UNIQUEMENT sur les donnes d'entraînement, une fois par donne.
            for path in source_paths:
                for rec in records(path, "swisslos"):
                    split = register(rec)
                    if split is None:
                        continue
                    rec.replay()
                    meta["donnes_rejouees"] += 1
                    if split == "train":
                        for seat, pid in enumerate(rec.players):
                            stats[pid][0] += 1
                            stats[pid][1] += rec.deal.trick_points_by_team[seat % 2]
            ranking = {pid: (n, total/n) for pid, (n, total) in stats.items()}
            if independent_stats:
                ranking = read_stats(Path(independent_stats))
            selection = select_players(ranking, minimum, top)
            meta["joueurs_retenus"] = len(selection)
            meta["joueurs_classes"] = len(ranking)
            if human_dir and not selection and (minimum or top != 1):
                raise ValueError("Aucun joueur éligible. Fournir assez de donnes d’entraînement, des statistiques "
                                 "indépendantes, ou choisir explicitement --minimum 0 --top 1 pour tout importer.")
            keep_all = minimum == 0 and top == 1
            # Préserver le dédoublonnage même si un joueur local a importé une donne déjà présente.
            db.execute("CREATE TABLE emitted (id BLOB PRIMARY KEY) WITHOUT ROWID")
            if local:
                for rec in records(Path(local), "local"):
                    db.execute("INSERT OR IGNORE INTO emitted VALUES(?)", (rec.identity,))
            for path in source_paths:
                for rec in records(path, "swisslos"):
                    if not db.execute("INSERT OR IGNORE INTO emitted VALUES(?)", (rec.identity,)).rowcount:
                        continue
                    split = split_for(rec.group)
                    rec.seats = tuple(i for i, p in enumerate(rec.players) if keep_all or p in selection)
                    if rec.seats:
                        rec.replay(lambda v, legal, a, s=split: writer.add(s, "swisslos", v, legal, a))
            for rec in synthetic(count, seed, variants):
                split = register(rec)
                if split:
                    rec.replay(lambda v, legal, a, s=split: writer.add(s, "heuristique", v, legal, a))
            for path in csv_files:
                for pid, view, action in trump_rows(path):
                    if not keep_all and pid not in selection:
                        continue
                    key = hand_key(view.hand)
                    if db.execute("SELECT 1 FROM hands WHERE id=?", (key,)).fetchone():
                        meta["atouts_communs_ecartes"] += 1
                        continue
                    bid_key = key + bytes((view.chibred_by is not None, action))
                    if not db.execute("INSERT OR IGNORE INTO bids VALUES(?)", (bid_key,)).rowcount:
                        meta["doublons"] += 1
                        continue
                    writer.add(split_for(digest(key)), "csv_atout", view, legal_actions(view), action)
        if any(file_hash(p) != sha for p, sha in checksums.items()):
            raise ValueError("Fichiers modifiés pendant la préparation. Relancer.")
        for s in SPLITS:
            writer.flush(s)
        if not writer.files["train"]:
            raise ValueError("Aucun exemple d’entraînement. Augmenter le corpus.")
        manifest = dict(version=VERSION, width=WIDTH, files=writer.files, decisions=dict(writer.counts),
                        sources=writer.labels, controle=meta, minimum=minimum, top=top,
                        classement="independant" if independent_stats else "train",
                        seed=seed, fichiers_entree=list(checksums.values()))
        identity = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
        manifest["id"] = identity
        write_json(output / "manifest.json", manifest)
        dest = root / ("corpus-" + uuid.uuid4().hex[:12])
        output.rename(dest)
        write_json(root / "actif.json", {"dossier": dest.name, "id": identity})
    return dest, manifest


def current_dataset(root=Path("donnees")):
    root = Path(root)
    active = json.loads((root / "actif.json").read_text(encoding="utf-8"))
    folder = root / active["dossier"]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest.pop("id")
    if (expected != active["id"] or hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest() != expected
            or manifest["version"] != VERSION or manifest["width"] != WIDTH):
        raise ValueError("Manifeste incompatible ou modifié")
    manifest["id"] = expected
    return folder, manifest


def read_shard(folder, info):
    from .actions import N_ACTIONS
    path = folder / info["file"]
    if file_hash(path) != info["sha256"]:
        raise ValueError(f"Bloc endommagé {path.name}")
    with np.load(path, allow_pickle=False) as z:
        x = z["x"].astype(np.float32)
        mask = np.unpackbits(z["m"], axis=1, count=N_ACTIONS).astype(bool)
        y = z["y"].astype(np.int64)
    if (x.shape != (info["rows"], WIDTH) or not np.isfinite(x).all()
            or not mask[np.arange(len(y)), y].all()):
        raise ValueError("Bloc de données non conforme")
    return x, mask, y
