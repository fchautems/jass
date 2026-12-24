"""Contrôle de développement facultatif avec l'oracle externe jass-kit 2.0.5."""
import argparse
import json

import numpy as np
from jass.game.rule_schieber import RuleSchieber

from jass_chibre.actions import CARD_ID, CONTRACTS, CARDS
from jass_chibre.rules import card_strength
from jass_chibre.validation import validate

rule = RuleSchieber()
differences = 0


def compare(deal, legal):
    hand = np.zeros(36, dtype=np.int32)
    hand[[CARD_ID[c] for c in deal.hands[deal.actor]]] = 1
    played = [CARD_ID[c] for _, c in deal.current_trick]
    trump = CONTRACTS.index(deal.trump)
    mask = rule.get_valid_cards(hand, np.array(played + [-1] * (4 - len(played))), len(played), trump)
    ours = {CARD_ID[c] for c in legal}
    extra = set(np.flatnonzero(mask)) - ours
    assert ours.issubset(set(np.flatnonzero(mask)))
    if extra:
        # La v2.0.5 peut autoriser une carte intermédiaire après deux coupes.
        global differences
        cuts = [c for _, c in deal.current_trick if c.suit == deal.trump]
        assert len(played) == 3 and len(cuts) == 2 and CARDS[played[0]].suit != deal.trump
        lo, hi = sorted(card_strength(c, deal.trump) for c in cuts)
        assert all(CARDS[i].suit == deal.trump and lo < card_strength(CARDS[i], deal.trump) < hi
                   for i in extra)
        differences += 1
    if len(played) == 3:
        from jass_chibre.rules import determine_trick_winner, trick_points
        for card in legal:
            cards = [c for _, c in deal.current_trick] + [card]
            ids = np.array(played + [CARD_ID[card]])
            first = deal.current_leader
            last = len(deal.completed_tricks) == 8
            assert rule.calc_winner(ids, first, trump) == determine_trick_winner(first, cards, deal.trump)
            assert rule.calc_points(ids, last, trump) == trick_points(cards, deal.trump, last)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Retirer -O")
    parser = argparse.ArgumentParser()
    parser.add_argument("--donnes", type=int, default=1000)
    print(json.dumps(validate(parser.parse_args().donnes, oracle=compare)))
    print("Divergences après deux coupes", differences)
