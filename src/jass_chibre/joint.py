"""Apprentissage supervisé des mains sur les décisions déjà collectées par PPO."""

import numpy as np
import torch
from torch.nn import functional as F

from .network import load_model
from .teacher import Belief, auxiliary_path, positions


class JointBelief:
    def __init__(self, run):
        self.run = run
        self.device = run.device
        # Le joueur doit conserver exactement ses futures permutations de mini-lots.
        with torch.random.fork_rng(devices=[]):
            self.model = Belief().to(self.device)
        self.opt = torch.optim.AdamW(self.model.parameters(), lr=0.0003, foreach=False)
        if run.deduction is None:
            path = auxiliary_path(run.folder, run.meta["best"])
            if path:
                prior = torch.load(path, map_location="cpu", weights_only=True)
                self.model.load_state_dict(prior["belief"])
            else:
                # Sans historique, conserver des probabilités égales tant que l'élève ne fait pas mieux.
                torch.nn.init.zeros_(self.model.head[-1].weight)
                torch.nn.init.zeros_(self.model.head[-1].bias)
            # Les graines de validation ont le bit 63 réservé, absent de toutes les collectes PPO.
            # Figer aussi les vues, même si le champion change ou si la reprise a lieu sur un autre PC.
            actor = load_model(run.folder / "best.pt", "cpu")
            rows = list(positions(actor, 918237, 96, "cpu", reserved=True))
            run.deduction = {
                "step": 0, "positions": 0, "origin": path.name if path else None,
                "holdout": (torch.from_numpy(np.stack([x for _, (x, _), _ in rows])),
                            torch.from_numpy(np.stack([y for _, _, y in rows]))),
            }
        self.state = run.deduction
        self.hx, self.hy = (v.to(self.device) for v in self.state["holdout"])
        if "model" in self.state:
            self.model.load_state_dict(self.state["model"])
            self.opt.load_state_dict(self.state["optimizer"])
        else:
            self.validate()
            self.capture()
        # Réparer aussi une interruption entre la sauvegarde commune et l'export pour le jeu.
        run.publish_deduction = True

    def capture(self):
        self.state.update(model=self.model.state_dict(), optimizer=self.opt.state_dict())

    @torch.no_grad()
    def validate(self):
        logits = self.model(self.hx)
        loss = F.cross_entropy(logits.flatten(0, 1), self.hy.flatten()).item()
        if not np.isfinite(loss):
            raise RuntimeError("Validation de la déduction invalide")
        accuracy = (logits.argmax(-1) == self.hy).sum().item() / (self.hy != -100).sum().item()
        s = self.state
        s.update(validation=loss, accuracy=accuracy)
        if "best" not in s or loss < s["best"]["validation"]:
            s["best"] = dict(step=s["step"], validation=loss, accuracy=accuracy,
                             belief={k: v.detach().cpu().clone() for k, v in self.model.state_dict().items()})
            self.run.publish_deduction = True

    def update(self, public, targets):
        # Les lignes de contrat et les cartes déjà visibles n'ont pas de cible.
        valid = (targets != -100).any(axis=1)
        if valid.any():
            x = torch.as_tensor(public[valid], dtype=torch.float32, device=self.device)
            y = torch.as_tensor(targets[valid], dtype=torch.long, device=self.device)
            for features, labels in zip(x.split(1024), y.split(1024), strict=True):
                loss = F.cross_entropy(self.model(features).flatten(0, 1), labels.flatten())
                self.opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1., error_if_nonfinite=True)
                self.opt.step()
            self.state["step"] += 1
            self.state["positions"] += len(x)
            self.validate()
            self.capture()
        s = self.state
        return dict(lots_deduction=s["step"], vues_deduction=s["positions"],
                    precision_deduction=s["accuracy"], perte_deduction=s["validation"],
                    record_deduction=s["best"]["validation"])
