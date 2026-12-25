import random

import numpy as np
import pytest

from jass_chibre.actions import apply_action, legal_actions
from jass_chibre.endgame import distributions, values
from jass_chibre.engine import GameState
from jass_chibre.native import library, mask
from jass_chibre.options import PROFILES
from jass_chibre.search import exact, sample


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

    validate(120)
