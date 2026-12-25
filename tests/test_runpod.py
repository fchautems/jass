import io
import json
import subprocess
import zipfile
from argparse import Namespace

import pytest

from jass_chibre import PROFILES
from jass_chibre.checkpoints import Run, Stop
from jass_chibre.learning import learn
from scripts import pod_job, runpod, transfert


def test_budget_estimate_and_dry_run(monkeypatch):
    assert pod_job.allowance(3600, 0.5, 1) == 1800
    assert pod_job.allowance(3600, 2, 1) == 3600
    for bad in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            pod_job.allowance(3600, bad, 1)
    with pytest.raises(ValueError):
        pod_job.allowance(20, 1, 0.5)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("pas de connexion"))
    assert runpod.main(["runpod"]) == 0
    with pytest.raises(ValueError):
        runpod.main(["lancer", "--pod", "xx", "--hote", "127.0.0.1"])
    with pytest.raises(ValueError):
        runpod.main(["deployer", "--pod", "xx", "--hote=-oCommande"])
    with pytest.raises(ValueError):
        runpod.main(["lancer", "--pod", "xx", "--hote", "localhost", "--session", "../../erreur"])


def test_portable_backup_and_no_secrets(tmp_path):
    run = Run(tmp_path / "initial", device="cpu", hidden=32)
    learn(run, Stop(), deals=8, profiles=PROFILES, parallel=4, generation=8, gate=0, deduction=True)
    for f in (".env", "secret.pem", "donnes.csv", "table.jsonl", "malveillant.pt"):
        (run.folder / f).write_text("DONNEE_PRIVEE")
    aux = run.folder / "v2/gen-000001"
    aux.mkdir(parents=True)
    (aux / "possession.pt").write_bytes(b"modele")
    (aux / "autre.pt").write_text("DONNEE_PRIVEE")
    out = tmp_path / "deploy.zip"
    transfert.bundle(run.folder, out, deploy=True)
    assert b"DONNEE_PRIVEE" not in out.read_bytes()
    assert not any(k.startswith("donnees/") for k in transfert.verify(out))
    assert {"src/jass_chibre/fast_features.py", "src/jass_chibre/teacher.py", "src/jass_chibre/joint.py", "native/features.hpp",
            "native/CMakeLists.txt", "scripts/validate_native.py"} <= transfert.verify(out).keys()
    received = tmp_path / "recu"
    assert transfert.restore(out, received) == run.meta["step"]
    assert not (received / "src").exists()
    assert (received / "v2/gen-000001/possession.pt").read_bytes() == b"modele"
    second = Run(received, device="cpu")
    assert (received / "possession-continue.pt").is_file()
    assert second.deduction["step"] == 2
    assert second.meta["pool"] == run.meta["pool"] and second.optim.state
    learn(second, Stop(), deals=4)
    assert second.deduction["step"] == 3
    assert second.meta["deals"] == 12
    with pytest.raises(FileExistsError):
        transfert.restore(out, received)
    with zipfile.ZipFile(out, "a") as archive:
        archive.writestr("../oops", "x")
    with pytest.raises(ValueError):
        transfert.restore(out, tmp_path / "non")
    assert not (tmp_path / "oops").exists()


def test_optional_encoder_uses_supervisor_deadline(tmp_path, monkeypatch):
    from threading import Event
    (tmp_path / "native").mkdir()
    (tmp_path / "native/CMakeLists.txt").touch()
    monkeypatch.setattr(pod_job, "ROOT", tmp_path)
    monkeypatch.setattr(pod_job.shutil, "which", lambda _: "cmake")
    monkeypatch.setattr(pod_job.time, "monotonic", lambda: 10)
    calls = []

    def step(cmd, end, cancel):
        calls.append((cmd, end))
        return 0

    monkeypatch.setattr(pod_job, "wait_for_training", step)
    assert not pod_job.prepare_encoder(30, Event())
    assert not calls
    assert pod_job.prepare_encoder(150, Event())
    assert len(calls) == 3 and all(end == 55 for _, end in calls)
    assert "validate" in calls[-1][0][-1]
    monkeypatch.setattr(pod_job, "wait_for_training", lambda *args: 2)
    assert not pod_job.prepare_encoder(150, Event())


def test_supervisor_no_real_network(tmp_path, monkeypatch):
    monkeypatch.setattr(pod_job, "ROOT", tmp_path)
    monkeypatch.setenv("RUNPOD_POD_ID", "pod-test")
    monkeypatch.setenv("RUNPOD_API_KEY", "test-only")
    events = []

    def stop(pod):
        events.append(("stop", pod))

    def wait(cmd, end, cancel):
        assert "test-only" not in cmd and cmd[cmd.index("--secondes") + 1] == "1710"
        events.append(("train", None))
        return 0

    monkeypatch.setattr(pod_job, "stop_pod", stop)
    monkeypatch.setattr(pod_job, "wait_for_training", wait)
    monkeypatch.setattr(pod_job, "bundle", lambda *a: "digest")
    monkeypatch.setattr(pod_job.signal, "signal", lambda *a: None)
    args = Namespace(pod="pod-test", secondes=3600, budget=0.5, prix=1, workers=2, attente=0)
    assert pod_job.supervise(args) == 0
    assert events == [("train", None), ("stop", "pod-test")]
    assert json.loads((tmp_path / "pret.json").read_text())["sha256"] == "digest"
    monkeypatch.setattr(pod_job, "bundle", lambda *a: (_ for _ in ()).throw(OSError("panne simulée")))
    with pytest.raises(OSError):
        pod_job.supervise(args)
    assert events.count(("stop", "pod-test")) == 2
    args.pod = "autre"
    with pytest.raises(ValueError):
        pod_job.supervise(args)
    assert events.count(("stop", "pod-test")) == 2


def test_stop_only_current_pod(monkeypatch):
    monkeypatch.setenv("RUNPOD_POD_ID", "test")
    monkeypatch.setenv("RUNPOD_API_KEY", "test-only")

    def fake(req, **kwargs):
        assert req.full_url == "https://api.runpod.io/v2/pods/test/action"
        assert json.loads(req.data) == {"action": "stop"}
        response = io.BytesIO()
        response.status = 204
        return response

    monkeypatch.setattr(pod_job.urllib.request, "urlopen", fake)
    pod_job.stop_pod("test")
    with pytest.raises(RuntimeError):
        pod_job.stop_pod("diff")
