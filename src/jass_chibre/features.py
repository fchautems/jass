"""Une unique frontière d'information pour entraînement, rejeu et parties réelles."""
from __future__ import annotations

import numpy as np

from .actions import CARD_ID, CARDS, CONTRACTS, N_ACTIONS, legal_actions
from .engine import PlayerView
from .model import NoTrump, Suit
from .options import UNDERCUTS
from .rules import card_points, card_strength, determine_trick_winner

VERSION = 1
CARD_WIDTH = 19
SUIT_WIDTH = 9 * CARD_WIDTH + 4
GLOBAL_WIDTH = 42
WIDTH = 4 * SUIT_WIDTH + GLOBAL_WIDTH
_OFFSET = tuple((i // 9) * SUIT_WIDTH + (i % 9) * CARD_WIDTH for i in range(36))
_SUIT_ID = {s: i for i, s in enumerate(CONTRACTS[:4])}


def _template(trump):
    x = np.zeros(WIDTH, dtype=np.float32)
    if trump is not None:
        for idx, card in enumerate(CARDS):
            x[_OFFSET[idx] + 14] = card_strength(card, trump) / 8
            x[_OFFSET[idx] + 15] = card_points(card, trump) / 20
    return x


_BASE = {mode: _template(mode) for mode in (*CONTRACTS, None)}


def encode(view: PlayerView, legal: tuple[int, ...] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Encode les sièges relativement au joueur. Aucune référence à DealState."""
    if legal is None:
        legal = legal_actions(view)
    if not legal:
        raise ValueError("Décision sans action légale")
    mask = np.zeros(N_ACTIONS, dtype=np.bool_)
    mask[list(legal)] = True
    x = _BASE[view.trump].copy()
    g = x[4 * SUIT_WIDTH:]
    me = view.player
    team = me % 2
    opts = view.options
    trump = view.trump
    trick = [card for _, card in view.current_trick]
    for card in view.hand:
        x[_OFFSET[CARD_ID[card]]] = 1
    seen = set(view.hand)
    # Propriétaire relatif, ordre exact de la pose, pli en cours et annonces déjà publiques.
    for n, completed in enumerate(view.history):
        for k, (p, card) in enumerate(completed.plays):
            off = _OFFSET[CARD_ID[card]]
            x[off + 2 + (me - p) % 4] = 1
            x[off + 16] = (4 * n + k + 1) / 36
            seen.add(card)
    for k, (p, card) in enumerate(view.current_trick):
        off = _OFFSET[CARD_ID[card]]
        x[off + 6 + (me - p) % 4] = 1
        x[off + 16] = (4 * len(view.history) + k + 1) / 36
        seen.add(card)
    for announcement in view.revealed_announcements:
        for card in announcement.cards:
            x[_OFFSET[CARD_ID[card]] + 10 + (me - announcement.player) % 4] = 1
    if trump is not None:
        for i in legal:
            off = _OFFSET[i]
            candidate = CARDS[i]
            x[off + 1] = 1
            x[off + 17] = not trick or determine_trick_winner(
                view.current_trick[0][0], trick + [candidate], trump
            ) == me
            x[off + 18] = all(c in seen for c in _HIGHER[trump][i])
    for s, idx in _SUIT_ID.items():
        off = (idx + 1) * SUIT_WIDTH - 4
        x[off:off+4] = (s == trump, bool(trick) and s == trick[0].suit,
                        opts.multiplier(s) / 3, sum(c.suit == s for c in view.hand) / 9)
    for i, pair in enumerate((view.score, view.trick_score, view.bonus_score)):
        scale = (opts.target_score, 157, 200)[i]
        g[2 * i:2 * i + 2] = pair[team] / scale, pair[1-team] / scale
    g[6:18] = (
        opts.target_score / 2500, opts.match_bonus / 100, opts.chibre, opts.announcements, opts.stoeck,
        opts.cut_with_suit, opts.obenabe, opts.undenufe, opts.multiplier(NoTrump.OBENABE) / 3,
        opts.multiplier(NoTrump.UNDENUFE) / 3, len(view.history) / 9, len(trick) / 4,
    )
    g[18 + UNDERCUTS.index(opts.undercut)] = 1
    g[21:26] = (trump is None, isinstance(trump, Suit), trump == NoTrump.OBENABE,
                trump == NoTrump.UNDENUFE, view.chibred_by is not None)
    for i, seat in enumerate((view.dealer_starter, view.chooser)):
        if seat is not None:
            g[26 + 4*i + (me - seat) % 4] = 1
    for seat in view.revealed_stoeck:
        g[34 + (me - seat) % 4] = 1
    if trick:
        winner = determine_trick_winner(view.current_trick[0][0], trick, trump)
        g[38 + (me - winner) % 4] = 1
    return x, mask


_HIGHER = {trump: tuple(tuple(c for c in CARDS if c.suit == card.suit and
                               card_strength(c, trump) > card_strength(card, trump))
                         for card in CARDS) for trump in CONTRACTS}
