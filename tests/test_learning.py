import json

import numpy as np
import pytest
import torch

from jass_chibre import PROFILES, GameOptions
from jass_chibre.arena import LEARNER, Table, play_batch, team_returns
from jass_chibre.checkpoints import Run, Stop, writer
from jass_chibre.dataset import current_dataset, prepare
from jass_chibre.evaluation import can_promote, evaluate, summarize
from jass_chibre.imitation import accuracy, pretrain
from jass_chibre.learning import learn
from jass_chibre.network import load_model, read_state


def test_duplicate_and_win_rates():
    result = evaluate("simple", "simple", PROFILES["romand"], pairs=20)
    assert result["ecart"] == 0 and result["score_relatif"] == 0.5
    assert result["ic_points"] == [0, 0] and result["elo_relatif"] == 0
    full = evaluate("heuristique", "simple", GameOptions(target_score=300), pairs=4, full=True)
    assert full["unite"] == "partie" and full["donnes_jouees"] >= 8
    assert not can_promote(summarize([[10, 20], [20, 30]]))
    assert can_promote(summarize([[10, 20], [20, 30]] * 15))
    assert summarize([[10, 0]])["ic_points"] is None


def test_rewards_and_partners(tmp_path):
    run = Run(tmp_path, device="cpu", hidden=32)
    t = Table(GameOptions(target_score=10), 4242, (LEARNER, LEARNER))
    play_batch([t], {LEARNER: run.model}, "cpu", np.random.default_rng(42))
    score, _, finished = t.finish()
    rewards = team_returns(t, score, finished)
    assert finished and rewards[0] == -rewards[1]
    assert {team for team, *_ in t.moves} == {0, 1}
    assert all(m[a] for _, _, m, a, _, _ in t.moves)


class AfterSteps:
    def __init__(self, run, steps):
        self.run, self.steps = run, steps

    def __bool__(self):
        return self.run.meta["step"] >= self.steps


def test_imitation_resume_within_shard(tmp_path):
    root = tmp_path / "data"
    prepare(root, count=40, shard_size=1024)
    uninterrupted = Run(tmp_path / "a", device="cpu", threads=1, hidden=32)
    pretrain(uninterrupted, root, Stop(), epochs=2, batch=48)
    paused = Run(tmp_path / "b", device="cpu", threads=1, hidden=32)
    before = paused.model.suit[0].weight.detach().clone()
    pretrain(paused, root, AfterSteps(paused, 2), epochs=2, batch=48)
    assert paused.meta["pos"] == 96 and paused.meta["phase"] == "imitation"
    resumed = Run(tmp_path / "b", device="cpu", threads=1)
    pretrain(resumed, root, Stop(), resume=True)
    assert resumed.meta["epoch"] == 2 and resumed.meta["phase"] == "imitee"
    assert not torch.equal(before, resumed.model.suit[0].weight)
    assert all(torch.equal(a, b) for a, b in zip(uninterrupted.model.parameters(), resumed.model.parameters(), strict=True))
    data = current_dataset(root)
    assert accuracy(resumed.model, data, "test", "cpu")["carte"]["n"] > 0
    prepare(root, count=12)
    with pytest.raises(ValueError, match="changé"):
        pretrain(resumed, root, Stop())
    learn(resumed, Stop(), profiles=PROFILES, deals=4)
    assert (resumed.folder / "avant-rl.pt").exists()
    assert read_state(resumed.folder / "avant-rl.pt")["training"]["epoch"] == 2
    with pytest.raises(ValueError, match="déjà en RL"):
        pretrain(resumed, root, Stop())


def test_rl_resume_exact_and_historical_opponents(tmp_path):
    params = dict(device="cpu", threads=1, seed=37, hidden=32)
    cfg = dict(profiles=PROFILES, parallel=8, generation=16, stage=8, gate=4, epochs=2, minibatch=64)
    full = Run(tmp_path / "full", **params)
    original = {k: v.detach().clone() for k, v in full.model.state_dict().items()}
    learn(full, Stop(), deals=32, **cfg)
    paused = Run(tmp_path / "continued", **params)
    learn(paused, Stop(), deals=8, **cfg)
    resumed = Run(paused.folder, device="cpu", threads=1)
    learn(resumed, Stop(), deals=24)
    assert full.meta["lanes"] == resumed.meta["lanes"] and full.meta["step"] == resumed.meta["step"]
    for k, v in full.model.state_dict().items():
        assert torch.equal(v, resumed.model.state_dict()[k]), k
    for key in ("card.weight", "suit_bid.weight", "other_bids.weight", "value.weight"):
        assert not torch.equal(original[key], full.model.state_dict()[key])
    assert torch.equal(load_model(full.folder / "best.pt").card.weight, original["card.weight"])
    assert len(list(full.folder.glob("gen-*.pt"))) == 3
    events = [json.loads(line) for line in (full.folder / "mesures.jsonl").read_text().splitlines()]
    assert any(e.get("adversaires", {}).get("ancien") for e in events)
    assert any(e.get("adversaires", {}).get(LEARNER) for e in events)


def test_stops_and_run_lock(tmp_path):
    run = Run(tmp_path, device="cpu", hidden=32)
    with writer(tmp_path):
        with pytest.raises(RuntimeError, match="déjà en cours"), writer(tmp_path):
            pass
    with Stop() as stop:
        stop._request()
        learn(run, stop, profiles={"court": GameOptions(target_score=10)}, deals=4, parallel=8, gate=0)
    assert run.meta["deals"] == 0
    learn(run, Stop(), games=3)
    assert run.meta["games"] == 3
    assert run.meta["deals"] == 3
