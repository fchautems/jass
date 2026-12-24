import csv
import gzip
import io
import json
import random

import numpy as np
import pytest

from jass_chibre import PROFILES, GameState
from jass_chibre.actions import BID, CARD_ID, CARD_NAMES, apply_action, legal_actions
from jass_chibre.bots import bot_action
from jass_chibre.dataset import current_dataset, prepare, read_shard, read_stats, select_players
from jass_chibre.features import encode
from jass_chibre.records import export_record, records, split_for, trump_rows
from jass_chibre.sources import acquire


def sample(seed, profile="tournoi"):
    rng = random.Random(seed)
    d = GameState(PROFILES[profile]).start_deal(seed=seed)
    while not d.finished:
        apply_action(d, bot_action(d.view_for(d.actor, (0, 0)), "aleatoire", rng))
    return d


def fixture(d):
    data = export_record(d)
    for t in data["tricks"]:
        t["cards"] = [CARD_NAMES[i] for i in t["cards"]]
    return {"game": {"jassTyp": "SCHIEBER", "trump": data["trump"], "tricks": data["tricks"],
                     "dealer": (data["first"] + 1) % 4, "forehand": int(not data["pushed"])},
            "player_ids": [11, 12, 13, 14]}


def test_replay_filter_anti_leak_and_integrity(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    path = raw / "jass_game_0001.txt.gz"
    games = [fixture(sample(n)) for n in range(60)]
    with gzip.open(path, "wt", encoding="utf-8") as f:
        for obj in games + games[:2]:
            print(json.dumps(obj), file=f)
    scores = [0] * 4
    identities = set()
    for rec in records(path, "swisslos"):
        identity, split = rec.identity, split_for(rec.group)
        if identity in identities:
            continue
        identities.add(identity)
        rec.replay()
        if split == "train":
            for i in range(4):
                scores[i] += rec.deal.trick_points_by_team[i % 2]
    assert max(scores) > 0
    csv_path = raw / "trump.csv"
    first = next(records(path, "swisslos"))
    bits = [0] * 36
    for card in first.deal.hands[0]:
        bits[CARD_ID[card]] = 1
    with csv_path.open("w", newline="") as f:
        writer = csv.writer(f)
        for pid in (11, 12, 13, 14):
            writer.writerow(bits + [0, pid, 6])
            writer.writerow([1]*9 + [0]*27 + [1, pid, 3])
    root = tmp_path / "output"
    folder, manifest = prepare(root, count=0, human_dir=raw, minimum=1, top=0.25, shard_size=64)
    assert manifest["controle"]["joueurs_retenus"] == 1
    assert manifest["controle"]["doublons"] == 2
    assert manifest["controle"]["donnes_rejouees"] == 60
    assert manifest["controle"]["atouts_communs_ecartes"] == 1
    assert manifest["sources"]["csv_atout"] == 1
    assert current_dataset(root)[1]["id"] == manifest["id"]
    assert all(manifest["files"].values())
    for f in manifest["files"]["train"]:
        x, m, y = read_shard(folder, f)
        assert np.all(m[np.arange(len(y)), y])
    with (folder / f["file"]).open("ab") as bad:
        bad.write(b"wrong")
    with pytest.raises(ValueError, match="endommagé"):
        read_shard(folder, f)
    with pytest.raises(ValueError, match="éligible"):
        prepare(root, count=0, human_dir=raw)
    assert current_dataset(root)[0] == folder


def test_reject_corrupt_and_wrong_csv(tmp_path):
    obj = fixture(sample(2))
    obj["game"]["tricks"][2]["points"] += 1
    path = tmp_path / "test.txt.gz"
    with gzip.open(path, "wt") as f:
        json.dump(obj, f)
    with pytest.raises(ValueError, match="pli 3"):
        next(records(path, "swisslos")).replay()
    path = tmp_path / "trump.csv"
    path.write_text(",".join(map(str, [1]*9 + [0]*27 + [1, 12, 6])))
    with pytest.raises(ValueError):
        next(trump_rows(path))


def test_stats_and_download_policy(tmp_path, monkeypatch):
    import jass_chibre.sources as sources
    path = tmp_path / "stats.json"
    stats = [{"id": i, "mean": 50+i, "nr": 100 if i == 19 else 500, "std": 22} for i in range(20)]
    path.write_text(json.dumps(stats))
    assert select_players(read_stats(path)) == {"18", "17"}
    doc = tmp_path / "auth.json"
    doc.write_text("{}")
    monkeypatch.setattr(sources.urllib.request, "urlopen", lambda *a, **kw: pytest.fail("réseau inattendu"))
    with pytest.raises(ValueError):
        acquire(doc, tmp_path / "in")
    doc.write_text(json.dumps(dict(reference="test fabriqué", entrainement_autorise=True,
                                   fichiers=["statistiques"])))
    monkeypatch.setattr(sources.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(path.read_bytes()))
    assert "player_all_stat.json" in acquire(doc, tmp_path / "in")
    monkeypatch.setattr(sources.urllib.request, "urlopen", lambda *a, **kw: pytest.fail("cache ignoré"))
    acquire(doc, tmp_path / "in")


def test_local_replay_no_future_order(tmp_path):
    path = tmp_path / "local.jsonl"
    obj = export_record(sample(15, "romand"), (20, 100), match="partie-locale")
    path.write_text(json.dumps(obj))
    rec = next(records(path, "local"))
    observations = []
    rec.replay(lambda v, legal, a: observations.append((v, a)))
    assert all(v.player == 0 and v.score == (20, 100) for v, _ in observations)
    assert sum(a < BID for _, a in observations) == 9
    assert all(list(v.hand) == sorted(v.hand, key=CARD_ID.get) for v, _ in observations)


def test_hidden_hands_never_change_observation():
    deal = GameState().start_deal(seed=15)
    for _ in range(17):
        actor = deal.actor
        a, b = (actor+1) % 4, (actor+3) % 4
        x, mask = encode(deal.view_for(actor, (0, 100)))
        deal.hands[a], deal.hands[b] = deal.hands[b], deal.hands[a]
        altered = deal.view_for(actor, (0, 100))
        xx, mm = encode(altered)
        assert np.array_equal(x, xx) and np.array_equal(mask, mm)
        assert set(np.flatnonzero(mm)) == set(legal_actions(altered))
        deal.hands[a], deal.hands[b] = deal.hands[b], deal.hands[a]
        apply_action(deal, legal_actions(altered)[0])
