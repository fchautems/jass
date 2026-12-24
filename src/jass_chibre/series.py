"""Sélection locale d'une série. Les arguments --run ont toujours priorité."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path


def active(root=Path("runs")):
    pointer = root / "actif.json"
    if not pointer.exists():
        return root / "principal"
    name = json.loads(pointer.read_text(encoding="utf-8"))["serie"]
    if not isinstance(name, str) or not re.fullmatch("[A-Za-z0-9_-]+", name):
        raise ValueError("Nom de série invalide dans runs/actif.json")
    return root / name


def next_folder(root=Path("runs")):
    return root / ("serie-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5])


def activate(folder):
    from .dataset import write_json
    if not (folder / "last.pt").exists():
        raise ValueError("Entraînement sans sauvegarde")
    write_json(folder.parent / "actif.json", {"serie": folder.name})
