import random

import pytest

from jass_chibre import PROFILES, GameState
from jass_chibre.actions import CARD_ID, apply_action, legal_actions
from jass_chibre.endgame import distributions, improve, values


def make_end(seed, name, turn=24):
    rng = random.Random(seed)
    deal = GameState(PROFILES[name]).start_deal(seed=seed)
    while deal.trump is None or 4*len(deal.completed_tricks) + len(deal.current_trick) < turn:
        apply_action(deal, rng.choice(legal_actions(deal.view_for(deal.actor, (0, 0)))))
    return deal


@pytest.mark.parametrize("name", list(PROFILES))
def test_search_keeps_true_distribution_and_never_reads_it(name):
    for n in range(10):
        deal = make_end(10*n+1, name, 24 + n % 7)
        p = deal.actor
        actual = tuple(sum(1 << CARD_ID[c] for c in deal.hands[s]) for s in range(4))
        public = deal.view_for(p, (14, 19))
        possible = list(distributions(public))
        assert actual in possible and len(possible) == len(set(possible))
        scores = values(public, 3)
        assert set(scores) == set(legal_actions(public))
        if n == 1:
            # Un échange des mains secrètes ne change ni les mondes échantillonnés, ni les scores.
            a, b = (p+1) % 4, (p+3) % 4
            deal.hands[a], deal.hands[b] = deal.hands[b], deal.hands[a]
            assert scores == values(deal.view_for(p, (14, 19)), 3)


def test_exact_last_trick_and_limits():
    d = make_end(123, "tournoi", 34)
    p = d.actor
    v = d.view_for(p, (0, 0))
    a = legal_actions(v)[0]
    assert improve(v, a, 10) == a
    scores = values(v, 8)
    while not d.finished:
        d.play_card(d.actor, d.hands[d.actor][0])
    last = d.completed_tricks[-1]
    assert scores[a] == last.points * (1 if last.winner % 2 == p % 2 else -1)
    d = make_end(50, "romand", 4)
    with pytest.raises(ValueError):
        values(d.view_for(d.actor, (0, 0)), 0)
    with pytest.raises(ValueError):
        list(distributions(d.view_for(d.actor, (0, 0))))
