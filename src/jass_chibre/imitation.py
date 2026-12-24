"""Imitation supervisée par blocs, reprise au mini-lot près."""
from __future__ import annotations

import time

import numpy as np
import torch
from torch.nn import functional as F

from .actions import BID
from .dataset import current_dataset, read_shard
from .network import tensors


def _order(length, seed, epoch, shard):
    return np.random.default_rng([seed, epoch, shard]).permutation(length)


@torch.inference_mode()
def accuracy(model, data, split, device, batch=1024, stop=None):
    folder, manifest = data
    counts = np.zeros((2, 3), dtype=np.float64)
    model.eval()
    for block in manifest["files"][split]:
        if stop:
            return None
        x, masks, labels = read_shard(folder, block)
        for i in range(0, len(labels), batch):
            sl = slice(i, i + batch)
            logits, _ = model(*tensors(x[sl], masks[sl], device))
            y = torch.as_tensor(labels[sl], device=device)
            losses = F.cross_entropy(logits, y, reduction="none").cpu().numpy()
            hits = logits.argmax(-1).cpu().numpy() == labels[sl]
            for j, where in enumerate((labels[sl] < BID, labels[sl] >= BID)):
                counts[j] += (where.sum(), hits[where].sum(), losses[where].sum())
    return {name: {"n": int(n), "precision": correct/n if n else None, "perte": loss/n if n else None}
            for name, (n, correct, loss) in zip(("carte", "atout"), counts, strict=True)}


def pretrain(run, root, stop, *, epochs=4, batch=256, lr=0.002, save_every=30, resume=False):
    data = current_dataset(root)
    folder, manifest = data
    m = run.meta
    if epochs < 1 or batch < 1:
        raise ValueError("Époques et taille de lot strictement positives requises")
    if m["phase"] == "rl":
        raise ValueError("Ce modèle est déjà en RL. Choisir un autre dossier pour une nouvelle imitation.")
    if m["phase"] == "initial":
        run.new_optimizer(lr)
        m.update(phase="imitation", dataset=manifest["id"], batch=batch, target=epochs, best_loss=None)
        run.event("corpus", id=manifest["id"], sources=manifest["sources"])
        run.save()
    elif m["dataset"] != manifest["id"]:
        raise ValueError("Le corpus a changé. Restaurer le corpus initial ou sélectionner un autre entraînement.")
    elif m["epoch"] >= m["target"] and not resume:
        m["target"] += epochs
    blocks = manifest["files"]["train"]
    while m["epoch"] < m["target"] and not stop:
        m["phase"] = "imitation"
        epoch = m["epoch"]
        indices = _order(len(blocks), m["seed"], epoch, 0)
        start, before = time.monotonic(), m["examples"]
        loss_sum = n = 0
        run.model.train()
        while m["shard"] < len(indices) and not stop:
            idx = int(indices[m["shard"]])
            x, mask, y = read_shard(folder, blocks[idx])
            order = _order(len(y), m["seed"], epoch, idx + 1)
            while m["pos"] < len(order) and not stop:
                subset = order[m["pos"]:m["pos"] + m["batch"]]
                target = torch.as_tensor(y[subset], device=run.device)
                logits, _ = run.model(*tensors(x[subset], mask[subset], run.device))
                # L'atout ne représente qu'une ou deux décisions par donne.
                weight = torch.where(target >= BID, 4.0, 1.0)
                loss = (F.cross_entropy(logits, target, reduction="none") * weight).sum() / weight.sum()
                run.step(loss)
                loss_sum += loss.detach().item() * len(subset)
                n += len(subset)
                m["pos"] += len(subset)
                m["examples"] += len(subset)
                run.maybe_save(save_every)
            if m["pos"] == len(order):
                m["pos"] = 0
                m["shard"] += 1
        if stop:
            break
        elapsed = max(1e-6, time.monotonic() - start)
        report = accuracy(run.model, data, "validation", run.device, stop=stop)
        if report is None:
            break
        m.update(epoch=epoch+1, shard=0, pos=0)
        losses = [r["perte"] for r in report.values() if r["n"]]
        if losses and (m["best_loss"] is None or np.mean(losses) < m["best_loss"]):
            m["best_loss"] = float(np.mean(losses))
            run.export("imitation-best.pt")
        line = run.event("imitation", epoque=epoch+1, perte=loss_sum/n if n else None, validation=report,
                         exemples_s=round((m["examples"]-before)/elapsed, 1))
        print(line, flush=True)
        run.save()
    if m["epoch"] >= m["target"]:
        m["phase"] = "imitee"
        run.export("imitation.pt")
    run.save()
    return m
