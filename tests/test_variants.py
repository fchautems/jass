import pytest

from jass_chibre import (
    Card,
    GameOptions,
    GameState,
    NoTrump,
    Rank,
    Suit,
    TrumpChoice,
    build_deck,
    card_points,
    detect_announcements,
    determine_trick_winner,
    legal_cards,
)
from jass_chibre.model import CONTRACTS
from jass_chibre.validation import validate


@pytest.mark.parametrize("contract", CONTRACTS)
def test_card_totals(contract):
    assert sum(card_points(card, contract) for card in build_deck()) == 152


def test_no_trump():
    cards = [Card(Suit.HEARTS, rank) for rank in (Rank.EIGHT, Rank.ACE, Rank.SIX)]
    other = Card(Suit.DIAMONDS, Rank.SIX)
    assert determine_trick_winner(0, cards, NoTrump.OBENABE) == 3
    assert determine_trick_winner(0, cards, NoTrump.UNDENUFE) == 2
    assert card_points(cards[2], NoTrump.UNDENUFE) == 11
    assert card_points(cards[1], NoTrump.UNDENUFE) == 0
    for mode in NoTrump:
        assert card_points(cards[0], mode) == 8
        assert legal_cards([cards[1], other], [cards[0]], mode) == (cards[1],)
        deal = GameState(GameOptions(obenabe=True, undenufe=True)).start_deal(seed=10)
        deal.choose_trump(deal.actor, TrumpChoice.direct(mode))
        assert not deal.stoeck_holders


def test_switches_and_invalid_choices():
    game = GameState(GameOptions(chibre=False, announcements=False, stoeck=False))
    deal = game.start_deal(seed=25)
    with pytest.raises(ValueError):
        game.start_deal()
    for choice in (TrumpChoice.pass_to_partner(), TrumpChoice.direct(NoTrump.OBENABE), TrumpChoice()):
        with pytest.raises(ValueError):
            deal.choose_trump(deal.actor, choice)
    deal.choose_trump(deal.actor, TrumpChoice.direct(Suit.DIAMONDS))
    while not deal.finished:
        deal.play_card(deal.actor, deal.legal_cards_for(deal.actor)[0])
    assert not deal.revealed_announcements and not deal.stoeck_holders


def test_profiles_for_cutting_and_undercutting():
    led, low, high, trump = (Card(Suit.SPADES, Rank.ACE), Card(Suit.HEARTS, Rank.SIX),
                             Card(Suit.HEARTS, Rank.NINE), Card(Suit.HEARTS, Rank.KING))
    assert legal_cards([led, low], [Card(Suit.SPADES, Rank.SEVEN)], Suit.HEARTS,
                       GameOptions(cut_with_suit=False)) == (led,)
    assert legal_cards([low, high], [led, trump], Suit.HEARTS) == (high,)
    assert legal_cards([low, high], [led, trump], Suit.HEARTS,
                       GameOptions(undercut="all_trumps")) == (low, high)
    assert low in legal_cards([low, high, Card(Suit.CLUBS, Rank.ACE)], [led, trump], Suit.HEARTS,
                              GameOptions(undercut="free"))


@pytest.mark.parametrize("length,points", [(3, 20), (4, 50), (5, 100), (6, 100), (9, 100)])
def test_one_maximal_sequence(length, points):
    hand = [Card(Suit.HEARTS, r) for r in list(Rank)[:length]]
    assert [a.points for a in detect_announcements(hand, player=3)] == [points]


def test_scoring_and_deal_rotation():
    opts = GameOptions(target_score=1, multipliers=(1, 4, 1, 1, 1, 1))
    game = GameState(opts)
    deal = game.start_deal(seed=4)
    deal.choose_trump(deal.actor, TrumpChoice.direct(Suit.HEARTS))
    while not deal.finished:
        deal.play_card(deal.actor, deal.legal_cards_for(deal.actor)[0])
    game.finish_deal_if_done()
    assert all(v % 4 == 0 for v in game.score_tuple())
    assert sum(game.score_tuple()) >= 4 * 157
    with pytest.raises(ValueError):
        game.start_deal()


@pytest.mark.parametrize("kwargs", [dict(target_score=0), dict(multipliers=(1,)), dict(undercut="bad"),
                                     dict(announcements=1), dict(match_bonus=-1)])
def test_bad_config(kwargs):
    with pytest.raises(ValueError):
        GameOptions(**kwargs)


def test_smoke_simulation():
    assert validate(48)["cartes"] == 48 * 36
