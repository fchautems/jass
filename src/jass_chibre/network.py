"""Acteur-critique partagé par les quatre places et les différents profils."""
from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .actions import N_ACTIONS
from .features import CARD_WIDTH, GLOBAL_WIDTH, SUIT_WIDTH, VERSION, WIDTH, encode


class JassNet(nn.Module):
    """Les couleurs utilisent les mêmes poids. Les multiplicateurs voyagent avec elles."""

    def __init__(self, hidden: int = 96):
        super().__init__()
        self.hidden = hidden
        self.suit = nn.Sequential(nn.Linear(SUIT_WIDTH, hidden), nn.LayerNorm(hidden), nn.SiLU(),
                                  nn.Linear(hidden, hidden), nn.SiLU())
        self.context = nn.Sequential(nn.Linear(2 * hidden + GLOBAL_WIDTH, hidden), nn.LayerNorm(hidden),
                                     nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU())
        self.join = nn.Sequential(nn.Linear(2 * hidden, hidden), nn.SiLU())
        self.card = nn.Linear(hidden, 9)
        self.local_card = nn.Sequential(nn.Linear(CARD_WIDTH, 32), nn.SiLU(), nn.Linear(32, 1))
        self.suit_bid = nn.Linear(hidden, 1)
        self.other_bids = nn.Linear(hidden, 3)
        self.value = nn.Linear(hidden, 1)

    def forward(self, x, mask):
        suits = x[:, :4*SUIT_WIDTH].reshape(-1, 4, SUIT_WIDTH)
        hand = self.suit(suits)
        context = self.context(torch.cat((hand.mean(1), hand.amax(1), x[:, -GLOBAL_WIDTH:]), dim=-1))
        joint = self.join(torch.cat((hand, context.unsqueeze(1).expand_as(hand)), dim=-1))
        local = suits[:, :, :9*CARD_WIDTH].reshape(-1, 36, CARD_WIDTH)
        cards = self.card(joint).flatten(1) + self.local_card(local).squeeze(-1)
        bids = torch.cat((self.suit_bid(joint).squeeze(-1), self.other_bids(context)), dim=-1)
        logits = torch.cat((cards, bids), dim=-1).float().masked_fill(~mask, -1e9)
        return logits, self.value(context).float().squeeze(-1)


def configure(device: str = "auto", threads: int = 2, seed: int = 42) -> torch.device:
    if device not in ("auto", "cpu", "cuda"):
        raise ValueError("Périphérique attendu parmi auto, cpu et cuda")
    torch.set_num_threads(max(1, threads))
    torch.manual_seed(seed)
    if device != "cpu":
        try:
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA indisponible")
            # Vérifier les noyaux effectivement exécutables, y compris sur Pascal.
            t = torch.ones((16, 16), device="cuda", requires_grad=True)
            (t @ t.T).mean().backward()
            if not math.isfinite(float(t.grad.norm())):
                raise RuntimeError("Test de calcul CUDA invalide")
            if torch.cuda.get_device_capability()[0] >= 8:
                torch.set_float32_matmul_precision("high")
            return torch.device("cuda")
        except (RuntimeError, AssertionError, OSError) as exc:
            if device == "cuda":
                raise RuntimeError(f"CUDA demandé mais inutilisable ({exc})") from exc
            print(f"Repli sur le processeur ({exc})")
    return torch.device("cpu")


def tensors(x, mask, device):
    return (torch.as_tensor(x, dtype=torch.float32, device=device),
            torch.as_tensor(mask, dtype=torch.bool, device=device))


@torch.inference_mode()
def predict(model, observations, device="cpu", rng=None, *, actions_only=False):
    """Un seul passage par lot, échantillonnage reproductible indépendant du GPU."""
    x, masks = map(np.stack, zip(*observations, strict=False))
    return predict_arrays(model, x, masks, device, rng, actions_only=actions_only)


@torch.inference_mode()
def predict_arrays(model, x, masks, device="cpu", rng=None, *, actions_only=False):
    logits, values = model(*tensors(x, masks, device))
    if actions_only and rng is None:
        return logits.argmax(dim=1).cpu().numpy(), None, None
    logp = logits.log_softmax(dim=1)
    if rng is None:
        actions = logits.argmax(dim=1)
    else:
        # Un seul retour GPU vers CPU, sans renvoyer les actions au GPU.
        size = logp.shape[1]
        packed = torch.cat((logp.exp(), logp, values[:, None]), dim=1).cpu().numpy()
        probs = packed[:, :size]
        # Tirage par CDF en double précision, y compris face à des probabilités très petites.
        cumulative = np.cumsum(probs, axis=1, dtype=np.float64)
        draws = rng.random((len(probs), 1)) * cumulative[:, -1:]
        actions = (cumulative <= draws).sum(axis=1)
        return actions, packed[np.arange(len(actions)), size + actions], packed[:, -1].copy()
    selected = logp.gather(1, actions[:, None]).squeeze(1)
    return actions.cpu().numpy(), selected.cpu().numpy(), values.cpu().numpy()


def save_atomic(path: Path, payload: dict):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("wb") as f:
            torch.save(payload, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_state(path: Path) -> dict:
    state = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(state, dict) or state.get("schema") != (VERSION, WIDTH, N_ACTIONS):
        raise ValueError("Ce modèle n’utilise pas la version courante des observations")
    return state


def weights(model: JassNet) -> dict:
    return {"schema": (VERSION, WIDTH, N_ACTIONS), "hidden": model.hidden,
            "model": {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}}


def load_model(path: Path, device="cpu"):
    state = read_state(path)
    # Le chargement d'un adversaire ne doit pas décaler la permutation des mini-lots.
    with torch.random.fork_rng(devices=[]):
        model = JassNet(state["hidden"])
    model.load_state_dict(state["model"])
    info = state.get("training", state)
    model.snapshot = {"generation": info.get("generation"), "donnes": info.get("deals"), "etape": info.get("step")}
    if not all(torch.isfinite(param).all() for param in model.parameters()):
        raise ValueError("Poids invalides")
    return model.to(device).eval()


class NeuralPlayer:
    def __init__(self, path: Path):
        torch.set_num_threads(1)
        self.model = load_model(path)

    def __call__(self, view):
        return int(predict(self.model, [encode(view)], actions_only=True)[0][0])
