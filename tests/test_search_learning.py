import json
from argparse import Namespace

import numpy as np
import pytest
import torch

from jass_chibre.checkpoints import Run, Stop, writer
from jass_chibre.contracts import generate, rules
from jass_chibre.dashboard import snapshot
from jass_chibre.evaluation import evaluate
from jass_chibre.native import library
from jass_chibre.network import load_model
from jass_chibre.options import profile
from jass_chibre.teacher import train
from scripts.bilan_duel import report


def test_contract_options_and_coverage(tmp_path):
    actor = Run(tmp_path, device="cpu", hidden=32).model
    for name in ("simple", "romand"):
        x, y, base = generate(actor, rules(name), 112, 5, "cpu")
        assert np.all(x.sum((1, 2)) == 9)
        assert np.all(np.isfinite(y[np.arange(len(base)), base]))
        assert np.all(np.isfinite(y[:, [0, 1, 2, 3, 6]]))
        assert np.all(np.isnan(y[:, 4:6]) == (name == "romand"))


def test_duel_aggregation_checks_weights_and_distributions(tmp_path):
    row = dict(
        modele="gen-000002.pt",
        aux="none",
        tirages=4,
        identite=["model", None],
        ecarts=[12, -2],
        seed=8,
        nous=2.5,
        stamm=4.0,
        adversaire="net",
    )
    a, b = (tmp_path / "a.jsonl", tmp_path / "b.jsonl")
    a.write_text(json.dumps(row))
    with pytest.raises(ValueError):
        report([a, a])
    b.write_text(json.dumps(dict(row, seed=9, identite=["different", None])))
    with pytest.raises(ValueError):
        report([a, b])
    b.write_text(json.dumps(dict(row, seed=9)))
    result = report([a, b])
    assert result["paires"] == 2 and result["ecart"] == 5 and result["nous_secondes_par_donne"] == 1.25
    c = tmp_path / "ref.jsonl"
    c.write_text(json.dumps(dict(row, seed=9, ecarts=[12, 2], tirages=12)))
    with pytest.raises(ValueError):
        report([a, b], [c])
    c.write_text(c.read_text() + "\n" + json.dumps(dict(row, seed=8, ecarts=[10, -4], tirages=12)))
    delta = report([a, b], [c])["comparaison"]
    assert delta["gain_points"] == 0 and delta["gain_score"] == -0.25


@pytest.mark.skipif(library() is None, reason="Bibliothèque facultative")
def test_frozen_bid_and_teacher_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("JASS_SUIVI", "0")
    run = Run(tmp_path, device="cpu", hidden=32)
    run.export("base.pt")
    out = tmp_path / "aux"
    args = Namespace(
        modele=tmp_path / "base.pt",
        sortie=out,
        seed=175,
        lots=1,
        tirages=2,
        conseils=6,
        device="cpu",
        threads=1,
        possession=None,
        prudent=True,
    )
    for expected in (1, 2):
        with writer(out), Stop() as stop:
            train(args, stop)
        data = snapshot(out)
        assert data["status"] == "sauve" and data["last"]["etape"] == expected
        state = torch.load(out / "auxiliaire.pt", map_location="cpu", weights_only=True)
        assert state["step"] == expected
    student = load_model(out / "candidat.pt")
    changed = [
        key for key, value in run.model.state_dict().items() if not torch.equal(value, student.state_dict()[key])
    ]
    assert changed and all(k.startswith(("local_card.", "card.")) for k in changed)
    updates = []
    report = evaluate(
        student, run.model, profile("romand"), pairs=1, v2=2, on_progress=lambda i, n: updates.append((i, n))
    )
    assert updates == [(1, 1)] and report["rencontres"] == 2
    with pytest.raises(ValueError):
        evaluate(student, run.model, profile("romand"), pairs=1, v2=1, endgame=1)
