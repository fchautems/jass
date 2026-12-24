"""Profils immuables. Même contrat de règles pour le jeu, le rejeu et les agents."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .model import CONTRACTS, Contract, NoTrump, Suit

UNDERCUTS = ("forced", "all_trumps", "free")


@dataclass(frozen=True, slots=True)
class GameOptions:
    target_score: int = 1000
    pique_double: bool = False
    chibre: bool = True
    announcements: bool = True
    stoeck: bool = True
    cut_with_suit: bool = True
    undercut: str = "forced"
    obenabe: bool = False
    undenufe: bool = False
    match_bonus: int = 100
    # Carreau, cœur, pique, trèfle, Obenabe, Undenufe.
    multipliers: tuple[int, ...] = (1, 1, 1, 1, 1, 1)

    def __post_init__(self) -> None:
        for field in ("pique_double", "chibre", "announcements", "stoeck", "cut_with_suit", "obenabe", "undenufe"):
            if type(getattr(self, field)) is not bool:
                raise ValueError(f"Option booléenne invalide pour {field}")
        if type(self.target_score) is not int or self.target_score <= 0:
            raise ValueError("Objectif strictement positif requis")
        if type(self.match_bonus) is not int or self.match_bonus < 0:
            raise ValueError("Prime de match invalide")
        if self.undercut not in UNDERCUTS:
            raise ValueError("Règle de sous-coupe inconnue")
        if not isinstance(self.multipliers, (tuple, list)) or len(self.multipliers) != len(CONTRACTS) or any(
            type(x) is not int or x <= 0 for x in self.multipliers
        ):
            raise ValueError("Six multiplicateurs entiers positifs requis")
        object.__setattr__(self, "multipliers", tuple(self.multipliers))

    @staticmethod
    def normal() -> "GameOptions":
        return GameOptions()

    @staticmethod
    def with_pique_double() -> "GameOptions":
        return GameOptions(target_score=1500, pique_double=True)

    @property
    def contracts(self) -> tuple[Contract, ...]:
        return tuple(c for c in CONTRACTS if isinstance(c, Suit)
                     or (self.obenabe if c == NoTrump.OBENABE else self.undenufe))

    def multiplier(self, contract: Contract) -> int:
        if self.pique_double and contract == Suit.SPADES:
            return 2
        return self.multipliers[CONTRACTS.index(contract)]

    def to_dict(self) -> dict:
        return asdict(self)


PROFILES = {
    "romand": GameOptions(),
    "pique": GameOptions.with_pique_double(),
    "tournoi": GameOptions(announcements=False, stoeck=False, obenabe=True, undenufe=True,
                            match_bonus=0, undercut="all_trumps"),
    "ouvert": GameOptions(target_score=2500, obenabe=True, undenufe=True,
                          multipliers=(1, 1, 2, 2, 3, 3), undercut="all_trumps"),
    "strict": GameOptions(chibre=False, cut_with_suit=False),
    "libre": GameOptions(undercut="free", announcements=False),
}


def profile(name: str) -> GameOptions:
    if name in PROFILES:
        return PROFILES[name]
    path = Path(name)
    if path.suffix != ".json" or not path.is_file():
        raise ValueError(f"Profil inconnu {name!r} (noms possibles {', '.join(PROFILES)} ou fichier JSON)")
    return GameOptions(**json.loads(path.read_text(encoding="utf-8-sig")))
