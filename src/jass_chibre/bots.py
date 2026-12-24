from __future__ import annotations

import random
from collections.abc import Sequence

from .actions import BID, CARD_ID, CARDS, CONTRACTS, PASS, legal_actions
from .engine import DealState, PlayerView
from .model import Card, NoTrump, Rank, Suit, TrumpChoice
from .rules import card_points, card_strength, determine_trick_winner


def choose_first_trump(deal: DealState, preferred_order: Sequence[Suit] | None = None) -> TrumpChoice:
    """Choisit un atout simple pour un bot.

    Le bot additionne les points de sa main par couleur si cette couleur devenait
    atout, puis choisit la meilleure couleur. C'est volontairement naïf: le but
    est de tester le moteur, pas de produire une IA forte.
    """
    if deal.chooser is None:
        raise ValueError("deal has no active chooser")
    order = tuple(preferred_order or (Suit.HEARTS, Suit.DIAMONDS, Suit.SPADES, Suit.CLUBS))
    hand = deal.hands[deal.chooser]
    best_suit = max(order, key=lambda suit: (_trump_potential(hand, suit), -order.index(suit)))
    return TrumpChoice.direct(best_suit)


def choose_first_legal_card(deal: DealState, player: int) -> Card:
    """Retourne une carte légale déterministe pour un bot de test.

    Stratégie: jouer la plus petite carte légale en points, puis en force. Cela
    permet de faire avancer une partie de manière prévisible.
    """
    if deal.trump is None:
        raise ValueError("trump must be chosen before a bot can play")
    legal = deal.legal_cards_for(player)
    if not legal:
        raise ValueError(f"player {player} has no legal cards")
    return min(legal, key=lambda card: (card_points(card, deal.trump), card_strength(card, deal.trump), card.suit.value, card.rank.value))


def play_bot_turn(deal: DealState) -> tuple[int, Card]:
    """Joue le tour du joueur courant avec le bot naïf et retourne le coup joué."""
    if deal.current_leader is None:
        raise ValueError("trump must be chosen before playing")
    player = deal.current_leader if not deal.current_trick else (deal.current_leader - len(deal.current_trick)) % 4
    card = choose_first_legal_card(deal, player)
    deal.play_card(player, card)
    return player, card


def _trump_potential(hand: list[Card], trump: Suit) -> int:
    return sum(card_points(card, trump) for card in hand) + sum(3 for card in hand if card.suit == trump)


BOT_NAMES = ("heuristique", "simple", "aleatoire")


def bot_action(view: PlayerView, kind: str, rng: random.Random, legal: tuple[int, ...] | None = None) -> int:
    """La politique ne reçoit que les informations publiques et la main du joueur."""
    actions = legal or legal_actions(view)
    if kind not in BOT_NAMES:
        raise ValueError(f"Bot inconnu {kind}")
    if kind == "aleatoire" or len(actions) == 1:
        return rng.choice(actions)
    if view.trump is None:
        if kind == "simple":
            return max(range(BID, BID + 4), key=lambda i: _trump_potential(view.hand, CONTRACTS[i - BID]))
        return _bid(view, actions)
    if kind == "simple":
        return min(actions, key=lambda i: (card_points(CARDS[i], view.trump), card_strength(CARDS[i], view.trump), i))
    return _play(view, actions)


def _bid(view: PlayerView, actions: tuple[int, ...]) -> int:
    def strength(action: int) -> float:
        if action == PASS:
            return 22.0
        mode = CONTRACTS[action - BID]
        if isinstance(mode, NoTrump):
            # Les longues bien gardées permettent de reprendre la main.
            score = 0
            for suit in Suit:
                ranks = {card_strength(c, mode) for c in view.hand if c.suit == suit}
                if 8 in ranks:
                    score += 7 + 5 * (7 in ranks) + 3 * (6 in ranks and 7 in ranks)
                elif 7 in ranks and len(ranks) >= 2:
                    score += 3
            return score
        ranks = {c.rank for c in view.hand if c.suit == mode}
        score = len(ranks) ** 2 + 10 * (Rank.JACK in ranks) + 6 * (Rank.NINE in ranks)
        score += 4 * (Rank.ACE in ranks) + 2 * (Rank.KING in ranks)
        score += sum(2 for c in view.hand if c.suit != mode and c.rank == Rank.ACE)
        if view.options.stoeck and {Rank.KING, Rank.QUEEN} <= ranks:
            score += 3
        return score

    return max(actions, key=strength)


def _play(view: PlayerView, actions: tuple[int, ...]) -> int:
    trump = view.trump
    cards = [CARDS[i] for i in actions]
    trick = [c for _, c in view.current_trick]
    seen = {c for t in view.history for _, c in t.plays}
    unseen = set(CARDS).difference(seen, trick, view.hand)

    def cost(c: Card):
        return (card_points(c, trump) + 7 * (c.suit == trump), card_strength(c, trump), CARD_ID[c])

    def master(c: Card):
        return not any(x.suit == c.suit and card_strength(x, trump) > card_strength(c, trump) for x in unseen)

    if not trick:
        tops = [c for c in cards if master(c)]
        if view.chooser is not None and (view.chooser - view.player) % 2 == 0 and any(c.suit == trump for c in unseen):
            trumps = [c for c in tops if c.suit == trump]
            if trumps:
                return CARD_ID[max(trumps, key=lambda c: card_strength(c, trump))]
        if tops:
            return CARD_ID[max(tops, key=lambda c: (card_points(c, trump), card_strength(c, trump)))]
    else:
        first = view.current_trick[0][0]
        winner = determine_trick_winner(first, trick, trump)
        winning_card = dict(view.current_trick)[winner]
        if winner == (view.player + 2) % 4 and (len(trick) == 3 or master(winning_card)):
            # Charger le pli du partenaire sans sacrifier inutilement un atout maître.
            safe = [c for c in cards if c.suit != trump and not master(c)]
            if safe:
                return CARD_ID[max(safe, key=lambda c: (card_points(c, trump), -card_strength(c, trump)))]
        winners = [c for c in cards if determine_trick_winner(first, trick + [c], trump) == view.player]
        if winners and winner != (view.player + 2) % 4:
            if len(trick) == 3:
                return CARD_ID[max(winners, key=lambda c: (card_points(c, trump) - 12 * (c.suit == trump),
                                                          -card_strength(c, trump)))]
            guaranteed = [c for c in winners if master(c)]
            return CARD_ID[min(guaranteed or winners, key=cost)]
    return CARD_ID[min(cards, key=cost)]
