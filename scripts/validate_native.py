"""Rejouer chaque donne sur le code natif et échouer au premier écart."""

import argparse
import random
from time import perf_counter

import numpy as np

from jass_chibre.actions import CONTRACTS, apply_action, legal_actions
from jass_chibre.engine import GameState
from jass_chibre.fast_features import encode_batch
from jass_chibre.features import encode
from jass_chibre.native import flags, library, mask
from jass_chibre.options import PROFILES


def reference(i, observations=None):
    r = random.Random(93410000 + i)
    opt = tuple(PROFILES.values())[i % len(PROFILES)]
    d = GameState(opt).start_deal(seed=i)
    score = (i * 137 % opt.target_score, i * 251 % opt.target_score)

    def observe():
        v = d.view_for(d.actor, score)
        legal = legal_actions(v)
        if observations is not None:
            observations.append((v, legal))
        return legal

    observe()
    if opt.chibre and r.randrange(2):
        apply_action(d, 42)
        observe()
    trump = r.choice(opt.contracts)
    index = CONTRACTS.index(trump)
    apply_action(d, 36 + index)
    inp = [
        *(mask(h) for h in (d.hands[p] for p in range(4))),
        d.actor,
        index,
        *flags(opt),
        opt.multiplier(trump),
        int(opt.announcements),
        int(opt.stoeck),
    ]
    out = []
    while not d.finished:
        legal = observe()
        out.append(sum(1 << x for x in legal))
        act = r.choice(legal)
        inp.append(act)
        apply_action(d, act)
    out.extend(t.winner for t in d.completed_tricks)
    out.extend(t.points for t in d.completed_tricks)
    out.extend(sum(a.points for a in d.revealed_announcements if a.player == p) for p in range(4))
    out.extend(d.stoeck_points_by_team.values())
    out.extend(d.deal_points_by_team.values())
    return inp, out


def validate(n, features=False):
    dll = library()
    if not dll or n < 1:
        raise RuntimeError("Compiler native/ et fournir un nombre de donnes positif")
    elapsed = 0.0
    decisions = 0
    block = 32 if features else 1024
    for start in range(0, n, block):
        rows = [] if features else None
        a, b = zip(*(reference(i, rows) for i in range(start, min(n, start + block))), strict=True)
        if features:
            actual = encode_batch(rows, native_only=True)
            expected_arrays = map(np.stack, zip(*(encode(*row) for row in rows), strict=True))
            for matrix, ref in zip(actual, expected_arrays, strict=True):
                if not np.array_equal(matrix, ref):
                    j, k = np.argwhere(matrix != ref)[0]
                    raise AssertionError((decisions + j, k, matrix[j, k], ref[j, k]))
            decisions += len(rows)
        inp, expected = np.array(a, np.uint64), np.array(b, np.uint64)
        assert inp.shape == (len(a), 48) and expected.shape == (len(a), 62)
        out = np.zeros_like(expected)
        t = perf_counter()
        dll.replay_v2(inp.ctypes.data, out.ctypes.data, len(a))
        elapsed += perf_counter() - t
        if not np.array_equal(out, expected):
            j, k = np.argwhere(out != expected)[0]
            raise AssertionError((start + j, k, out[j, k], expected[j, k]))
        if start % 20480 == 0:
            print(start + len(a), flush=True)
    print(f"{n} donnes identiques, {36 * n} décisions, rejeu C++ seul {elapsed:.3f} s")
    if features:
        print(f"{decisions} vues et masques identiques, enchères comprises")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--donnes", type=int, default=100000)
    parser.add_argument("--encodage", action="store_true")
    args = parser.parse_args()
    validate(args.donnes, args.encodage)
