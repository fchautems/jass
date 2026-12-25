"""Tables synchronisées par décision. Aucun réseau n'accède aux objets de simulation."""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .actions import CARD_ID, apply_action, legal_actions
from .bots import BOT_NAMES, bot_action
from .engine import GameState
from .fast_features import encode_batch
from .network import predict_arrays
from .options import GameOptions

LEARNER = "apprenant"


def ownership_labels(deal, player):
    """Cible privée après la décision, jamais un argument d'inférence."""
    y = np.full(36, -100, dtype=np.int8)
    for seat, hand in deal.hands.items():
        if seat != player:
            owner = (player - seat) % 4 - 1
            for card in hand:
                y[CARD_ID[card]] = owner
    return y


@dataclass
class Table:
    options: GameOptions
    seed: int
    policies: tuple[str, str]
    score: tuple[int, int] = (0, 0)
    starter: int | None = None
    moves: list = field(default_factory=list)

    def __post_init__(self):
        self.rng = random.Random(self.seed ^ 0xF124)
        self.game = GameState(self.options, next_dealer_starter=self.starter)
        self.game.score.update(enumerate(self.score))
        self.deal = self.game.start_deal(seed=self.seed)

    def finish(self):
        self.game.finish_deal_if_done()
        return self.game.score_tuple(), self.game.next_dealer_starter, self.game.is_game_over()


def play_batch(tables, models, device, rng=None, endgame=0, v2=0, *, deduction=False):
    """Un passage par réseau et par tour pour tout le groupe de tables."""
    for _ in range(38):  # chibre éventuel, contrat puis 36 poses
        pending = defaultdict(list)
        active = False
        for t in tables:
            seat = t.deal.actor
            if seat is None:
                continue
            active = True
            who = t.policies[seat % 2]
            view = t.deal.view_for(seat, t.score)
            legal = legal_actions(view)
            if len(legal) == 1:
                apply_action(t.deal, legal[0])
            elif who in BOT_NAMES:
                apply_action(t.deal, bot_action(view, who, t.rng, legal))
            else:
                pending[who].append((t, seat, legal, view))
        for who, batch in pending.items():
            training = who == LEARNER
            x, masks = encode_batch([(public, moves) for _, _, moves, public in batch])
            actions, logp, values = predict_arrays(models[who], x, masks, device,
                                                    rng=rng if training else None, actions_only=not training)
            for i, (t, seat, _, public) in enumerate(batch):
                if training:
                    move = (seat % 2, x[i], masks[i], int(actions[i]), logp[i], values[i])
                    if deduction:
                        # Même vue publique que le joueur, cible avant de poser la carte.
                        y = ownership_labels(t.deal, seat) if public.trump is not None else np.full(36, -100, np.int8)
                        move += (y,)
                    t.moves.append(move)
                action = int(actions[i])
                if v2 and who == "candidat":
                    from .search import refine
                    action = refine(public, models[who], action, v2)
                elif endgame and who == "candidat":
                    from .endgame import improve
                    action = improve(public, action, endgame)
                apply_action(t.deal, action)
        if not active:
            break
    if not all(t.deal.finished for t in tables):
        raise RuntimeError("Une table n’a pas terminé sa donne")


def team_returns(t: Table, score, finished):
    """Le zéro de la récompense se situe à égalité. La même cible vaut pour les deux partenaires."""
    diff = t.deal.deal_points_by_team[0] - t.deal.deal_points_by_team[1]
    result = diff / 157
    if finished:
        result += 0.6 * np.sign(score[0] - score[1])
    result = float(np.clip(result, -4, 4))
    return result, -result


def rollout(jobs, model, opponent, device, seed, *, deduction=False):
    """Retourne les décisions de la politique courante seulement, jamais celles de l'adversaire figé."""
    models = {LEARNER: model}
    if opponent is not None:
        models["ancien"] = opponent
    tables = [Table(**job) for job in jobs]
    play_batch(tables, models, device, np.random.default_rng(seed), deduction=deduction)
    rows, states = [], []
    for t in tables:
        score, starter, finished = t.finish()
        rewards = team_returns(t, score, finished)
        if deduction:
            rows.extend((*move, rewards[team], label) for team, *move, label in t.moves)
        else:
            rows.extend((*move, rewards[team]) for team, *move in t.moves)
        states.append(((0, 0), None) if finished else (score, starter))
    arrays = tuple(np.stack(items) for items in zip(*rows, strict=True)) if rows else ()
    return arrays, states
