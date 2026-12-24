import numpy as np
import torch

from jass_chibre import PROFILES, GameState
from jass_chibre.actions import BID, apply_action, legal_actions
from jass_chibre.features import SUIT_WIDTH, encode
from jass_chibre.network import JassNet, configure, load_model, predict, save_atomic, weights


def test_mask_and_equivariance(tmp_path):
    configure("cpu", threads=1)
    model = JassNet(32)
    d = GameState(PROFILES["ouvert"]).start_deal(seed=4)
    samples = []
    for _ in range(12):
        v = d.view_for(d.actor, (380, 200))
        samples.append(encode(v))
        apply_action(d, legal_actions(v)[0])
    x, m = map(np.stack, zip(*samples, strict=False))
    logits, values = model(torch.from_numpy(x), torch.from_numpy(m))
    assert torch.all(logits[~torch.from_numpy(m)] < -1e8)
    idx = np.r_[np.arange(SUIT_WIDTH, 2*SUIT_WIDTH), np.arange(SUIT_WIDTH), 2*SUIT_WIDTH:x.shape[1]]
    perm = np.r_[9:18, 0:9, 18:BID, BID+1, BID, BID+2:43]
    l2, v2 = model(torch.from_numpy(x[:, idx]), torch.from_numpy(m[:, perm]))
    assert torch.allclose(v2, values, atol=1e-6)
    assert torch.allclose(l2, logits[:, perm], atol=1e-6)
    rng = np.random.default_rng(1)
    for _ in range(10):
        a, lp, _ = predict(model, samples, rng=rng)
        assert m[np.arange(len(m)), a].all() and np.isfinite(lp).all()
    path = tmp_path / "agent.pt"
    save_atomic(path, weights(model))
    reloaded = load_model(path)
    assert np.array_equal(predict(model, samples)[0], predict(reloaded, samples)[0])


def test_same_logits_after_opponent_permutation():
    configure("cpu", threads=1)
    model = JassNet(32)
    d = GameState().start_deal(seed=95)
    for _ in range(20):
        p = d.actor
        a, b = (p + 1) % 4, (p + 3) % 4
        view = d.view_for(p, (110, 123))
        obs = encode(view)
        d.hands[a], d.hands[b] = d.hands[b], d.hands[a]
        alt = encode(d.view_for(p, (110, 123)))
        d.hands[a], d.hands[b] = d.hands[b], d.hands[a]
        # Comparer au même emplacement dans le lot pour garder le même ordre d'arrondi SIMD.
        first = model(*(torch.from_numpy(x[None]) for x in obs))
        other = model(*(torch.from_numpy(x[None]) for x in alt))
        assert all(torch.equal(a, b) for a, b in zip(first, other, strict=False))
        apply_action(d, legal_actions(view)[0])
