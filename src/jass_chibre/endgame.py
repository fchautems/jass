"""Recherche PIMC facultative sur les trois derniers plis. Entrée publique exclusivement."""
from __future__ import annotations

import random
from functools import lru_cache
from itertools import combinations

from .actions import CARD_ID, CARDS, legal_actions
from .engine import PlayerView
from .rules import detect_announcements, determine_trick_winner, legal_cards, trick_points


def _mask(cards):
    return sum(1 << CARD_ID[c] for c in cards)


def _cards(mask):
    while mask:
        bit = mask & -mask
        yield CARDS[bit.bit_length() - 1]
        mask ^= bit


def _melds(hand, seat):
    return frozenset(_mask(a.cards) for a in detect_announcements(hand, seat))


def distributions(view: PlayerView):
    """Toutes les répartitions encore possibles selon les obligations et annonces visibles.

    Une carte encore détenue devait être compatible avec chaque coup passé de son propriétaire.
    Les obligations de fournir, de ne pas sous-couper et l'exception du bour interdisent
    chacune des cartes individuelles. Les annonces sont contrôlées sur la main entière.
    """
    if len(view.history) < 6 or view.trump is None:
        raise ValueError("Recherche limitée aux trois derniers plis")
    me = view.player
    played = [[] for _ in range(4)]
    restrictions = [[] for _ in range(4)]
    for plays in [t.plays for t in view.history] + [view.current_trick]:
        trick = []
        for seat, card in plays:
            played[seat].append(card)
            if trick and seat != me:
                restrictions[seat].append((card, tuple(trick)))
            trick.append(card)
    own = _mask(view.hand)
    remaining = ((1 << 36) - 1) ^ own
    for hand in played:
        remaining &= ~_mask(hand)
    possible = {}
    for seat in range(4):
        if seat == me:
            continue
        eligible = [c for c in _cards(remaining) if all(
            seen in legal_cards((c, seen), trick, view.trump, view.options)
            for seen, trick in restrictions[seat])]
        shown = frozenset(_mask(a.cards) for a in view.revealed_announcements if a.player == seat)
        possible[seat] = {
            _mask(combo) for combo in combinations(eligible, 9 - len(played[seat]))
            if not view.options.announcements or _melds(played[seat] + list(combo), seat) == shown
        }
    a, b, c = sorted(possible, key=lambda p: len(possible[p]))
    result = [0] * 4
    result[me] = own
    for first in sorted(possible[a]):
        result[a] = first
        for second in sorted(possible[b]):
            if first & second:
                continue
            last = remaining ^ first ^ second
            if last in possible[c]:
                result[b], result[c] = second, last
                yield tuple(result)


def values(view: PlayerView, samples: int):
    """Marge future moyenne par action. Même échantillon pour tous les coups de la main."""
    if not 1 <= samples <= 128:
        raise ValueError("Choisir entre 1 et 128 répartitions")
    worlds = list(distributions(view))
    if not worlds:
        return {}
    team = view.player % 2
    trump, opts = view.trump, view.options
    trick = tuple(c for _, c in view.current_trick)
    leader = view.current_trick[0][0] if trick else view.player
    previous = {t.winner % 2 for t in view.history}
    sweep = next(iter(previous)) if len(previous) == 1 else -1
    if len(worlds) > samples:
        # Graine entièrement publique et stable, indépendante de l'ordre de la main.
        public = [CARD_ID[c] for t in view.history for _, c in t.plays]
        rng = random.Random(bytes(public + [CARD_ID[c] for c in trick] + [view.player]))
        worlds = rng.sample(worlds, samples)

    @lru_cache(maxsize=4096)
    def allowed(hand, table):
        return legal_cards(tuple(_cards(hand)), table, trump, opts)

    @lru_cache(maxsize=4096)
    def close(table, first, last):
        winner = determine_trick_winner(first, table, trump)
        return winner, trick_points(table, trump, is_last_trick=last)

    def after(hands, table, first, match, seat, card):
        rest = hands[seat] ^ (1 << CARD_ID[card])
        new_hands = hands[:seat] + (rest,) + hands[seat+1:]
        current = table + (card,)
        if len(current) < 4:
            return solve(new_hands, current, first, match)
        winner, points = close(current, first, not rest)
        if winner % 2 != match:
            match = -1
        sign = 1 if winner % 2 == team else -1
        if not rest:
            return sign * (points + (opts.match_bonus if match != -1 else 0))
        return sign * points + solve(new_hands, (), winner, match)

    @lru_cache(maxsize=32768)
    def solve(hands, table, first, match):
        seat = (first - len(table)) % 4
        choose = max if seat % 2 == team else min
        return choose(after(hands, table, first, match, seat, card) for card in allowed(hands[seat], table))

    try:
        return {i: sum(after(h, trick, leader, sweep, view.player, CARDS[i]) for h in worlds) / len(worlds)
                for i in legal_actions(view)}
    finally:
        solve.cache_clear()
        allowed.cache_clear()
        close.cache_clear()


def improve(view, fallback, samples):
    if not samples or len(view.history) < 6 or len(view.hand) < 2 or len(legal_actions(view)) < 2:
        return fallback
    scores = values(view, samples)
    if not scores:
        return fallback
    # En cas d'égalité le réseau départage. Éviter un changement pour un gain infime.
    best = max(scores, key=scores.get)
    return best if scores[best] - scores[fallback] >= 0.5 else fallback
