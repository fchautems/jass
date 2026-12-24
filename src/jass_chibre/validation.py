"""Validation reproductible, sans dépendance ML."""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from time import perf_counter

from .engine import GameState
from .model import Team, TrumpChoice
from .options import PROFILES
from .rules import build_deck


def validate(count: int = 10000, seed: int = 42, oracle=None) -> dict:
    if count < 1:
        raise ValueError("Nombre de donnes positif requis")
    rng = random.Random(seed)
    deck = set(build_deck())
    contracts, profiles = Counter(), Counter()
    passes = 0
    start = perf_counter()
    for i in range(count):
        name = "tournoi" if oracle else tuple(PROFILES)[i % len(PROFILES)]
        options = PROFILES[name]
        profiles[name] += 1
        game = GameState(options)
        deal = game.start_deal(seed=rng.getrandbits(64))
        if options.chibre and rng.randrange(2):
            deal.choose_trump(deal.actor, TrumpChoice.pass_to_partner())
            passes += 1
        contract = rng.choice(options.contracts)
        contracts[contract.value] += 1
        deal.choose_trump(deal.actor, TrumpChoice.direct(contract))
        for turn in range(36):
            actor = deal.actor
            legal = deal.legal_cards_for(actor)
            assert legal and set(legal).issubset(deal.hands[actor]), (i, turn)
            if oracle:
                oracle(deal, legal)
            deal.play_card(actor, rng.choice(legal))
            assert deal.finished == (turn == 35)
        assert not any(deal.hands.values())
        assert {card for t in deal.completed_tricks for _, card in t.plays} == deck
        assert sum(t.points for t in deal.completed_tricks) == 157
        assert sum(deal.trick_points_by_team.values()) == 157
        assert sum(deal.trick_wins_by_team.values()) == 9
        assert len(deal.completed_tricks) == 9 and deal.actor is None
        for team in Team:
            total = sum(t.points for t in deal.completed_tricks if t.winner % 2 == team)
            if all(t.winner % 2 == team for t in deal.completed_tricks):
                total += options.match_bonus
            if deal.announcement_winning_team == team:
                total += sum(a.points for a in deal.revealed_announcements if a.player % 2 == team)
            total += sum(20 for p in deal.revealed_stoeck if p % 2 == team)
            assert deal.deal_points_by_team[team] == total * options.multiplier(contract)
        game.finish_deal_if_done()
        game.finish_deal_if_done()
        assert game.score == deal.deal_points_by_team
        assert game.next_dealer_starter == (deal.dealer_starter - 1) % 4
    return dict(donnes=count, cartes=36*count, chibres=passes, profils=profiles, contrats=contracts,
                graine=seed, secondes=round(perf_counter()-start, 3))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Exécuter sans -O pour vérifier les assertions.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--donnes", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(validate(args.donnes, args.seed), ensure_ascii=False))
