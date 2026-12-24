"""Point d'entrée depuis une extraction du dépôt, sans installation globale."""
from __future__ import annotations

import multiprocessing
import os
import sys
from pathlib import Path


def bootstrap():
    root = Path(__file__).resolve().parent
    os.chdir(root)
    sys.path.insert(0, str(root / "src"))
    temp = root / ".local" / "temp"
    temp.mkdir(exist_ok=True, parents=True)
    for name in ("TEMP", "TMP", "TMPDIR"):
        os.environ[name] = str(temp)
    for name, directory in (("CUDA_CACHE_PATH", "cuda"), ("TORCH_HOME", "torch"),
                            ("TORCHINDUCTOR_CACHE_DIR", "inductor"), ("TRITON_CACHE_DIR", "triton")):
        os.environ[name] = str(root / ".local" / directory)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    bootstrap()
    from jass_chibre.cli import main
    sys.exit(main())
