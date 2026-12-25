"""Comparaison des contrats à mains égales pour le premier joueur."""

import argparse
import hashlib
import json
import random
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .actions import BID, CARD_ID, N_ACTIONS, apply_action, legal_actions
from .arena import Table, play_batch
from .evaluation import _interval
from .features import encode
from .network import configure, load_model, predict, save_atomic
from .options import profile


def rules(name):
    return replace(profile("tournoi"), match_bonus=100) if name == "simple" else profile(name)


def hand(view):
    x = np.zeros(36, dtype=np.float32)
    x[[CARD_ID[c] for c in view.hand]] = 1
    return x.reshape(4, 9)


class BidValue(nn.Module):
    """Les quatre couleurs partagent leurs poids. Une sortie par contrat et pour le chibre."""

    def __init__(self):
        super().__init__()
        self.suit = nn.Sequential(nn.Linear(9, 64), nn.SiLU(), nn.Linear(64, 48), nn.SiLU())
        self.trump = nn.Sequential(nn.Linear(144, 64), nn.SiLU(), nn.Linear(64, 1))
        self.other = nn.Sequential(nn.Linear(96, 64), nn.SiLU(), nn.Linear(64, 3))

    def forward(self, x):
        s = self.suit(x)
        pool = torch.cat((s.sum(1), s.amax(1)), 1)
        local = torch.cat((s, pool[:, None, :].expand(-1, 4, -1)), 2)
        return torch.cat((self.trump(local).squeeze(-1), self.other(pool)), 1)


def generate(actor, options, seed, count, device):
    """Chaque cible utilise le résultat de la donne entière. Le partenaire répond au chibre."""
    rng = random.Random(seed)
    hands, observations, jobs = [], [], []
    y = np.full((count, N_ACTIONS - BID), np.nan, dtype=np.float32)
    for i in range(count):
        deal_seed = rng.getrandbits(63)
        base = Table(options, deal_seed, ("bot", "bot"), starter=0)
        v = base.deal.view_for(0, (0, 0))
        hands.append(hand(v))
        observations.append(encode(v))
        for action in legal_actions(v):
            t = Table(options, deal_seed, ("bot", "bot"), starter=0)
            apply_action(t.deal, action)
            jobs.append((i, action - BID, t))
    baseline = predict(actor, observations, device, actions_only=True)[0] - BID
    play_batch([t for _, _, t in jobs], {"bot": actor}, device)
    for i, a, t in jobs:
        scores = t.deal.deal_points_by_team
        y[i, a] = scores[0] - scores[1]
    return np.stack(hands), y, baseline


def corpus(a):
    directory = a.sortie
    directory.mkdir(parents=True, exist_ok=True)
    meta = dict(
        modele=hashlib.sha256(a.modele.read_bytes()).hexdigest(),
        profil=a.profil,
        regles=rules(a.profil).to_dict(),
        graine=a.seed,
        taille=a.taille,
        version=1,
    )
    path = directory / "protocole.json"
    data = json.dumps(meta, sort_keys=True)
    if path.exists() and path.read_text() != data:
        raise ValueError("Autre protocole, choisir un nouveau dossier")
    if not path.exists():
        path.write_text(data)
    dev = configure(a.device, 1, a.seed)
    actor = load_model(a.modele, dev)
    # Lots disjoints. Seul un lot écrit entièrement peut servir à la reprise.
    for i in range(a.lots):
        target = directory / f"lot-{i:06}.npz"
        if target.exists():
            continue
        x, y, base = generate(actor, rules(a.profil), a.seed + i, a.taille, dev)
        tmp = target.with_suffix(".tmp.npz")
        np.savez(tmp, x=x, y=y, base=base)
        tmp.replace(target)
        if i % 8 == 0 or i + 1 == a.lots:
            print(i + 1, "/", a.lots, flush=True)
    return meta


def fit(a, meta):
    batches = []
    for i in range(a.lots):
        with np.load(a.sortie / f"lot-{i:06}.npz") as data:
            batches.append((data["x"], data["y"], data["base"]))
    x, y, base = (torch.from_numpy(np.concatenate(group)) for group in zip(*batches, strict=True))
    # Validation fixe en tête, même si l'on ajoute des lots d'entraînement ensuite.
    n = a.validation * a.taille
    torch.manual_seed(a.seed)
    model = BidValue()
    opt = torch.optim.AdamW(model.parameters(), lr=0.004)
    z = (y - y.nanmean(dim=1, keepdim=True)) / 100
    for _ in range(a.epochs):
        for idx in (n + torch.randperm(len(x) - n)).split(256):
            pred = model(x[idx])
            valid = z[idx].isfinite()
            loss = (pred[valid] - z[idx][valid]).square().mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
    with torch.inference_mode():
        logits = model(x[:n]).masked_fill(~y[:n].isfinite(), -torch.inf)
        idx = torch.arange(n)
        chosen = logits.argmax(1)
        delta = (y[idx, chosen] - y[idx, base[:n]]).numpy()
        print(
            dict(
                validation=n,
                changements=int((chosen != base[:n]).sum()),
                gain=float(delta.mean()),
                ic95=_interval(delta),
            ),
            flush=True,
        )
    save_atomic(
        a.sortie / "contrats.pt",
        {"model": model.state_dict(), "meta": meta, "lots": a.lots, "validation": a.validation, "epochs": a.epochs},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--modele", type=Path, required=True)
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--profil", choices=("simple", "romand", "tournoi"), default="simple")
    p.add_argument("--device", default="auto")
    p.add_argument("--seed", type=int, default=29140951)
    p.add_argument("--taille", type=int, default=96)
    p.add_argument("--lots", type=int, default=160)
    p.add_argument("--validation", type=int, default=24)
    p.add_argument("--epochs", type=int, default=32)
    args = p.parse_args()
    if not 0 < args.validation < args.lots or min(args.taille, args.epochs) < 1:
        p.error("Tailles positives et au moins un lot hors validation requis")
    fit(args, corpus(args))
