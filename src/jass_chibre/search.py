"""Recherche sur mains possibles. Seule l'observation publique entre ici."""

import ctypes as ct
import random
from copy import copy

import numpy as np

from .actions import BID, CARD_ID, CARDS, CONTRACTS, PASS, apply_action, legal_actions
from .endgame import distributions, improve
from .engine import DealState
from .fast_features import encode_batch
from .features import encode
from .native import flags, library, mask
from .rules import detect_announcements, legal_cards


def public_plays(v):
    return [p for t in v.history for p in t.plays] + list(v.current_trick)


def allocations(cards, allowed, missing, rng, likelihood=None):
    """Tirages à effectifs exacts. Chaque branche pèse la masse de toutes ses continuations."""
    choices = [
        [(s, float(likelihood[CARD_ID[c], s]) if likelihood is not None else 1.0) for s in allowed[c]] for c in cards
    ]
    transitions = {}

    def mass(counts):
        if counts in transitions:
            return transitions[counts][0]
        i = len(cards) - sum(counts)
        if i == len(cards):
            return 1.0
        total = 0.0
        options = []
        for seat, prob in choices[i]:
            if counts[seat]:
                rest = counts[:seat] + (counts[seat] - 1,) + counts[seat + 1 :]
                weight = prob * mass(rest)
                if weight:
                    total += weight
                    options.append((total, seat, rest))
        transitions[counts] = (total, options)
        return total

    start = tuple(missing)
    total = mass(start)
    mass = None  # Rompre le cycle de références de la fonction récursive.
    if not total:
        return
    while True:
        counts = start
        seats = []
        for _ in cards:
            total, options = transitions[counts]
            target = rng.random() * total
            for limit, seat, rest in options:
                if target < limit or limit == total:
                    seats.append(seat)
                    counts = rest
                    break
        yield seats


def sample(v, n, likelihood=None):
    """Conditionner les tirages sur les obligations puis vérifier les annonces complètes."""
    past = public_plays(v)
    rng = random.Random(bytes([v.player, CONTRACTS.index(v.trump), *(CARD_ID[c] for _, c in past)]))
    if len(v.history) >= 6:
        worlds = list(distributions(v))
        return rng.sample(worlds, min(n, len(worlds)))
    hands = [[] for _ in range(4)]
    played = [[] for _ in range(4)]
    hands[v.player].extend(v.hand)
    unseen = set(CARDS) - set(v.hand)
    must = [[] for _ in range(4)]
    for i, (s, c) in enumerate(past):
        unseen.remove(c)
        played[s].append(c)
        if i % 4:
            must[s].append((c, [p[1] for p in past[i - i % 4 : i]]))
    shown = [set() for _ in range(4)]
    for a in v.revealed_announcements:
        shown[a.player].add(mask(a.cards))
        for c in a.cards:
            if c in unseen:
                hands[a.player].append(c)
                unseen.remove(c)
    missing = [9 - len(h) - len(p) for h, p in zip(hands, played, strict=True)]
    allowed = {
        c: tuple(
            s
            for s in range(4)
            if missing[s] and all(pc in legal_cards([c, pc], tr, v.trump, v.options) for pc, tr in must[s])
        )
        for c in unseen
    }
    cards = sorted(unseen, key=lambda c: (len(allowed[c]), CARD_ID[c]))
    bases = list(map(mask, hands))
    worlds = []
    for attempt, seats in enumerate(allocations(cards, allowed, missing, rng, likelihood)):
        if attempt >= n * 100:
            break
        m = bases.copy()
        for c, s in zip(cards, seats, strict=True):
            m[s] |= 1 << CARD_ID[c]
        if v.options.announcements and any(
            {mask(a.cards) for a in detect_announcements(unpack(m[s]) + played[s], s)} != shown[s]
            for s in range(4)
            if played[s] and s != v.player
        ):
            continue
        worlds.append(tuple(m))
        if len(worlds) == n:
            break
    return worlds


def unpack(m):
    return [c for i, c in enumerate(CARDS) if m >> i & 1]


def position(v):
    wins = {t.winner % 2 for t in v.history}
    sweep = next(iter(wins)) if len(wins) == 1 else -1 if wins else 2
    tr = [CARD_ID[c] for _, c in v.current_trick]
    return [CONTRACTS.index(v.trump), *flags(v.options), v.player, sweep, len(tr), *tr, *([0] * (3 - len(tr)))]


def solve(rows, threads=3):
    dll = library()
    if dll is None:
        raise RuntimeError("Compiler native/ dans build/v2")
    hands = np.ascontiguousarray([h for h, _ in rows], np.uint64)
    args = np.ascontiguousarray([a for _, a in rows], np.int32)
    if hands.shape != (len(rows), 4) or args.shape != (len(rows), 11):
        raise ValueError("État invalide")
    result = np.empty(len(rows), np.int32)
    fn = dll.solve_v2
    fn.argtypes = [ct.c_void_p] * 3 + [ct.c_int, ct.c_int]
    fn.restype = None
    fn(hands.ctypes.data, args.ctypes.data, result.ctypes.data, len(rows), max(1, threads))
    return result


def exact(v, worlds, actions, threads=3):
    args = position(v)
    rows = [(w, [*args, a]) for w in worlds for a in actions]
    return solve(rows, threads).reshape(len(worlds), len(actions)) * (-1 if v.player % 2 else 1)


def ownership(v, model):
    """Probabilités tempérées en sièges absolus, estimées depuis la seule vue du joueur."""
    import torch

    belief = getattr(model, "belief", None)
    if belief is None:
        return None
    with torch.inference_mode():
        x = torch.from_numpy(encode(v)[0][None, :])
        prob = (belief(x)[0] * 0.65).softmax(-1).numpy()
    out = np.zeros((36, 4))
    for offset in range(1, 4):
        out[:, (v.player - offset) % 4] = prob[:, offset - 1].clip(1e-6)
    return out


def replay(v, worlds, model, likelihood=None):
    """Rejouer les historiques publics et pondérer les choix observés avec le réseau."""
    import torch

    from .network import tensors

    games = []
    observations = []
    indices = []
    past = public_plays(v)
    bids = ([PASS] if v.chibred_by is not None else []) + [BID + CONTRACTS.index(v.trump)]
    for j, w in enumerate(worlds):
        hands = {i: unpack(h) for i, h in enumerate(w)}
        for s, c in past:
            hands[s].append(c)
        d = DealState(hands, v.dealer_starter, chooser=v.dealer_starter, options=v.options)
        for act in bids + [CARD_ID[c] for _, c in past]:
            if d.actor != v.player:
                obs = d.view_for(d.actor, v.score)
                legal = legal_actions(obs)
                if len(legal) > 1:
                    observations.append((obs, legal))
                    indices.append((j, act))
            apply_action(d, act)
        games.append(d)
    weights = np.zeros(len(games))
    if observations:
        with torch.inference_mode():
            x, m = encode_batch(observations)
            logits, _ = model(*tensors(x, m, next(model.parameters()).device))
            lp = logits.log_softmax(1).cpu().numpy()
        for i, (j, act) in enumerate(indices):
            strength = (0.25 if act >= BID else 0.10) if likelihood is not None else (0.45 if act >= BID else 0.18)
            weights[j] += max(-5, float(lp[i, act])) * strength
    # En fin de donne l'énumération est uniforme. Ailleurs la possession
    # est déjà intégrée au tirage et ne doit pas être comptée deux fois.
    if likelihood is not None and len(v.history) >= 6:
        logprob = np.log(likelihood.clip(1e-6))
        for j, w in enumerate(worlds):
            for seat, hand in enumerate(w):
                if seat != v.player:
                    weights[j] += sum(float(logprob[CARD_ID[c], seat]) for c in unpack(hand))
    return games, np.exp(weights - weights.max())


def rollout(v, games, actions, model, threads):
    from .network import predict_arrays

    batch = []
    for game in games:
        for act in actions:
            d = copy(game)
            for attr in (
                "current_trick",
                "completed_tricks",
                "revealed_players",
                "revealed_announcements",
                "trick_points_by_team",
                "trick_wins_by_team",
                "ordinary_announcement_points_by_team",
                "revealed_stoeck",
                "stoeck_points_by_team",
            ):
                setattr(d, attr, getattr(game, attr).copy())
            d.hands = {s: h.copy() for s, h in game.hands.items()}
            apply_action(d, act)
            batch.append(d)
    while len(batch[0].completed_tricks) < 4:
        views = [d.view_for(d.actor, v.score) for d in batch]
        x, masks = encode_batch([(obs, legal_actions(obs)) for obs in views])
        chosen = predict_arrays(model, x, masks, next(model.parameters()).device, actions_only=True)[0]
        for d, a in zip(batch, chosen, strict=True):
            apply_action(d, int(a))
    rows = [([mask(d.hands[s]) for s in range(4)], [*position(d.view_for(d.actor, v.score)), -1]) for d in batch]
    scores = solve(rows, threads)
    for i, d in enumerate(batch):
        scores[i] += d.trick_points_by_team[0] - d.trick_points_by_team[1]
    return scores.reshape(len(games), len(actions)) * (-1 if v.player % 2 else 1)


def search(v, model, n=16, threads=3):
    if v.trump is None:
        raise ValueError("Contrat requis")
    if not 1 <= n <= 128:
        raise ValueError("1 à 128 tirages")
    actions = legal_actions(v)
    likelihood = ownership(v, model)
    worlds = sample(v, n, likelihood)
    if not worlds:
        return {}
    games, weights = replay(v, worlds, model, likelihood)
    matrix = exact(v, worlds, actions, threads) if len(v.history) >= 4 else rollout(v, games, actions, model, threads)
    return dict(zip(actions, np.average(matrix, axis=0, weights=weights).tolist(), strict=True))


def refine(v, model, baseline, n=16, threads=3):
    """Affiner le coup du réseau, qu'il ait été calculé seul ou par lot."""
    if v.trump is None:
        return baseline
    if library() is None:
        return improve(v, baseline, n)
    scores = search(v, model, n, threads)
    if not scores:
        return improve(v, baseline, n)
    best = max(scores, key=scores.get)
    return best if scores[best] - scores[baseline] > (4 if len(v.history) < 4 else 0.5) else baseline


def choose(v, ai, n=16, threads=3):
    legal = legal_actions(v)
    if len(legal) == 1:
        return legal[0]
    return refine(v, ai.model, ai(v), n, threads)
