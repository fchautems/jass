"""Pont local facultatif. Aucun binaire distribué."""

import ctypes as ct
import sys
from functools import lru_cache
from pathlib import Path

from .actions import CARD_ID
from .options import UNDERCUTS


def mask(cards):
    return sum(1 << CARD_ID[c] for c in cards)


def flags(opts):
    return (int(opts.cut_with_suit), UNDERCUTS.index(opts.undercut), opts.match_bonus)


@lru_cache(maxsize=1)
def library():
    folder = Path(__file__).resolve().parents[2] / "build" / "v2"
    ext = {"win32": "dll", "darwin": "dylib"}.get(sys.platform, "so")
    path = folder / ("jass_v2." + ext)
    if not path.exists():
        return None
    dll = ct.CDLL(str(path))
    dll.replay_v2.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_int]
    dll.replay_v2.restype = None
    return dll
