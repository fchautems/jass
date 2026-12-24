"""Installation locale, jamais de mise à jour du pilote ou du Python système."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def pip(*args):
    return subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir",
                           "--disable-pip-version-check", *args], check=True)


def cuda_backend():
    try:
        cap = subprocess.check_output(["nvidia-smi", "--query-gpu=compute_cap",
                                       "--format=csv,noheader"], text=True, timeout=10)
        arch = float(cap.splitlines()[0])
        if 6 <= arch < 7.5:
            return "cu118"
        if arch >= 7.5:
            return "cu128"
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        pass
    return "cpu"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("commande", nargs="?")
    p.add_argument("--device", choices=["auto", "cpu", "cu118", "cu128"], default="auto")
    a = p.parse_args()
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Utiliser INSTALLER.bat pour isoler les dépendances.")
    if not (3, 11) <= sys.version_info[:2] <= (3, 13):
        raise SystemExit("Version prise en charge sous Windows : Python 3.11 à 3.13 x64.")
    backend = cuda_backend() if a.device == "auto" else a.device
    print("Environnement", Path(sys.prefix).resolve(), "calcul", backend, flush=True)
    pip("numpy>=1.26,<2.3", "pytest>=8,<10", "filelock", "typing-extensions>=4.10", "networkx",
        "jinja2", "fsspec", "sympy>=1.13.3", "setuptools>=69")
    for candidate in dict.fromkeys((backend, "cpu")):
        try:
            pip("torch==2.7.1+" + candidate, "--index-url", "https://download.pytorch.org/whl/" + candidate)
            subprocess.run([sys.executable, "jass.py", "diagnostic", "--device",
                            "cpu" if candidate == "cpu" else "cuda"], check=True)
            break
        except subprocess.CalledProcessError:
            if candidate == "cpu":
                raise
            print("Accélération indisponible. Installation de secours sur CPU.")
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)
    print("Installation terminée. Lancer JOUER.bat ou PREPARER_DONNEES.bat.")


if __name__ == "__main__":
    main()
