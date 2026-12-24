from __future__ import annotations

from collections import defaultdict

from .model import Announcement, AnnouncementKind, Card, Contract, NoTrump, Rank, Suit
from .options import GameOptions

JACK_OF_TRUMP_BONUS_NAME = "bour"
NELL_BONUS_NAME = "nell"

RANKS: tuple[Rank, ...] = (
    Rank.SIX,
    Rank.SEVEN,
    Rank.EIGHT,
    Rank.NINE,
    Rank.TEN,
    Rank.JACK,
    Rank.QUEEN,
    Rank.KING,
    Rank.ACE,
)
SUITS: tuple[Suit, ...] = (Suit.HEARTS, Suit.DIAMONDS, Suit.SPADES, Suit.CLUBS)

TRUMP_STRENGTH: dict[Rank, int] = {
    Rank.SIX: 0,
    Rank.SEVEN: 1,
    Rank.EIGHT: 2,
    Rank.TEN: 3,
    Rank.QUEEN: 4,
    Rank.KING: 5,
    Rank.ACE: 6,
    Rank.NINE: 7,
    Rank.JACK: 8,
}
PLAIN_STRENGTH: dict[Rank, int] = {
    Rank.SIX: 0,
    Rank.SEVEN: 1,
    Rank.EIGHT: 2,
    Rank.NINE: 3,
    Rank.TEN: 4,
    Rank.JACK: 5,
    Rank.QUEEN: 6,
    Rank.KING: 7,
    Rank.ACE: 8,
}
ANNOUNCEMENT_HEIGHT: dict[Rank, int] = PLAIN_STRENGTH.copy()

TRUMP_POINTS: dict[Rank, int] = {
    Rank.JACK: 20,
    Rank.NINE: 14,
    Rank.ACE: 11,
    Rank.KING: 4,
    Rank.QUEEN: 3,
    Rank.TEN: 10,
    Rank.EIGHT: 0,
    Rank.SEVEN: 0,
    Rank.SIX: 0,
}
PLAIN_POINTS: dict[Rank, int] = {
    Rank.ACE: 11,
    Rank.TEN: 10,
    Rank.KING: 4,
    Rank.QUEEN: 3,
    Rank.JACK: 2,
    Rank.NINE: 0,
    Rank.EIGHT: 0,
    Rank.SEVEN: 0,
    Rank.SIX: 0,
}
FOUR_OF_A_KIND_POINTS: dict[Rank, int] = {
    Rank.TEN: 100,
    Rank.QUEEN: 100,
    Rank.KING: 100,
    Rank.ACE: 100,
    Rank.NINE: 150,
    Rank.JACK: 200,
}


_DECK = tuple(Card(suit, rank) for suit in SUITS for rank in RANKS)


def build_deck() -> tuple[Card, ...]:
    return _DECK


def card_points(card: Card, trump: Contract) -> int:
    if isinstance(trump, NoTrump):
        if card.rank == Rank.EIGHT:
            return 8
        if trump == NoTrump.UNDENUFE and card.rank in (Rank.ACE, Rank.SIX):
            return 11 if card.rank == Rank.SIX else 0
    return (TRUMP_POINTS if card.suit == trump else PLAIN_POINTS)[card.rank]


def card_strength(card: Card, trump: Contract) -> int:
    if trump == NoTrump.UNDENUFE:
        return 8 - PLAIN_STRENGTH[card.rank]
    return (TRUMP_STRENGTH if card.suit == trump else PLAIN_STRENGTH)[card.rank]


def is_bour(card: Card, trump: Contract) -> bool:
    return card.suit == trump and card.rank == Rank.JACK


def trick_points(cards: list[Card] | tuple[Card, ...], trump: Contract, is_last_trick: bool = False) -> int:
    return sum(card_points(card, trump) for card in cards) + (5 if is_last_trick else 0)


def determine_trick_winner(lead_player: int, cards_in_order: list[Card] | tuple[Card, ...], trump: Contract) -> int:
    if not cards_in_order:
        raise ValueError("cannot determine a winner for an empty trick")
    lead_suit = cards_in_order[0].suit
    winning_offset = 0
    winning_card = cards_in_order[0]
    for offset, card in enumerate(cards_in_order[1:], start=1):
        if _beats(card, winning_card, lead_suit, trump):
            winning_offset = offset
            winning_card = card
    return (lead_player - winning_offset) % 4


def _beats(candidate: Card, current: Card, lead_suit: Suit, trump: Contract) -> bool:
    if candidate.suit == trump and current.suit != trump:
        return True
    if candidate.suit != trump and current.suit == trump:
        return False
    if candidate.suit == current.suit:
        return card_strength(candidate, trump) > card_strength(current, trump)
    if current.suit == lead_suit:
        return False
    return candidate.suit == lead_suit


def legal_cards(
    hand: list[Card] | tuple[Card, ...],
    current_trick: list[Card] | tuple[Card, ...],
    trump: Contract,
    options: GameOptions = GameOptions(),
) -> tuple[Card, ...]:
    """Fournir, couper ou défausser selon le profil. Le bour seul peut rester en main."""
    cards = tuple(hand)
    if not current_trick:
        return cards
    lead = current_trick[0].suit
    follow = tuple(c for c in cards if c.suit == lead)
    if isinstance(trump, NoTrump):
        return follow or cards
    if lead == trump:
        return follow if any(not is_bour(c, trump) for c in follow) else cards
    if follow and not options.cut_with_suit:
        return follow
    candidates = follow + tuple(c for c in cards if c.suit == trump) if follow else cards
    if options.undercut == "free" or (
        options.undercut == "all_trumps" and all(c.suit == trump for c in cards)
    ):
        return candidates
    strongest = _strongest_trump(current_trick, trump)
    if strongest is None:
        return candidates
    allowed = tuple(c for c in candidates if c.suit != trump
                    or card_strength(c, trump) > card_strength(strongest, trump))
    return allowed or candidates


def _strongest_trump(cards: list[Card] | tuple[Card, ...], trump: Contract) -> Card | None:
    trumps = [card for card in cards if card.suit == trump]
    return max(trumps, key=lambda card: card_strength(card, trump), default=None)


def detect_announcements(hand: list[Card] | tuple[Card, ...], player: int, reveal_order: int = 0) -> tuple[Announcement, ...]:
    """Une annonce par suite maximale. Un carré peut réutiliser une carte."""
    cards = tuple(hand)
    announcements: list[Announcement] = []
    by_suit: dict[Suit, list[Card]] = defaultdict(list)
    by_rank: dict[Rank, list[Card]] = defaultdict(list)
    for card in cards:
        by_suit[card.suit].append(card)
        by_rank[card.rank].append(card)

    for suit, suited_cards in by_suit.items():
        ranks_present = {card.rank: card for card in suited_cards}
        ordered = [rank for rank in RANKS if rank in ranks_present]
        start = 0
        while start < len(ordered):
            end = start
            while end + 1 < len(ordered) and RANKS.index(ordered[end + 1]) == RANKS.index(ordered[end]) + 1:
                end += 1
            run = ordered[start : end + 1]
            if len(run) >= 3:
                announcements.append(Announcement(
                    kind=AnnouncementKind.SEQUENCE,
                    player=player,
                    cards=tuple(ranks_present[rank] for rank in run),
                    points=100 if len(run) >= 5 else 50 if len(run) == 4 else 20,
                    highest_rank=run[-1],
                    suit=suit,
                    reveal_order=reveal_order,
                ))
            start = end + 1

    for rank, rank_cards in by_rank.items():
        if len(rank_cards) == 4 and rank in FOUR_OF_A_KIND_POINTS:
            announcements.append(
                Announcement(
                    kind=AnnouncementKind.FOUR_OF_A_KIND,
                    player=player,
                    cards=tuple(sorted(rank_cards)),
                    points=FOUR_OF_A_KIND_POINTS[rank],
                    highest_rank=rank,
                    reveal_order=reveal_order,
                )
            )
    return tuple(announcements)


def compare_announcements(left: Announcement, right: Announcement, trump: Contract) -> int:
    """Compare deux annonces. Retourne 1 si left gagne, -1 si right gagne, 0 si strictement égales."""
    left_key = _announcement_key(left, trump)
    right_key = _announcement_key(right, trump)
    return (left_key > right_key) - (left_key < right_key)


def _announcement_key(announcement: Announcement, trump: Contract) -> tuple[int, int, int, int, int]:
    return (
        announcement.points,
        announcement.length,
        ANNOUNCEMENT_HEIGHT[announcement.highest_rank],
        1 if announcement.suit == trump else 0,
        -announcement.reveal_order,
    )
