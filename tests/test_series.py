import json

import pytest

from jass_chibre.checkpoints import Run, Stop
from jass_chibre.cli import main
from jass_chibre.dataset import file_hash
from jass_chibre.learning import learn
from jass_chibre.options import PROFILES
from jass_chibre.series import active


def test_double_click_after_rl_preserves_previous_series(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["preparer", "--donnes", "32"]) == 0
    assert main(["preentrainer", "--device", "cpu", "--epoques", "1"]) == 0
    assert main(["entrainer", "--device", "cpu", "--donnes", "8", "--generation", "8", "--selection", "4"]) == 0
    old = active()
    before = file_hash(old / "last.pt")
    assert main(["preentrainer", "--device", "cpu", "--epoques", "1"]) == 0
    new = active()
    assert old != new
    assert Run(new, device="cpu").meta["origine"] == "last.pt"
    assert main(["reprendre", "--device", "cpu", "--donnes", "3"]) == 0
    assert file_hash(old / "last.pt") == before
    assert Run(new, device="cpu").meta["deals"] == 3
    assert main(["evaluer", "--device", "cpu", "--serie", "--paires", "2", "--run", str(old)]) == 0
    assert len([1 for line in (old / "mesures.jsonl").read_text(encoding="utf-8").splitlines()
                if json.loads(line)["type"] == "repere"]) == 3
    assert main(["preentrainer", "--run", str(old), "--depuis", str(new / "last.pt")]) == 1
    assert active() == new


def test_game_count_does_not_fill_hundreds_of_tables(tmp_path):
    run = Run(tmp_path, hidden=32, device="cpu")
    learn(run, Stop(), profiles={"romand":PROFILES["romand"]}, games=1, parallel=192, gate=0)
    assert run.meta["games"] == 1
    assert len(run.meta["lanes"]) == 1 and 1 <= run.meta["deals"] <= 13


def test_active_path_cannot_escape(tmp_path):
    (tmp_path/"actif.json").write_text(json.dumps({"serie":"../autre"}))
    with pytest.raises(ValueError):
        active(tmp_path)
