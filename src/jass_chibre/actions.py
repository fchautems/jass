"""Codage stable commun à l'interface, aux relectures et à l'apprentissage."""
from __future__ import annotations

from .engine import DealState, PlayerView
from .model import CONTRACTS, Card, Rank, TrumpChoice
from .rules import legal_cards

CARDS = tuple(Card(suit, rank) for suit in CONTRACTS[:4] for rank in reversed(Rank))
CARD_ID = {card: i for i, card in enumerate(CARDS)}
CARD_NAMES = tuple(s + r for s in "DHSC" for r in ("A", "K", "Q", "J", "10", "9", "8", "7", "6"))
CARD_BY_NAME = dict(zip(CARD_NAMES, CARDS, strict=False))
BID = 36
PASS = BID + len(CONTRACTS)
N_ACTIONS = PASS + 1


def legal_actions(view: PlayerView) -> tuple[int, ...]:
    if view.trump is None:
        choices = tuple(BID + CONTRACTS.index(c) for c in view.options.contracts)
        return choices + ((PASS,) if view.options.chibre and view.chibred_by is None else ())
    cards = legal_cards(view.hand, tuple(c for _, c in view.current_trick), view.trump, view.options)
    return tuple(sorted(CARD_ID[c] for c in cards))


def apply_action(deal: DealState, action: int) -> None:
    player = deal.actor
    if player is None or not 0 <= action < N_ACTIONS:
        raise ValueError("Action invalide ou donne terminée")
    if action < BID:
        deal.play_card(player, CARDS[action])
    elif action == PASS:
        deal.choose_trump(player, TrumpChoice.pass_to_partner())
    else:
        deal.choose_trump(player, TrumpChoice.direct(CONTRACTS[action - BID]))
