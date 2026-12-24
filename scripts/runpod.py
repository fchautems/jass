"""Contrôleur Windows/Linux pour un pod déjà autorisé, créé et démarré par l'utilisateur."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

if __package__:
    from .pod_job import allowance
    from .transfert import ROOT, bundle, checksum, restore
else:
    from pod_job import allowance
    from transfert import ROOT, bundle, checksum, restore

sys.path.insert(0, str(ROOT / "src"))
LOCAL = Path(".local/transferts")


class SSH:
    def __init__(self, a):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", a.hote or "") or not 0 < a.port < 65536:
            raise ValueError("Hôte SSH direct et port valides requis")
        if not re.fullmatch(r"[a-zA-Z0-9-]+", a.pod or ""):
            raise ValueError("Identifiant de pod requis")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", a.session):
            raise ValueError("Nom de session invalide")
        self.host = "root@" + a.hote
        self.folder = "/workspace/jass-" + a.session
        self.options = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=12"]
        if a.cle:
            self.options += ["-i", str(a.cle)]
        self.port = str(a.port)
        self.check = f'test "$RUNPOD_POD_ID" = "{a.pod}"'

    def command(self, cmd):
        result = subprocess.run(["ssh", *self.options, "-p", self.port, self.host,
                                 f"{self.check} && {cmd}"], check=True, text=True, capture_output=True,
                                timeout=120)
        return result.stdout.strip()

    def send(self, path):
        subprocess.run(["scp", *self.options, "-P", self.port, str(path), f"{self.host}:{self.folder}/envoi.zip"],
                       check=True, timeout=3600)

    def receive(self, target):
        subprocess.run(["scp", *self.options, "-P", self.port, f"{self.host}:{self.folder}/retour.zip", str(target)],
                       check=True, timeout=3600)


def upload(ssh, path):
    # Un second déploiement doit choisir une session neuve pour protéger les poids distants.
    ssh.command(f"mkdir {ssh.folder}")
    ssh.send(path)
    check = checksum(path)
    ssh.command(f"cd {ssh.folder} && echo '{check}  envoi.zip' | sha256sum -c - && "
                "python -m zipfile -e envoi.zip . && python -c 'import torch,numpy; assert torch.cuda.is_available()'")
    print("Paquet transféré et vérifié dans", ssh.folder)


def launch(a, ssh):
    seconds = allowance(a.secondes, a.budget, a.prix)
    if not 1 <= a.workers <= 256:
        raise ValueError("Nombre de processus invalide")
    argv = ["python", "-u", "scripts/pod_job.py", "--pod", a.pod, "--secondes", str(a.secondes),
            "--prix", str(a.prix), "--budget", str(a.budget), "--workers", str(a.workers)]
    # Le verrou empêche de superposer deux superviseurs ou de réutiliser un ancien accusé.
    ssh.command(f"cd {ssh.folder} && test -f runs/principal/last.pt && "
                '(test -n "$RUNPOD_API_KEY" || command -v runpodctl) && mkdir supervision && '
                f"(nohup {shlex.join(argv)} > travail.log 2>&1 < /dev/null &)")
    print("Superviseur demandé. Limite estimée", seconds, "s. Vérifier la console du fournisseur.", flush=True)


def recover(a, ssh, wait=False):
    until = time.monotonic() + (allowance(a.secondes, a.budget, a.prix) if wait else 0)
    while True:
        raw = ssh.command(f"cd {ssh.folder} && if test -f pret.json; then cat pret.json; else echo attente; fi")
        if raw != "attente":
            break
        if time.monotonic() >= until:
            raise ValueError("Retour indisponible. Vérifier l’état de la supervision et le volume du pod.")
        time.sleep(5)
    status = json.loads(raw)
    target = LOCAL / f"retour-{a.session}.zip"
    temp = target.with_suffix(".partial")
    ssh.receive(temp)
    if checksum(temp) != status["sha256"]:
        raise ValueError("Archive de retour altérée, aucun modèle remplacé")
    if target.exists() and checksum(target) != status["sha256"]:
        raise FileExistsError("Un autre retour existe déjà pour cette session")
    os.replace(temp, target)
    dest = a.dest or Path("runs") / ("retour-" + a.session)
    step = restore(target, dest)
    print(f"Retour vérifié, étape {step}. Utiliser REPRENDRE.bat --run {dest} ou JOUER.bat --run {dest}.")
    if wait:
        try:
            ssh.command(f"cd {ssh.folder} && touch recu")
        except subprocess.SubprocessError:
            print("Archive locale valide. Contrôler l’arrêt du pod dans la console.")
    if status["code"]:
        raise RuntimeError("Le calcul distant a échoué. Le dernier état lisible a été récupéré.")


def pack(a):
    from jass_chibre.checkpoints import writer
    from jass_chibre.network import read_state
    path = a.archive or LOCAL / ("depart-" + a.session + ".zip")
    if path.exists():
        raise FileExistsError(f"Archive existante {path}. Utiliser une nouvelle session.")
    with writer(a.run):
        state = read_state(a.run / "last.pt")["training"]
        if state["phase"] == "imitation" and not a.avec_corpus:
            raise ValueError("Imitation en cours. Terminer localement ou inclure le corpus préparé si autorisé.")
        digest = bundle(a.run, path, deploy=True, corpus=a.donnees if a.avec_corpus else None)
    print("Paquet local", path, "SHA-256", digest)
    return path


def main(argv=None):
    from jass_chibre.series import active
    os.chdir(ROOT)
    p = argparse.ArgumentParser(description="Transfert vers un pod existant. Aucune création ni mise en marche.")
    p.add_argument("commande", choices=["plan", "paquet", "deployer", "lancer", "recuperer", "restaurer", "etat"],
                   nargs="?", default="plan")
    p.add_argument("--run", default=active(), type=Path)
    p.add_argument("--dest", type=Path)
    p.add_argument("--archive", type=Path)
    p.add_argument("--session", default="essai")
    p.add_argument("--hote")
    p.add_argument("--port", type=int, default=22)
    p.add_argument("--pod")
    p.add_argument("--cle", type=Path)
    p.add_argument("--avec-corpus", action="store_true")
    p.add_argument("--donnees", type=Path, default=Path("donnees"))
    p.add_argument("--secondes", type=int, default=3600)
    p.add_argument("--prix", type=float, default=0)
    p.add_argument("--budget", type=float, default=0)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--suivre", action="store_true")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "runpod":
        argv.pop(0)
    a = p.parse_args(argv)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", a.session):
        raise ValueError("Nom de session invalide")
    if a.commande == "plan":
        print("Simulation locale. Aucun accès à un compte ni démarrage de pod.")
        print("SSH", bool(shutil.which("ssh")), "SCP", bool(shutil.which("scp")),
              "état local", (a.run / "last.pt").is_file())
        if a.prix or a.budget:
            duration = allowance(a.secondes, a.budget, a.prix)
            print(f"Limite du superviseur {duration} s, estimation {duration*a.prix/3600:.4f} USD.")
        print("Voir RUNPOD.md. Commandes disponibles : paquet, deployer, lancer --suivre, etat, recuperer, restaurer.")
        return 0
    LOCAL.mkdir(exist_ok=True, parents=True)
    if a.commande == "paquet":
        pack(a)
    elif a.commande == "restaurer":
        if not a.archive or not a.dest:
            raise ValueError("Indiquer --archive et --dest")
        print("Étape récupérée", restore(a.archive, a.dest))
    else:
        ssh = SSH(a)
        if a.commande == "deployer":
            upload(ssh, pack(a))
        elif a.commande == "lancer":
            launch(a, ssh)
            if a.suivre:
                recover(a, ssh, wait=True)
        elif a.commande == "recuperer":
            recover(a, ssh)
        else:
            print(ssh.command(f"cd {ssh.folder} && tail -n 4 travail.log"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        print(f"Erreur — {exc}. En cas d’intervention distante, contrôler le pod dans la console.", file=sys.stderr)
        sys.exit(1)
