import random

import numpy as np
import pytest

from jass_chibre.actions import CARD_ID, CARDS, apply_action, legal_actions
from jass_chibre.endgame import distributions, values
from jass_chibre.engine import GameState
from jass_chibre.fast_features import encoder
from jass_chibre.native import library, mask
from jass_chibre.options import PROFILES
from jass_chibre.search import allocations, exact, sample


def test_allocations_weight_completions_and_impossible_branches():
    a, b, c = CARDS[:3]
    allowed = {a: (1, 2), b: (1, 2), c: (2, 3)}
    weights = np.ones((36, 4))
    weights[CARD_ID[a], 2] = 4
    stream = allocations([a, b, c], allowed, [0, 1, 1, 1], random.Random(17), weights)
    draws = [next(stream) for _ in range(2000)]
    assert all(sorted(s) == [1, 2, 3] and s[2] == 3 for s in draws)
    assert 0.76 < sum(s[0] == 2 for s in draws) / len(draws) < 0.84
    assert not list(allocations([a], allowed, [0, 0, 0, 1], random.Random(1)))


def test_forced_distribution_after_a_discard():
    d = GameState(PROFILES["tournoi"]).start_deal(seed=35)
    apply_action(d, 40)
    rng = random.Random(32)
    for _ in range(20):
        v = d.view_for(d.actor, (0, 0))
        apply_action(d, rng.choice(legal_actions(v)))
    v = d.view_for(d.actor, (0, 0))
    draws = sample(v, 32)
    assert len(draws) == 32
    assert draws == sample(v, 32)
    from jass_chibre.engine import DealState
    from jass_chibre.search import unpack

    for w in draws:
        hands = {i: unpack(h) for i, h in enumerate(w)}
        for t in v.history:
            for player, card in t.plays:
                hands[player].append(card)
        game = DealState(hands, v.dealer_starter, chooser=v.dealer_starter, options=v.options)
        apply_action(game, 40)
        for t in v.history:
            for player, card in t.plays:
                assert game.actor == player
                apply_action(game, CARD_ID[card])
        from dataclasses import replace

        assert game.view_for(game.actor, (0, 0)) == replace(v, hand=tuple(unpack(w[v.player])))


@pytest.mark.parametrize("name", PROFILES)
def test_view_only(name):
    rng = random.Random(79)
    for i in range(6):
        d = GameState(PROFILES[name]).start_deal(seed=182 + i)
        apply_action(d, 36 + i % len(d.options.contracts))
        while not d.finished:
            v = d.view_for(d.actor, (0, 0))
            if len(v.history) in (0, 2, 4, 5) and len(v.current_trick) == i % 4:
                draws = sample(v, 4)
                for w in draws:
                    assert w[v.player] == mask(v.hand)
                    assert [h.bit_count() for h in w] == [len(d.hands[j]) for j in range(4)]
                    assert sum(w) == sum(mask(h) for h in d.hands.values())
                    assert all(not w[j] & w[k] for j in range(4) for k in range(j))
                    for a in v.revealed_announcements:
                        assert not mask(a.cards) & ~(
                            w[a.player]
                            | mask(c for t in v.history for s, c in t.plays if s == a.player)
                            | mask(c for s, c in v.current_trick if s == a.player)
                        )
                if not v.history and not v.current_trick:
                    assert draws
            apply_action(d, rng.choice(legal_actions(v)))


@pytest.mark.skipif(library() is None, reason="Bibliothèque facultative")
def test_solver():
    rng = random.Random(55)
    for i in range(24):
        d = GameState(tuple(PROFILES.values())[i % 6]).start_deal(seed=i)
        apply_action(d, 36 + (i // 2) % len(d.options.contracts))
        for _ in range(24 + i % 8):
            apply_action(d, rng.choice(legal_actions(d.view_for(d.actor, (0, 0)))))
        v = d.view_for(d.actor, (0, 0))
        legal = legal_actions(v)
        worlds = list(distributions(v))
        assert worlds
        if len(worlds) <= 128:
            scores = values(v, 128)
            np.testing.assert_allclose(exact(v, worlds, legal).mean(0), [scores[a] for a in legal])


@pytest.mark.skipif(library() is None, reason="Bibliothèque facultative")
def test_replay():
    from scripts.validate_native import validate

    validate(120, features=encoder() is not None)


@pytest.mark.skipif(encoder() is None, reason="Encodeur C++ facultatif")
def test_identical_learning_batch(tmp_path, monkeypatch):
    import torch

    from jass_chibre.checkpoints import Run, Stop
    from jass_chibre.learning import learn

    def train(name):
        run = Run(tmp_path / name, device="cpu", seed=609, hidden=32)
        learn(run, Stop(), profiles=PROFILES, deals=36, parallel=12, stage=6, gate=0)
        return run

    monkeypatch.setenv("JASS_ENCODE_PYTHON", "1")
    reference = train("python")
    monkeypatch.delenv("JASS_ENCODE_PYTHON")
    fast = train("cpp")
    assert reference.meta["lanes"] == fast.meta["lanes"]
    assert reference.meta["step"] == fast.meta["step"]
    for a, b in zip(reference.model.parameters(), fast.model.parameters(), strict=True):
        assert torch.equal(a, b)
