"""Encodage groupé facultatif. Le pont ne reçoit que des PlayerView et leurs coups légaux."""

import ctypes as ct
import os
import struct
import sys
from functools import lru_cache

import numpy as np

from .actions import CARD_ID, CONTRACTS, N_ACTIONS
from .features import VERSION, WIDTH, encode
from .native import library
from .options import UNDERCUTS

_ROW = struct.Struct("<32s6I13B3x9s9s36s36s2x")
_TRUMP = {value: i for i, value in enumerate((*CONTRACTS, None))}


@lru_cache(maxsize=128)
def _rules(opts):
    values = struct.pack("<8I", opts.target_score, opts.match_bonus, *(opts.multiplier(c) for c in CONTRACTS))
    bits = (opts.chibre, opts.announcements, opts.stoeck, opts.cut_with_suit, opts.obenabe, opts.undenufe)
    return values, sum(int(flag) << i for i, flag in enumerate(bits)), UNDERCUTS.index(opts.undercut)


def _pack(v, legal):
    values, flags, under = _rules(v.options)
    past = bytes((p << 6) | CARD_ID[c] for t in v.history for p, c in t.plays)
    current = bytes((p << 6) | CARD_ID[c] for p, c in v.current_trick)
    shown = bytes((a.player << 6) | CARD_ID[c] for a in v.revealed_announcements for c in a.cards)
    if len(shown) > 36 or len(past) != 4 * len(v.history):
        raise struct.error("Historique non compact")
    return _ROW.pack(
        values,
        *v.score,
        *v.trick_score,
        *v.bonus_score,
        _TRUMP[v.trump],
        v.player,
        v.dealer_starter if v.dealer_starter is not None else 4,
        v.chooser if v.chooser is not None else 4,
        v.chibred_by is not None,
        flags,
        under,
        len(current),
        len(v.history),
        len(v.hand),
        len(legal),
        len(shown),
        sum(1 << seat for seat in v.revealed_stoeck),
        bytes(CARD_ID[c] for c in v.hand),
        bytes(legal),
        past + current,
        shown,
    )


@lru_cache(maxsize=1)
def encoder():
    if sys.byteorder != "little" or (VERSION, WIDTH, N_ACTIONS, _ROW.size) != (1, 742, 43, 164):
        return None
    try:
        fn = getattr(library(), "encode_public_v1", None)
    except OSError:
        return None
    if fn is not None:
        fn.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_int]
        fn.restype = ct.c_int
    return fn


def encode_batch(rows, *, native_only=False):
    """Les mêmes deux tableaux sur toutes les machines, y compris sans bibliothèque native."""
    fn = None if not native_only and os.environ.get("JASS_ENCODE_PYTHON") == "1" else encoder()
    if fn is not None:
        try:
            buf = b"".join(_pack(view, legal) for view, legal in rows)
        except struct.error:
            pass  # Profils personnalisés hors des limites du format compact.
        else:
            x = np.zeros((len(rows), WIDTH), np.float32)
            mask = np.zeros((len(rows), N_ACTIONS), np.bool_)
            if fn(buf, x.ctypes.data, mask.ctypes.data, len(rows)):
                return x, mask
    if native_only:
        raise RuntimeError("Encodage C++ indisponible ou format incompatible")
    pairs = [encode(view, legal) for view, legal in rows]
    return tuple(map(np.stack, zip(*pairs, strict=True)))
