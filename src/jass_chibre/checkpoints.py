"""État d'apprentissage portable. Chargement restreint aux tenseurs et types simples."""
from __future__ import annotations

import json
import math
import os
import random
import secrets
import signal
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import torch

from .network import JassNet, configure, read_state, save_atomic, weights


def log_event(folder: Path, event: dict):
    line = json.dumps({"utc": datetime.now(UTC).isoformat(timespec="seconds"), **event},
                      ensure_ascii=False, allow_nan=False)
    with (folder / "mesures.jsonl").open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    return line


@contextmanager
def writer(folder):
    """Verrou système libéré aussi en cas d'arrêt brutal du processus."""
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / ".writer").open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise RuntimeError("Cet entraînement est déjà en cours") from e
        yield


class Stop:
    def __init__(self, seconds=None):
        if seconds is not None and seconds <= 0:
            raise ValueError("La durée doit être positive")
        self.deadline = time.monotonic() + seconds if seconds else float("inf")
        self.requested = False
        self.handlers = {}
        self.status = None
        self.next_poll = 0

    def watch(self, run, unit, start, maximum, *, interval=0, upcoming=0):
        """Un identifiant neuf empêche un ancien onglet d'arrêter une nouvelle reprise."""
        from .dataset import write_json
        token = secrets.token_hex(16)
        self.run = run
        self.path = run.folder / ".suivi.json"
        self.marker = run.folder / (".arret-" + token)
        self.status = dict(session=token, etat="actif", debut=time.time(), unite=unit,
                           initial=start, limite=maximum, intervalle=interval, prochaine=upcoming)
        write_json(self.path, self.status)

    def __enter__(self):
        if threading.current_thread() is threading.main_thread():
            for signum in (signal.SIGINT, signal.SIGTERM):
                self.handlers[signum] = signal.signal(signum, self._request)
        return self

    def _request(self, *_):
        self.requested = True

    def __exit__(self, exc_type, exc_value, traceback):
        for sig, handler in self.handlers.items():
            signal.signal(sig, handler)
        if self.status:
            from .dataset import write_json
            meta = self.run.meta
            self.status.update(etat="erreur" if exc_type is not None else "sauve", fin=time.time(),
                               etape=meta["step"], donnes=meta["deals"], generation=meta["generation"])
            write_json(self.path, self.status)
            self.marker.unlink(missing_ok=True)

    def __bool__(self):
        now = time.monotonic()
        if self.status and not self.requested and now >= self.next_poll:
            self.next_poll = now + 0.15
            self.requested = self.marker.exists()
        return self.requested or now >= self.deadline


class Run:
    def __init__(self, folder, *, device="auto", threads=2, seed=42, hidden=96):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "last.pt"
        self.device = configure(device, threads, seed)
        self.rng = random.Random(seed)
        self.last_save = time.monotonic()
        state = read_state(self.path) if self.path.exists() else None
        self.model = JassNet(state["hidden"] if state else hidden).to(self.device)
        self.meta = {"phase": "initial", "seed": seed, "step": 0, "deals": 0, "examples": 0,
                     "generation": 0, "epoch": 0, "shard": 0, "pos": 0, "lanes": {}, "seconds": 0.0}
        self.optim = None
        self.visual = False
        self.deduction = state.get("deduction") if state else None
        self.publish_deduction = False
        if state:
            self.model.load_state_dict(state["model"])
            self.meta = state["training"]
            self.new_optimizer(state["optimizer"]["param_groups"][0]["lr"])
            self.optim.load_state_dict(state["optimizer"])
            self.rng.setstate(state["rng"])
            torch.set_rng_state(state["torch_rng"])
            if self.device.type == "cuda" and state["cuda_rng"] is not None:
                torch.cuda.set_rng_state(state["cuda_rng"])
        self.started = time.monotonic()

    def new_optimizer(self, lr):
        if not math.isfinite(lr) or lr <= 0:
            raise ValueError("Taux d’apprentissage positif requis")
        self.optim = torch.optim.AdamW(self.model.parameters(), lr=lr, eps=1e-5, weight_decay=1e-4,
                                       foreach=False)

    def save(self):
        now = time.monotonic()
        self.meta["seconds"] += now - self.started
        self.started = now
        payload = {**weights(self.model), "training": self.meta, "optimizer": self.optim.state_dict(),
                   "rng": self.rng.getstate(), "torch_rng": torch.get_rng_state(),
                   "cuda_rng": torch.cuda.get_rng_state() if self.device.type == "cuda" else None}
        if self.deduction is not None:
            payload["deduction"] = self.deduction
        save_atomic(self.path, payload)
        if self.deduction is not None:
            path = self.folder / "possession-continue.pt"
            if self.publish_deduction or not path.is_file():
                save_atomic(path, self.deduction["best"])
                self.publish_deduction = False
        self.event("sauvegarde", meilleur=self.meta.get("best", 0), secondes=self.meta["seconds"])
        self.last_save = time.monotonic()

    def maybe_save(self, interval):
        if time.monotonic() - self.last_save >= interval:
            self.save()

    def event(self, kind, **fields):
        line = log_event(self.folder, {"type": kind, "etape": self.meta["step"], "donnes": self.meta["deals"],
                                      "exemples": self.meta["examples"], "generation": self.meta["generation"],
                                      "device": self.device.type, **fields})
        if self.visual:
            if kind == "rl":
                return (f"{self.meta['deals']:,} donnes  |  {fields['parties']:,} parties  |  "
                        f"{fields['donnes_s']:.0f} donnes/s").replace(",", " ")
            if kind == "selection":
                return f"Génération {self.meta['generation']}  |  Champion actuel G{fields['meilleur']}"
            if kind == "imitation":
                return f"Imitation  |  Époque {fields['epoque']}  |  {self.meta['examples']} exemples vus"
        return line

    def step(self, loss):
        self.optim.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(self.model.parameters(), 0.8, error_if_nonfinite=True)
        self.optim.step()
        self.meta["step"] += 1

    def export(self, name):
        save_atomic(self.folder / name, {**weights(self.model), "step": self.meta["step"],
                                          "dataset": self.meta.get("dataset"),
                                          "deals": self.meta["deals"], "generation": self.meta["generation"]})
