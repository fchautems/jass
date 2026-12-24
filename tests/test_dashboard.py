import json
from types import SimpleNamespace

import pytest

from jass_chibre.checkpoints import Run, Stop, writer
from jass_chibre.dashboard import _curves, snapshot, stop_request
from jass_chibre.evaluation import progress


def test_comparable_measurements_and_deltas():
    delta = progress([8, 12, 13], [5, 9, 10])
    assert delta == {"gain_initial": 3, "ic_gain": [3, 3]}
    with pytest.raises(ValueError):
        progress([1], [1, 2])
    record = dict(profil="romand", contre="heuristique", paires=96, graine=3, ecart=2.5,
                  taux_victoire=0.52, generation=1, depart={"ecart": -1, "taux_victoire": 0.49})
    data = _curves([record, dict(record, generation=2, graine=7), dict(record, generation=3, paires=120)])
    assert [p["generation"] for p in data["romand"]["points"]] == [0, 3]


def test_incomplete_log_then_refresh(tmp_path):
    path = tmp_path / "mesures.jsonl"
    path.write_bytes(b'{"type":"rl","donnes":1}\n{"type":"rl"')
    assert snapshot(tmp_path)["last"]["donnes"] == 1
    with path.open("ab") as out:
        out.write(b',"donnes":2}\n')
    assert snapshot(tmp_path)["last"]["donnes"] == 2


def test_stop_session_scoped_and_local(tmp_path):
    run = Run(tmp_path, device="cpu", hidden=32)
    replies = []
    host = "127.0.0.1:8001"
    headers = {"Host": host, "Origin": "https://example.org"}
    request = SimpleNamespace(server=SimpleNamespace(server_port=8001), headers=headers, path="/stats/arreter",
                              send_response=replies.append, send_error=replies.append, end_headers=lambda: None)
    with writer(tmp_path), Stop() as stop:
        stop.watch(run, "deals", 0, 30)
        info = snapshot(tmp_path)
        assert info["session"] and info["running"] and info["task"]["max"] == 30
        headers["X-Jass-Session"] = info["session"]
        stop_request(request, tmp_path)
        assert replies.pop() == 403
        headers["Origin"] = "http://" + host
        stop_request(request, tmp_path)
        assert replies.pop() == 202 and stop
        assert snapshot(tmp_path)["stopping"]
        run.new_optimizer(0.001)
        run.save()
    assert snapshot(tmp_path)["status"] == "sauve"
    assert json.loads((tmp_path / ".suivi.json").read_text())["etape"] == 0
    with writer(tmp_path), Stop() as resumed:
        resumed.watch(run, "deals", 0, 30)
        stop_request(request, tmp_path)
        assert replies.pop() == 409 and not resumed
