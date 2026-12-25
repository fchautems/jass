"""Superviseur autonome du pod existant. Ne crée, ne démarre et ne supprime aucun pod."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request

if __package__:
    from .transfert import ROOT, bundle
else:
    from transfert import ROOT, bundle

RESERVE = 90
STOP_MARGIN = 25


def allowance(seconds, budget, price):
    if not all(math.isfinite(x) and x > 0 for x in (seconds, budget, price)):
        raise ValueError("Durée, budget restant et tarif horaire strictement positifs requis")
    total = math.floor(min(seconds, 3600 * budget / price))
    if total <= RESERVE:
        raise ValueError(f"Durée disponible trop courte, prévoir plus de {RESERVE} secondes")
    return total


def stop_pod(pod):
    """Seul le pod courant peut être arrêté. Ni clé ni en-têtes dans les journaux."""
    if not pod or pod != os.environ.get("RUNPOD_POD_ID") or not re.fullmatch("[a-zA-Z0-9-]+", pod):
        raise RuntimeError("Identité du pod non vérifiée")
    token = os.environ.get("RUNPOD_API_KEY")
    if token:
        request = urllib.request.Request(f"https://api.runpod.io/v2/pods/{pod}/action",
                                         data=b'{"action":"stop"}',
                                         headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        for _ in range(2):
            try:
                with urllib.request.urlopen(request, timeout=6) as response:
                    if 200 <= response.status < 300:
                        return
            except OSError:
                time.sleep(1)
    subprocess.run(["runpodctl", "pod", "stop", pod], timeout=8, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_for_training(cmd, end, cancel, clock=time.monotonic):
    """Délai indépendant du processus PyTorch (initialisation et sauvegarde incluses)."""
    env = {k: v for k, v in os.environ.items() if k != "RUNPOD_API_KEY"}
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, start_new_session=True)
    while proc.poll() is None:
        if clock() >= end or cancel.wait(0.5):
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                return proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                return proc.wait(timeout=3)
    return proc.returncode


def prepare_encoder(end, cancel):
    """Compilation facultative dans le délai du superviseur, sans téléchargement."""
    if not (ROOT / "native/CMakeLists.txt").exists() or not shutil.which("cmake"):
        return False
    deadline = min(end - 30, time.monotonic() + 45)
    for cmd in (
        ["cmake", "-S", "native", "-B", "build/v2", "-DCMAKE_BUILD_TYPE=Release"],
        ["cmake", "--build", "build/v2", "--config", "Release"],
        [sys.executable, "-c", "import sys; sys.path[:0]=['src','scripts']; "
         "from validate_native import validate; validate(48,True)"],
    ):
        if cancel.is_set() or time.monotonic() >= deadline:
            return False
        try:
            if wait_for_training(cmd, deadline, cancel):
                return False
        except OSError:
            return False
    return True


def supervise(args):
    pod = args.pod
    if pod != os.environ.get("RUNPOD_POD_ID") or not re.fullmatch("[a-zA-Z0-9-]+", pod):
        raise ValueError("Mauvais pod ou variable RUNPOD_POD_ID manquante. Aucun entraînement.")
    limit = allowance(args.secondes, args.budget, args.prix)
    end = time.monotonic() + limit
    cancel = threading.Event()
    stopped = threading.Event()
    stopping = threading.Lock()

    def request_stop():
        with stopping:
            if not stopped.is_set():
                try:
                    stop_pod(pod)
                except (OSError, subprocess.SubprocessError, RuntimeError):
                    print("ALERTE — arrêt non confirmé. Vérifier la console RunPod immédiatement.", flush=True)
                    return False
                stopped.set()
            return True

    def watchdog():
        if not stopped.wait(max(0, end - STOP_MARGIN - time.monotonic())):
            request_stop()

    threading.Thread(target=watchdog, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: cancel.set())
    signal.signal(signal.SIGINT, lambda *_: cancel.set())
    code = 1
    try:
        if not os.environ.get("RUNPOD_API_KEY") and not shutil.which("runpodctl"):
            raise RuntimeError("Aucun mécanisme d’arrêt sur ce pod")
        duration = limit - RESERVE
        if duration >= 120 and (ROOT / "native/CMakeLists.txt").exists():
            if not prepare_encoder(end - RESERVE, cancel):
                os.environ["JASS_ENCODE_PYTHON"] = "1"
                print("Encodeur Python conservé.", flush=True)
            duration = max(1, int(end - RESERVE - time.monotonic()))
        print("Plafond estimé", limit, "s, apprentissage", duration, "s, marge", RESERVE, "s", flush=True)
        cmd = [sys.executable, "-u", "jass.py", "reprendre", "--device", "cuda",
               "--workers", str(args.workers), "--secondes", str(duration), "--sauvegarde", "20"]
        if not cancel.is_set() and time.monotonic() < end - RESERVE:
            code = wait_for_training(cmd, end - RESERVE + 5, cancel)
        archive = ROOT / "retour.zip"
        digest = bundle(ROOT / "runs/principal", archive)
        (ROOT / "pret.json").write_text(json.dumps({"sha256": digest, "code": code}), encoding="utf-8")
        print("Archive prête sur le volume persistant.", flush=True)
        # Le PC peut être hors ligne. Ne jamais attendre au-delà de la réserve prévue.
        until = min(end - STOP_MARGIN - 1, time.monotonic() + args.attente)
        while time.monotonic() < until and not (ROOT / "recu").exists() and not cancel.wait(1):
            pass
    finally:
        if not request_stop():
            raise SystemExit(3)
    return code


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pod", required=True)
    p.add_argument("--secondes", required=True, type=int)
    p.add_argument("--prix", required=True, type=float)
    p.add_argument("--budget", required=True, type=float)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--attente", type=int, default=45)
    args = p.parse_args()
    return supervise(args)


if __name__ == "__main__":
    sys.exit(main())
