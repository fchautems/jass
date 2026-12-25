import json
import random

import pytest

from jass_chibre import NoTrump, Suit
from jass_chibre.checkpoints import Run
from jass_chibre.dashboard import page
from jass_chibre.records import records
from jass_chibre.webapp import WebSession, render_page


def test_generation_menu(tmp_path):
    run = Run(tmp_path, device="cpu", hidden=32)
    for i in range(10):
        run.export(f"gen-{i:06}.pt")
    session = WebSession(folder=tmp_path)
    session.configure({"partenaire": ["generation"], "partenaire_gen": ["3"]})
    assert session.partner == "gen-000003.pt" and session.partner in session.menu()
    assert "gen-000001.pt" not in session.menu() and "gen-000009.pt" in session.menu()
    with pytest.raises(ValueError):
        session.configure({"partenaire": ["generation"], "partenaire_gen": ["-1"]})
    with pytest.raises(ValueError):
        session.configure({"v2": ["123"]})


def test_full_game_models_and_replay(tmp_path):
    run = Run(tmp_path, device="cpu", hidden=32)
    run.export("partenaire.pt")
    run.export("rival.pt")
    s = WebSession(folder=tmp_path, journal=tmp_path/"table.jsonl")
    s.configure({"objectif":["400"], "profil":["ouvert"], "collecte":["on"],
                 "partenaire":["partenaire.pt"], "adversaires":["rival.pt"]})
    assert len(s.policies) == 2
    rng = random.Random(40)
    while not s.game.is_game_over():
        if s.last_deal_summary:
            assert 'href="/new"' in render_page(s)
            s.new_deal()
        elif s.should_auto_advance():
            s.step()
        elif s.deal.trump is None:
            s.choose_trump_for_human(NoTrump.UNDENUFE)
        else:
            s.play_human_card(rng.choice(s.deal.legal_cards_for(0)))
    score = s.game.score_tuple()
    s.step()
    assert s.game.score_tuple() == score and "Rejouer" in render_page(s)
    logs = list(records(s.journal, "local"))
    assert len(logs) == s.number and len({r.group for r in logs}) == 1
    for r in logs:
        r.replay()
    s.configure({"profil":["strict"]})
    assert s.game.score_tuple() == (0, 0) and not s.record and not s.game.options.chibre


def test_settings_restrict_paths_and_apply_rules(tmp_path):
    session = WebSession(folder=tmp_path)
    with pytest.raises(ValueError):
        session.configure({"partenaire":["../prive.pt"]})
    session.configure({"profil":["pique"], "personnalise":["on"], "chibre":["on"],
                       "obenabe":["on"], "stoeck":["on"], "undercut":["free"], "x5":["4"]})
    opts = session.game.options
    assert opts.stoeck and not opts.announcements and opts.obenabe and not opts.undenufe
    assert opts.multiplier(Suit.SPADES) == 1 and opts.multiplier(NoTrump.UNDENUFE) == 4


def test_dashboard_partial_last_line(tmp_path):
    assert "En attente" in page(tmp_path)
    (tmp_path / "mesures.jsonl").write_text(json.dumps({"type":"rl","donnes":30,"etape":14,
                    "donnes_s":79, "entropie":0.2, "valeur":0.05}) + '\n{"type":"rl"')
    html = page(tmp_path)
    assert "30 donnes" in html and "79.00" in html and "<svg" in html
