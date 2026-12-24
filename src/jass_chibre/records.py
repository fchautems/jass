"""Échange de donnes complètes. Seule la relecture par le moteur produit des observations."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path

from .actions import BID, CARD_BY_NAME, CARD_ID, CARDS, CONTRACTS, PASS, apply_action, legal_actions
from .bots import bot_action
from .engine import DealState, GameState, PlayerView
from .options import PROFILES, GameOptions

SPLITS = ("train", "validation", "test")


def digest(data: bytes) -> bytes:
    return hashlib.blake2b(data, digest_size=16, person=b"jass-split-v1").digest()


def split_for(group: bytes) -> str:
    bucket = int.from_bytes(group[:4], "little") % 100
    return "train" if bucket < 80 else "validation" if bucket < 90 else "test"


def hand_key(cards) -> bytes:
    return bytes(sorted(CARD_ID[c] for c in cards))


@dataclass
class Record:
    deal: DealState
    actions: list[int]
    score: tuple[int, int]
    players: tuple[str, ...]
    source: str
    seats: tuple[int, ...]
    # Pour les fichiers d'origine, chaque pli est contrôlé même si les joueurs ne sont pas retenus.
    checks: list[tuple[int, int, int]] | None = None
    match: str = ""

    @property
    def identity(self) -> bytes:
        return digest(b"".join(sorted(hand_key(h) for h in self.deal.hands.values())))

    @property
    def group(self) -> bytes:
        return digest(b"match" + self.match.encode()) if self.match else self.identity

    def replay(self, callback=None):
        for action in self.actions:
            actor = self.deal.actor
            if actor is None:
                raise ValueError("Action en trop")
            if callback is not None and actor in self.seats:
                view = self.deal.view_for(actor, self.score)
                legal = legal_actions(view)
                if action not in legal:
                    raise ValueError("Action illégale dans l’historique")
                callback(view, legal, action)
            before = len(self.deal.completed_tricks)
            apply_action(self.deal, action)
            if self.checks and len(self.deal.completed_tricks) != before:
                t = self.deal.completed_tricks[-1]
                if (t.lead_player, t.winner, t.points) != self.checks[before]:
                    raise ValueError(f"Entame, gagnant ou points incorrects au pli {before + 1}")
        if not self.deal.finished or sum(self.deal.trick_points_by_team.values()) != 157:
            raise ValueError("Donne incomplète")


def export_record(deal: DealState, score=(0, 0), seats=(0,), match="") -> dict:
    if not deal.finished:
        raise ValueError("La collecte exige une donne complète")
    return dict(version=1, options=deal.options.to_dict(), score=list(score), seats=list(seats), match=match,
                first=deal.dealer_starter, pushed=deal.chibred_by is not None, trump=CONTRACTS.index(deal.trump),
                tricks=[dict(cards=[CARD_ID[c] for _, c in t.plays], first=t.lead_player,
                             win=t.winner, points=t.points) for t in deal.completed_tricks])


def _parse(obj, source):
    if source == "swisslos":
        g = obj["game"]
        if g.get("jassTyp") != "SCHIEBER" or g["forehand"] not in (0, 1):
            raise ValueError("Variante ou entame inconnue")
        first = (g["dealer"] - 1) % 4
        pushed = g["forehand"] == 0
        options = PROFILES["tournoi"]
        score, seats = (0, 0), tuple(range(4))
        players = tuple(map(str, obj["player_ids"]))
        if g["dealer"] not in range(4) or len(set(players)) != 4 or len(players) != 4:
            raise ValueError("Joueurs ou donneur invalides")
        match = ""
    else:
        g = obj
        if g["version"] != 1:
            raise ValueError("Format local inconnu")
        first, pushed = g["first"], g["pushed"]
        options = GameOptions(**g["options"])
        score, seats = tuple(g["score"]), tuple(g["seats"])
        if len(score) != 2 or any(type(x) is not int or x < 0 for x in score):
            raise ValueError("Score invalide")
        if not seats or not set(seats) <= set(range(4)):
            raise ValueError("Aucun siège exploitable")
        players = tuple(map(str, range(4)))
        match = g.get("match", "")
    if first not in range(4) or g["trump"] not in range(6) or len(g["tricks"]) != 9:
        raise ValueError("Donne mal formée")
    actions = ([PASS] if pushed else []) + [BID + g["trump"]]
    hands = {i: [] for i in range(4)}
    checks = []
    for t in g["tricks"]:
        if len(t["cards"]) != 4 or t["first"] not in range(4):
            raise ValueError("Pli mal formé")
        for k, raw in enumerate(t["cards"]):
            if source == "swisslos":
                c = CARD_BY_NAME[raw]
            else:
                if type(raw) is not int or not 0 <= raw < BID:
                    raise ValueError("Carte invalide")
                c = CARDS[raw]
            hands[(t["first"] - k) % 4].append(c)
            actions.append(CARD_ID[c])
        checks.append((t["first"], t["win"], t["points"]))
    # Ne jamais transmettre l'ordre futur des choix dans le tableau de la main.
    for hand in hands.values():
        hand.sort(key=CARD_ID.get)
    game = GameState(options, next_dealer_starter=first)
    return Record(game.start_deal(hands), actions, score, players, source, seats, checks, match)


def records(path: Path, source: str):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                yield _parse(json.loads(line), source)
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                raise ValueError(f"Format invalide dans {path.name}, ligne {n}") from exc


def trump_rows(path: Path):
    """CSV sans en-tête, 36 bits, passe préalable, identifiant, choix (6 = chibre)."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        for n, row in enumerate(csv.reader(f), 1):
            if not row:
                continue
            try:
                if len(row) != 39 or any(v not in ("0", "1") for v in row[:37]):
                    raise ValueError("Colonnes invalides")
                hand = tuple(c for c, flag in zip(CARDS, row[:36], strict=False) if flag == "1")
                if len(hand) != 9:
                    raise ValueError("Neuf cartes requises")
                pushed = int(row[36])
                view = PlayerView(0, hand, (), None, None, (), (), (0, 0), 2 if pushed else 0, 0,
                                  chibred_by=2 if pushed else None, options=PROFILES["tournoi"])
                action = BID + int(row[38])
                if action not in legal_actions(view):
                    raise ValueError("Choix impossible")
                yield row[37], view, action
            except (ValueError, IndexError) as exc:
                raise ValueError(f"Choix invalide dans {path.name}, ligne {n}") from exc


def synthetic(count: int, seed: int, variants: dict[str, GameOptions]):
    """Le professeur heuristique regénère des démonstrations, sans aucune main d'autrui."""
    rng = random.Random(seed)
    for i in range(count):
        options = tuple(variants.values())[i % len(variants)]
        game = GameState(options)
        deal = game.start_deal(seed=rng.getrandbits(64))
        score = tuple(rng.randrange(options.target_score) for _ in range(2)) if i % 3 else (0, 0)
        while not deal.finished:
            view = deal.view_for(deal.actor, score)
            apply_action(deal, bot_action(view, "heuristique", rng))
        yield _parse(export_record(deal, score, range(4)), "heuristique")
