"""Entraînement auxiliaire hors série, avec labels séparés des vues publiques."""

import argparse
import hashlib
import os
import random
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .actions import CARD_ID, apply_action, legal_actions
from .checkpoints import Stop, log_event, writer
from .engine import GameState
from .features import GLOBAL_WIDTH, SUIT_WIDTH, encode
from .native import library
from .network import configure, load_model, predict, save_atomic, tensors, weights
from .options import PROFILES
from .search import search


def auxiliary_path(folder, generation):
    """Préférer un auxiliaire validé de la même série et de la même génération."""
    if generation is not None:
        path = Path(folder) / "v2" / f"gen-{generation:06d}" / "possession.pt"
        if path.is_file():
            return path
    local = Path(__file__).resolve().parents[2] / ".local"
    for name in ("v2-possession", "v2-aux"):
        path = local / name / "auxiliaire.pt"
        if path.is_file():
            return path
    return None


class Belief(nn.Module):
    """Logits des trois sièges relatifs pour chaque carte non observée."""

    def __init__(self):
        super().__init__()
        self.enc = nn.Sequential(nn.Linear(SUIT_WIDTH, 96), nn.SiLU())
        self.head = nn.Sequential(nn.Linear(192 + GLOBAL_WIDTH, 128), nn.SiLU(), nn.Linear(128, 27))

    def forward(self, x):
        h = self.enc(x[:, : 4 * SUIT_WIDTH].reshape(-1, 4, SUIT_WIDTH))
        context = torch.cat((h.mean(1), x[:, -GLOBAL_WIDTH:]), 1)
        return self.head(torch.cat((h, context[:, None, :].expand(-1, 4, -1)), 2)).reshape(-1, 36, 3)


def attach(model, path):
    state = torch.load(path, map_location="cpu", weights_only=True)
    b = Belief()
    b.load_state_dict(state["belief"])
    # Ne pas incorporer cet auxiliaire aux poids du joueur.
    model.__dict__["belief"] = b.eval()


def positions(actor, seed, count, device):
    rng = random.Random(seed)
    opts = list(PROFILES.values())
    for start in range(0, count, 96):
        deals = [
            GameState(
                rng.choice([opts[0], opts[2], rng.choice(opts)]), next_dealer_starter=rng.randrange(4)
            ).start_deal(seed=rng.getrandbits(63))
            for _ in range(min(count - start, 96))
        ]
        marks = [rng.randrange(4) for _ in deals]
        for _ in range(38):
            batch = []
            moves = []
            for i, d in enumerate(deals):
                if d.finished:
                    continue
                v = d.view_for(d.actor, (0, 0))
                legal = legal_actions(v)
                if len(legal) == 1:
                    apply_action(d, legal[0])
                    continue
                obs = encode(v, legal)
                if v.trump is not None and (len(d.current_trick) + len(v.history)) % 4 == marks[i]:
                    # Les mains réelles ne fournissent que la cible de classification.
                    y = np.full(36, -100, np.int64)
                    for p, hand in d.hands.items():
                        if p != v.player:
                            for c in hand:
                                y[CARD_ID[c]] = (v.player - p) % 4 - 1
                    yield v, obs, y
                batch.append(obs)
                moves.append(d)
            if batch:
                actions = predict(actor, batch, device, actions_only=True)[0]
                for d, a in zip(moves, actions, strict=True):
                    apply_action(d, int(a))


def train(a, stop):
    dev = configure(a.device, a.threads, a.seed)
    teacher = load_model(a.modele, dev)
    belief = Belief().to(dev)
    student = load_model(a.modele, dev)
    if a.prudent:
        # Les cartes ne doivent pas modifier l'atout, le chibre ni le critique.
        student.requires_grad_(False)
        student.card.requires_grad_(True)
        student.local_card.requires_grad_(True)
    opt = torch.optim.AdamW(belief.parameters(), lr=0.002)
    opt2 = torch.optim.AdamW(student.parameters(), lr=0.00015)
    directory = a.sortie
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "auxiliaire.pt"
    best_path = directory / "possession.pt"
    identity = (hashlib.sha256(a.modele.read_bytes()).hexdigest(), a.seed, a.tirages, a.conseils)
    if a.possession:
        if not a.conseils:
            raise ValueError("--possession nécessite des conseils de recherche")
        # Réseau figé, distinct de celui qui apprend avec les mains réelles de ce lot.
        attach(teacher, a.possession)
        identity += (hashlib.sha256(a.possession.read_bytes()).hexdigest(),)
    if a.prudent:
        if not a.conseils:
            raise ValueError("--prudent nécessite des conseils de recherche")
        identity += ("cartes-seules-v1",)
    if a.conseils and not library():
        raise RuntimeError("Compiler le moteur natif avant distillation")
    source = path
    if not path.exists() and not a.conseils and getattr(a, "active_series", False):
        prior = Path(__file__).resolve().parents[2] / ".local" / "v2-possession" / "auxiliaire.pt"
        if prior.exists() and torch.load(prior, map_location="cpu", weights_only=True)["identity"] == identity:
            source = prior
    if source.exists():
        state = torch.load(source, map_location="cpu", weights_only=True)
        if state["identity"] != identity:
            raise ValueError("Source ou paramètres différents, choisir un autre dossier")
        for name, obj in (("belief", belief), ("student", student), ("opt", opt), ("opt2", opt2)):
            obj.load_state_dict(state[name])
        step = state["step"]
        torch.set_rng_state(state["rng"])
        if source != path:
            save_atomic(path, state)
            save_atomic(best_path, {key: state[key] for key in ("identity", "belief", "step", "validation")})
    else:
        if any(p.name not in (".writer", ".suivi.json", "mesures.jsonl") for p in directory.iterdir()):
            raise ValueError("Dossier non vide")
        step = 0
    best = float("inf")
    if best_path.exists():
        checkpoint = torch.load(best_path, map_location="cpu", weights_only=True)
        if checkpoint["identity"] != identity:
            raise ValueError("Auxiliaire non compatible")
        best = checkpoint["validation"]
    holdout = list(positions(teacher, -abs(a.seed) - 900000000, 96, dev))

    def batch(rows):
        x, m = tensors(*map(np.stack, zip(*(r[1] for r in rows), strict=True)), dev)
        return x, m, torch.as_tensor(np.stack([r[2] for r in rows]), device=dev)

    hx, hm, hy = batch(holdout)

    @torch.no_grad()
    def metric():
        return F.cross_entropy(belief(hx).flatten(0, 1), hy.flatten()).item()

    initial = metric()
    generation = teacher.snapshot.get("generation")
    info = SimpleNamespace(folder=directory, meta=dict(step=step, deals=192 * step, generation=generation))

    def report(k, validation, speed):
        info.meta.update(step=k, deals=k * 192)
        log_event(
            directory,
            dict(
                type="possession",
                generation=generation,
                etape=k,
                donnes=k * 192,
                device=dev.type,
                perte=validation,
                meilleure=min(best, validation),
                donnes_s=speed,
            ),
        )

    print("Validation avant", initial, flush=True)
    report(step, initial, None)
    stop.watch(info, "lots", step, a.lots)
    if os.environ.get("JASS_SUIVI") == "1":
        from .dashboard import follow

        follow(directory)
    for k in range(step, step + a.lots):
        if stop and path.exists():
            break
        started = time.perf_counter()
        rows = list(positions(teacher, a.seed + k, 192, dev))
        x, m, y = batch(rows)
        for _ in range(3):
            for ix in torch.randperm(len(rows)).split(128):
                loss = F.cross_entropy(belief(x[ix]).flatten(0, 1), y[ix].flatten())
                opt.zero_grad()
                loss.backward()
                opt.step()
        valid = [i for i, (v, _, _) in enumerate(rows) if len(v.history) >= 3]
        random.Random(a.seed + k).shuffle(valid)
        targets = []
        for i in valid[: a.conseils]:
            scores = search(rows[i][0], teacher, a.tirages, threads=a.threads)
            if not scores:
                continue
            q = torch.full((43,), -1e9, device=dev)
            for act, val in scores.items():
                q[act] = val / 10
            targets.append((i, q))
        if targets:
            ids = [i for i, _ in targets]
            with torch.no_grad():
                logits = teacher(x[ids], m[ids])[0]
                prior = logits.softmax(1)
                advice = torch.stack([q for _, q in targets])
                # Si la recherche ne départage pas les cartes, conserver la politique de référence.
                target = (advice + logits if a.prudent else advice).softmax(1)
                label = 0.5 * target + 0.5 * prior
            loss2 = F.cross_entropy(student(x[ids], m[ids])[0], label)
            opt2.zero_grad()
            loss2.backward()
            torch.nn.utils.clip_grad_norm_(student.parameters(), 0.8, error_if_nonfinite=True)
            opt2.step()
        validation = metric()
        if not np.isfinite(validation):
            raise RuntimeError("Validation non finie, dernière sauvegarde conservée")
        save_atomic(
            path,
            dict(
                identity=identity,
                step=k + 1,
                belief=belief.state_dict(),
                student=student.state_dict(),
                opt=opt.state_dict(),
                opt2=opt2.state_dict(),
                rng=torch.get_rng_state(),
                validation=validation,
            ),
        )
        if validation < best:
            best = validation
            save_atomic(best_path, dict(identity=identity, step=k + 1, validation=best, belief=belief.state_dict()))
        if a.conseils:
            save_atomic(directory / "candidat.pt", weights(student))
        report(k + 1, validation, 192 / (time.perf_counter() - started))
        print(k + 1, "validation", validation, "conseils", len(targets), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--modele", type=Path)
    p.add_argument("--sortie", type=Path)
    p.add_argument("--run", type=Path)
    p.add_argument("--seed", type=int, default=45819)
    p.add_argument("--lots", type=int, default=4)
    p.add_argument("--tirages", type=int, default=8)
    p.add_argument("--conseils", type=int, default=32)
    p.add_argument("--possession", type=Path, help="Auxiliaire figé pour les conseils de recherche")
    p.add_argument("--prudent", action="store_true", help="Réviser seulement les cartes en conservant le prior du réseau")
    p.add_argument("--device", default="auto")
    p.add_argument("--threads", type=int, default=2)
    args = p.parse_args()
    if min(args.lots, args.threads) < 1 or args.seed < 0 or args.conseils < 0 or not 1 <= args.tirages <= 128:
        p.error("Paramètres invalides")
    from .network import read_state
    from .series import active

    if bool(args.modele) != bool(args.sortie):
        p.error("Spécifier ensemble --modele et --sortie")
    args.active_series = not args.modele
    if args.active_series:
        folder = args.run or active()
        if not (folder / "best.pt").is_file():
            p.error("Entraîner un premier réseau avec ENTRAINER.bat")
        generation = read_state(folder / "best.pt")["generation"]
        args.modele = folder / f"gen-{generation:06d}.pt"
        if not args.modele.is_file():
            p.error("Génération du champion introuvable")
        args.sortie = folder / "v2" / args.modele.stem
        print("Apprentissage de la possession pour", args.modele, flush=True)
    with writer(args.sortie), Stop() as stop:
        train(args, stop)
    print("Dernier lot enregistré dans", args.sortie)
