"""PPO sur des donnes complètes. Les deux partenaires optimisent le même retour terminal."""
from __future__ import annotations

import multiprocessing as mp
import signal
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext

import numpy as np
import torch
from torch.nn import functional as F

from .actions import BID
from .arena import LEARNER, rollout
from .evaluation import Benchmark, can_promote, evaluate
from .network import JassNet, load_model, tensors
from .options import GameOptions


def _cpu_init():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    torch.set_num_threads(1)


def _pack(model):
    if model is None:
        return None
    return model.hidden, {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}


def _unpack(payload):
    if payload is None:
        return None
    hidden, params = payload
    model = JassNet(hidden)
    model.load_state_dict({k: torch.from_numpy(v) for k, v in params.items()})
    return model.eval()


def _worker(jobs, current, other, seed, deduction):
    return rollout(jobs, _unpack(current), _unpack(other), "cpu", seed, deduction=deduction)


def collect(run, jobs, opponent, pool, workers, *, deduction=False):
    run.model.eval()
    if pool is None:
        return rollout(jobs, run.model, opponent, run.device, run.rng.getrandbits(63), deduction=deduction)
    width = (len(jobs) + workers - 1) // workers
    current, old = _pack(run.model), _pack(opponent)
    futures = [pool.submit(_worker, jobs[i:i+width], current, old, run.rng.getrandbits(63), deduction)
               for i in range(0, len(jobs), width)]
    outputs = [f.result() for f in futures]
    parts = [arrays for arrays, _ in outputs if arrays]
    arrays = tuple(np.concatenate(items) for items in zip(*parts, strict=True)) if parts else ()
    return arrays, [state for _, states in outputs for state in states]


def update(run, arrays, epochs, minibatch):
    x, mask, actions, old_logp, old_values, returns = arrays
    device = run.device
    x, mask = tensors(x, mask, device)
    actions = torch.as_tensor(actions, dtype=torch.long, device=device)
    old_logp, old_values, returns = (torch.as_tensor(a, dtype=torch.float32, device=device)
                                     for a in (old_logp, old_values, returns))
    advantage = returns - old_values
    for group in (actions < BID, actions >= BID):
        a = advantage[group]
        if len(a) >= 8:
            advantage[group] = (a - a.mean()) / a.std(unbiased=False).clamp_min(0.1)
    # Les décisions de contrat sont plus rares mais ont une forte influence sur les 36 poses.
    importance = torch.where(actions >= BID, 2.0, 1.0)
    metrics = []
    run.model.train()
    for _ in range(epochs):
        # Permutations générées sur CPU pour une reprise portable.
        permutation = torch.randperm(len(x), device="cpu").to(device)
        epoch_kl = []
        for idx in permutation.split(minibatch):
            logits, value = run.model(x[idx], mask[idx])
            lp = logits.log_softmax(-1)
            logp = lp.gather(1, actions[idx, None]).squeeze(1)
            entropy = -(lp.exp() * lp).sum(-1).mean()
            log_ratio = logp - old_logp[idx]
            ratio = log_ratio.exp()
            clipped = ratio.clamp(0.8, 1.2)
            policy = -torch.minimum(ratio * advantage[idx], clipped * advantage[idx])
            policy = (policy * importance[idx]).sum() / importance[idx].sum()
            value_loss = F.smooth_l1_loss(value, returns[idx])
            loss = policy + 0.5 * value_loss - 0.012 * entropy
            kl = (ratio - 1 - log_ratio).mean().detach()
            run.step(loss)
            epoch_kl.append(kl)
            metrics.append(torch.stack([loss.detach(), policy.detach(), value_loss.detach(), entropy.detach(), kl]))
        if torch.stack(epoch_kl).mean().item() > 0.025:
            break
    result = dict(zip(("perte", "politique", "valeur", "entropie", "kl"),
                      torch.stack(metrics).mean(0).tolist(), strict=True))
    result["decisions"] = len(x)
    result["atouts"] = int((actions >= BID).sum().item())
    return result


BENCHMARK_SEED = 60248931


def _new_generation(run, profiles, pairs, stop, benchmark):
    m = run.meta
    m["generation"] += 1
    generation = m["generation"]
    name = f"gen-{generation:06d}.pt"
    run.export(name)
    m["pool"].append(name)
    m["pool"] = m["pool"][-12:]
    m["next_generation"] += m["config"]["generation"]
    run.save()
    if pairs and not stop:
        # La référence protégée est jugée sur le profil prioritaire avec des graines hors entraînement.
        key = next(iter(profiles))
        report = evaluate(run.model, run.folder / "best.pt", profiles[key], pairs,
                          seed=70000000 + generation, device=run.device)
        promoted = can_promote(report)
        if promoted:
            run.export("best.pt")
            m["best"] = generation
        print(run.event("selection", profil=key, promotion=promoted, meilleur=m["best"], **report), flush=True)
        run.save()
        if not stop:
            fixed = benchmark.measure(run.model)
            run.event("repere", profil=key, contre="heuristique", modele=name, **fixed)


def _make_jobs(run, profiles, count, lane_count, old, fixed_lanes=False):
    m = run.meta
    jobs, keys = [], []
    unlocked = min(len(profiles), 1 + m["deals"] // m["config"]["stage"])
    available = list(profiles)[:unlocked]
    for i in range(count):
        lane = i if fixed_lanes else (m["deals"] + i) % lane_count
        profile = available[0] if len(available) == 1 or run.rng.random() < 0.5 else run.rng.choice(available[1:])
        key = f"{profile}/{lane}"
        score, starter = m["lanes"].get(key, ((0, 0), None))
        kind = run.rng.random()
        opponent = (LEARNER if kind < 0.50 else "ancien" if kind < 0.75 and old else
                    "heuristique" if kind < 0.93 else "aleatoire")
        policies = (LEARNER, opponent) if run.rng.randrange(2) else (opponent, LEARNER)
        jobs.append(dict(options=profiles[profile], seed=run.rng.getrandbits(63),
                         policies=policies, score=score, starter=starter))
        keys.append(key)
    return jobs, keys


def learn(run, stop, *, profiles=None, deals=None, games=None, workers=1, parallel=64, minibatch=512, deduction=None,
          epochs=3, lr=0.0003, stage=2048, generation=2048, gate=64, save_every=30):
    m = run.meta
    if (deals is not None and deals <= 0) or (games is not None and games <= 0):
        raise ValueError("Limite de donnes ou de parties strictement positive requise")
    if min(workers, parallel, minibatch, epochs, stage, generation) < 1 or gate < 0:
        raise ValueError("Paramètres de calcul invalides")
    if m["phase"] == "imitation":
        raise ValueError("Imitation interrompue. Utiliser la reprise avant de passer au RL.")
    if m["phase"] != "rl":
        if not profiles:
            raise ValueError("Au moins un profil requis")
        # Changement d'objectif explicite. L'état complet de l'imitation reste disponible.
        if m["phase"] == "imitee":
            from .network import read_state, save_atomic
            save_atomic(run.folder / "avant-rl.pt", read_state(run.path))
            if (run.folder / "imitation-best.pt").exists():
                run.model.load_state_dict(read_state(run.folder / "imitation-best.pt")["model"])
        run.new_optimizer(lr)
        m.update(phase="rl", next_generation=generation, pool=["gen-000000.pt"], best=0, games=0,
                 config={"profiles": {k: v.to_dict() for k, v in profiles.items()}, "parallel": parallel,
                         "minibatch": minibatch, "epochs": epochs, "stage": stage, "generation": generation,
                         "gate": gate, "workers": workers})
        run.export("gen-000000.pt")
        run.export("best.pt")
        run.save()
    cfg = m["config"]
    if deduction is not None:
        cfg["deduction"] = deduction
    auxiliary = None
    if cfg.get("deduction"):
        from .joint import JointBelief
        auxiliary = JointBelief(run)
        print(f"Jeu et déduction ensemble · {run.deduction['step']} lots de déduction déjà effectués", flush=True)
    profiles = {k: GameOptions(**v) for k, v in cfg["profiles"].items()}
    limit = m["deals"] + deals if deals else float("inf")
    target = m["games"] + games if games else float("inf")
    parallel = cfg["parallel"]
    pool_context = (ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn"),
                                        initializer=_cpu_init) if workers > 1 else nullcontext())
    opponent, old = None, None
    benchmark = Benchmark(run.folder, next(iter(profiles.values())), cfg["gate"], BENCHMARK_SEED, run.device)
    with pool_context as pool:
        while m["deals"] < limit and m["games"] < target and not stop:
            start = time.monotonic()
            count = min(parallel, limit - m["deals"], target - m["games"], m["next_generation"] - m["deals"])
            current_old = run.rng.choice(m["pool"])
            if current_old != old:
                opponent = load_model(run.folder / current_old, "cpu" if pool else run.device)
                old = current_old
            jobs, keys = _make_jobs(run, profiles, count, parallel, old, fixed_lanes=games is not None)
            arrays, states = collect(run, jobs, opponent, pool, workers, deduction=auxiliary is not None)
            collection = time.monotonic() - start
            if not arrays:
                raise RuntimeError("Aucune décision libre collectée")
            metrics = update(run, arrays[:6], cfg["epochs"], cfg["minibatch"])
            if auxiliary is not None:
                metrics.update(auxiliary.update(arrays[0], arrays[6]))
            m["lanes"].update(zip(keys, states, strict=True))
            m["deals"] += count
            m["games"] += sum(starter is None for _, starter in states)
            elapsed = max(time.monotonic() - start, 1e-6)
            metrics.update(parties=m["games"], donnes_s=round(count/elapsed, 2),
                           decisions_s=round(len(arrays[0])/elapsed, 1), collecte_s=round(collection, 3),
                           profils=dict(Counter(key.rsplit("/", 1)[0] for key in keys)), ancienne=old,
                           adversaires=dict(Counter(job["policies"][0] if job["policies"][1] == LEARNER
                                                     else job["policies"][1] for job in jobs)))
            print(run.event("rl", **metrics), flush=True)
            if m["deals"] >= m["next_generation"]:
                _new_generation(run, profiles, cfg["gate"], stop, benchmark)
            run.maybe_save(save_every)
    run.save()
    return m
