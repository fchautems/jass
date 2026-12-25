import numpy as np
import torch

from jass_chibre import PROFILES
from jass_chibre.actions import CARD_ID
from jass_chibre.arena import LEARNER, Table, ownership_labels
from jass_chibre.checkpoints import Run, Stop
from jass_chibre.dashboard import snapshot
from jass_chibre.learning import learn
from jass_chibre.network import load_model
from jass_chibre.teacher import attach, auxiliary_path
from jass_chibre.webapp import WebSession


def test_labels_are_relative_and_exclude_own_and_played_cards():
    table = Table(PROFILES["romand"], 791, (LEARNER, LEARNER))
    hands = table.deal.hands
    removed = hands[3].pop()
    for player in range(4):
        labels = ownership_labels(table.deal, player)
        assert labels[CARD_ID[removed]] == -100
        for seat, hand in hands.items():
            expected = -100 if player == seat else (player - seat) % 4 - 1
            assert np.all(labels[[CARD_ID[c] for c in hand]] == expected)


def test_joint_resume_and_policy_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr("jass_chibre.joint.auxiliary_path", lambda *_: None)
    params = dict(device="cpu", threads=1, hidden=32, seed=51)
    cfg = dict(profiles=PROFILES, parallel=8, generation=16, gate=0, epochs=1)
    plain = Run(tmp_path / "plain", **params)
    learn(plain, Stop(), deals=24, **cfg)
    full = Run(tmp_path / "both", **params)
    learn(full, Stop(), deals=24, deduction=True, **cfg)
    paused = Run(tmp_path / "split", **params)
    learn(paused, Stop(), deals=8, deduction=True, **cfg)
    previous = paused.deduction["model"]
    resumed = Run(paused.folder, device="cpu", threads=1)
    learn(resumed, Stop(), deals=16)
    assert resumed.deduction["step"] == 3
    assert resumed.deduction["optimizer"]["state"]
    for key, value in plain.model.state_dict().items():
        assert torch.equal(value, full.model.state_dict()[key])
        assert torch.equal(value, resumed.model.state_dict()[key])
    assert all(torch.equal(v, resumed.deduction["model"][k]) for k, v in full.deduction["model"].items())
    assert any(not torch.equal(v, previous[k]) for k, v in resumed.deduction["model"].items())
    data = snapshot(paused.folder)
    assert data["last"]["lots_deduction"] == 3
    assert 0 <= data["last"]["precision_deduction"] <= 1
    assert data["last"]["record_deduction"] <= min(r["perte_deduction"] for r in data["training"])
    model = load_model(paused.folder / "best.pt")
    assert "possession-continue.pt" not in WebSession(folder=paused.folder).models()
    attach(model, auxiliary_path(paused.folder, 0))
    for k, v in model.belief.state_dict().items():
        assert torch.equal(v, full.deduction["best"]["belief"][k])
    learn(resumed, Stop(), deals=8, deduction=False)
    assert Run(paused.folder, device="cpu").deduction["step"] == 3
