from __future__ import annotations

import json
import random
import threading
import uuid
import webbrowser
from dataclasses import dataclass, field, replace
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .actions import CARD_ID, CONTRACTS, apply_action
from .bots import BOT_NAMES, bot_action
from .engine import CompletedTrick, DealState, GameState
from .model import Card, Contract, NoTrump, Rank, Suit, Team, TrumpChoice
from .options import PROFILES

HUMAN_PLAYER = 0

SUIT_SYMBOLS = {
    Suit.HEARTS: "♥",
    Suit.DIAMONDS: "♦",
    Suit.SPADES: "♠",
    Suit.CLUBS: "♣",
    NoTrump.OBENABE: "↑",
    NoTrump.UNDENUFE: "↓",
}
SUIT_LABELS = {
    Suit.HEARTS: "Cœur",
    Suit.DIAMONDS: "Carreau",
    Suit.SPADES: "Pique",
    Suit.CLUBS: "Trèfle",
    NoTrump.OBENABE: "Obenabe",
    NoTrump.UNDENUFE: "Undenufe",
}
RANK_LABELS = {
    Rank.SIX: "6",
    Rank.SEVEN: "7",
    Rank.EIGHT: "8",
    Rank.NINE: "9",
    Rank.TEN: "10",
    Rank.JACK: "V",
    Rank.QUEEN: "D",
    Rank.KING: "R",
    Rank.ACE: "A",
}


@dataclass
class WebSession:
    game: GameState = field(default_factory=GameState)
    deal: DealState | None = None
    messages: list[str] = field(default_factory=list)
    last_deal_summary: str | None = None
    table_trick: CompletedTrick | None = None

    folder: Path = Path("runs/principal")
    profile: str = "romand"
    partner: str = "heuristique"
    rivals: str = "heuristique"
    policies: dict = field(default_factory=dict)
    rng: random.Random = field(default_factory=random.Random)
    speed: int = 850
    endgame: int = 12
    search_v2: int = 0
    model_menu: tuple[str, ...] | None = None
    record: bool = False
    journal: Path = Path("donnees/table.jsonl")
    match: str = field(default_factory=lambda: uuid.uuid4().hex)
    number: int = 0

    def models(self):
        return {p.name: p for p in sorted(self.folder.glob("*.pt"))
                if p.name != "possession-continue.pt" and p.is_file() and not p.is_symlink()}

    def menu(self):
        if self.model_menu is None:
            self._menu_from(self.models())
        return self.model_menu

    def _menu_from(self, available):
        # Une page par coup. Ne pas y répéter deux fois les milliers de générations.
        gens = [n for n in available if n.startswith("gen-") and n[4:-3].isdigit()]
        hidden = set(gens[1:-5]) - {self.partner, self.rivals}
        self.model_menu = tuple(n for n in available if n not in hidden)

    def configure(self, query):
        def get(field, fallback):
            return query.get(field, [fallback])[0]
        key = get("profil", "romand")
        opts = PROFILES[key]
        target = int(get("objectif", "") or opts.target_score)
        if not 1 <= target <= 100000:
            raise ValueError("Objectif invalide")
        opts = replace(opts, target_score=target)
        if "personnalise" in query:
            opts = replace(opts, **{k: k in query for k in
                ("chibre", "announcements", "stoeck", "cut_with_suit", "obenabe", "undenufe")},
                undercut=get("undercut", opts.undercut), pique_double=False,
                multipliers=tuple(int(get(f"x{i}", "1")) for i in range(6)))
        speed = int(get("vitesse", "850"))
        if speed not in (125, 450, 850, 1500):
            raise ValueError("Vitesse invalide")
        endgame = int(get("fin", "12"))
        if endgame not in (0, 12, 32):
            raise ValueError("Profondeur de recherche invalide")
        search_v2 = int(get("v2", "0"))
        if search_v2 not in (0, 4, 12, 20, 32, 64):
            raise ValueError("Budget de recherche V2 invalide")
        if search_v2:
            from .native import library
            if library() is None:
                raise ValueError("Lancer COMPILER_V2.bat avant de choisir la recherche V2.")
        def player(field):
            value = get(field, "heuristique")
            if value != "generation":
                return value
            number = int(get(field + "_gen", "-1"))
            if number < 0:
                raise ValueError("Préciser le numéro de génération")
            return f"gen-{number:06d}.pt"

        partner = player("partenaire")
        rivals = player("adversaires")
        available = self.models()
        policies = {}
        for name in {partner, rivals}:
            if name not in BOT_NAMES:
                if name not in available:
                    raise ValueError("Modèle introuvable")
                from .network import NeuralPlayer
                policies[name] = NeuralPlayer(available[name])
                if search_v2:
                    from .teacher import attach, auxiliary_path
                    model = policies[name].model
                    aux = auxiliary_path(self.folder, model.snapshot["generation"])
                    if aux:
                        attach(model, aux)
        self.game = GameState(opts)
        self.profile, self.speed, self.record = key, speed, "collecte" in query
        self.endgame = endgame
        self.search_v2 = search_v2
        self.partner, self.rivals, self.policies = partner, rivals, policies
        self._menu_from(available)
        self.number, self.match = 0, uuid.uuid4().hex
        self.new_deal()

    def _action(self, seat):
        name = self.partner if seat == 2 else self.rivals
        view = self.deal.view_for(seat, self.game.score_tuple())
        if name in BOT_NAMES:
            return bot_action(view, name, self.rng)
        if self.search_v2:
            from .search import choose
            return choose(view, self.policies[name], self.search_v2)
        from .endgame import improve
        return improve(view, self.policies[name](view), self.endgame)

    def new_deal(self) -> None:
        self.deal = self.game.start_deal()
        self.number += 1
        self.messages = [f"Nouvelle donne. Le joueur {self.deal.chooser} choisit l'atout."]
        self.last_deal_summary = None
        self.table_trick = None
        self._auto_choose_trump_if_needed()

    def choose_trump_for_human(self, suit: Contract | None, chibre: bool = False) -> None:
        if self.deal is None:
            self.new_deal()
            return
        if self.deal.trump is not None:
            return
        if self.deal.chooser != HUMAN_PLAYER:
            self.messages.append("Ce n'est pas au joueur humain de choisir l'atout.")
            return
        if chibre:
            self.deal.choose_trump(HUMAN_PLAYER, TrumpChoice.pass_to_partner())
            self.messages.append("Vous avez chibré: votre partenaire choisit l'atout.")
        elif suit is not None:
            self.deal.choose_trump(HUMAN_PLAYER, TrumpChoice.direct(suit))
            self.messages.append(f"Vous choisissez {SUIT_LABELS[suit]} comme atout.")
        self._auto_choose_trump_if_needed()

    def play_human_card(self, card: Card) -> None:
        if self.deal is None or self.deal.trump is None:
            self.messages.append("Choisissez d'abord l'atout.")
            return
        if self.table_trick is not None:
            return
        if _current_player(self.deal) != HUMAN_PLAYER:
            self.messages.append("Ce n'est pas encore à vous de jouer.")
            return
        trick_count = len(self.deal.completed_tricks)
        try:
            self.deal.play_card(HUMAN_PLAYER, card)
            self.messages.append(f"Vous jouez {format_card_plain(card)}.")
        except ValueError as exc:
            self.messages.append(str(exc))
            return
        self._hold_new_completed_trick(trick_count)

    def _auto_choose_trump_if_needed(self) -> None:
        if self.deal is None:
            return
        while self.deal.trump is None and self.deal.chooser != HUMAN_PLAYER:
            chooser = self.deal.chooser
            apply_action(self.deal, self._action(chooser))
            if self.deal.trump is None:
                self.messages.append(f"Le joueur {chooser} chibre.")
            else:
                self.messages.append(f"Le joueur {chooser} choisit {SUIT_LABELS[self.deal.trump]}.")

    def step(self) -> None:
        """Avance d'une seule étape visible: un bot, ou transfert du pli terminé."""
        if self.deal is None:
            self.new_deal()
            return
        if self.table_trick is not None:
            self.table_trick = None
            if self.deal.finished:
                self._finish_deal_once()
            return
        self._auto_choose_trump_if_needed()
        if self.deal.trump is None or self.deal.finished:
            if self.deal.finished:
                self._finish_deal_once()
            return
        if _current_player(self.deal) == HUMAN_PLAYER:
            return
        trick_count = len(self.deal.completed_tricks)
        player = self.deal.actor
        apply_action(self.deal, self._action(player))
        plays = self.deal.current_trick or self.deal.completed_tricks[-1].plays
        card = plays[-1][1]
        self.messages.append(f"Bot {player} joue {format_card_plain(card)}.")
        self._hold_new_completed_trick(trick_count)

    def should_auto_advance(self) -> bool:
        if self.deal is None:
            return False
        if self.table_trick is not None:
            return True
        if self.deal.trump is None:
            return self.deal.chooser != HUMAN_PLAYER
        return not self.deal.finished and _current_player(self.deal) != HUMAN_PLAYER

    def _hold_new_completed_trick(self, previous_count: int) -> None:
        if self.deal is None or len(self.deal.completed_tricks) == previous_count:
            return
        self.table_trick = self.deal.completed_tricks[-1]
        trick = self.table_trick
        self.messages.append(f"Joueur {trick.winner} gagne le pli ({trick.points} points).")

    def _finish_deal_once(self) -> None:
        if self.deal is None or not self.deal.finished or self.last_deal_summary is not None:
            return
        points_02 = self.deal.deal_points_by_team[Team.TEAM_0_2]
        points_13 = self.deal.deal_points_by_team[Team.TEAM_1_3]
        self.last_deal_summary = f"Donne terminée. Vous +{points_02} · Adversaires +{points_13}."
        self.messages.append(self.last_deal_summary)
        if self.record:
            from .records import export_record
            try:
                self.journal.parent.mkdir(parents=True, exist_ok=True)
                with self.journal.open("a", encoding="utf-8") as f:
                    print(json.dumps(export_record(self.deal, self.game.score_tuple(), match=self.match)), file=f)
            except OSError:
                self.messages.append("Échec d’enregistrement de la donne sur le disque.")
        self.game.finish_deal_if_done()


SESSION = WebSession()


class JassRequestHandler(BaseHTTPRequestHandler):
    lock = threading.RLock()

    def handle_one_request(self):
        # Le navigateur peut ouvrir plusieurs connexions avant d'envoyer ses requêtes.
        self.connection.settimeout(15)
        return super().handle_one_request()

    @property
    def session(self):
        return getattr(self.server, "session", SESSION)

    def do_POST(self):  # noqa: N802
        with self.lock:
            self._post()

    def _post(self):
        if self.path == "/stats/arreter":
            from .dashboard import stop_request
            return stop_request(self, self.session.folder)
        if self.path != "/partie" or self.headers.get("Sec-Fetch-Site", "same-origin") == "cross-site":
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("Formulaire invalide")
            self.session.configure(parse_qs(self.rfile.read(length).decode()))
        except (ValueError, KeyError, RuntimeError, OSError, ImportError) as exc:
            self.session.messages.append(f"Impossible de lancer cette partie. {exc}")
        self._redirect("/")

    def do_GET(self):  # noqa: N802
        with self.lock:
            self._get()

    def _get(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        session = self.session
        if parsed.path == "/table.css":
            return self._send_html(Path(__file__).with_name("table.css").read_text(encoding="utf-8"), "text/css")
        if parsed.path == "/favicon.ico":
            return self.send_error(404)
        if parsed.path == "/stats":
            from .dashboard import page
            return self._send_html(page(session.folder))
        if parsed.path == "/stats/live":
            from .dashboard import live_json
            return self._send_html(live_json(session.folder), "application/json")
        if session.deal is None:
            session.new_deal()
        try:
            if parsed.path == "/new":
                if session.last_deal_summary and not session.game.is_game_over():
                    session.new_deal()
            elif parsed.path == "/choose":
                return self._handle_choose(query)
            elif parsed.path == "/play":
                return self._handle_play(query)
            elif parsed.path == "/step":
                session.step()
            elif parsed.path == "/":
                return self._send_html(render_page(session))
            else:
                return self.send_error(404)
        except (ValueError, KeyError) as exc:
            session.messages.append(str(exc))
        self._redirect("/")

    def log_message(self, format: str, *args: object) -> None:
        return

    def _handle_choose(self, query: dict[str, list[str]]) -> None:
        if "chibre" in query:
            self.session.choose_trump_for_human(None, chibre=True)
        else:
            suit = _parse_suit(query.get("suit", [""])[0])
            self.session.choose_trump_for_human(suit)
        self._redirect("/")

    def _handle_play(self, query: dict[str, list[str]]) -> None:
        card = _parse_card(query.get("card", [""])[0])
        if card is None:
            self.session.messages.append("Carte inconnue.")
        else:
            self.session.play_human_card(card)
        self._redirect("/")

    def _redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def _send_html(self, html: str, content_type="text/html") -> None:
        data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


BOT_LABELS = {"heuristique": "Heuristique", "aleatoire": "Aléatoire", "simple": "Simple",
              "best.pt": "Meilleur réseau", "last.pt": "Réseau actuel",
              "imitation-best.pt": "Meilleure imitation", "imitation.pt": "Dernière imitation"}
PROFILE_LABELS = {"romand": "Chibre romand", "pique": "Pique double", "tournoi": "Tournoi · 157",
                  "ouvert": "Six contrats", "strict": "Sans chibre", "libre": "Sous-coupe libre"}


def _select(name, title, choices, current):
    items = "".join(f'<option value="{escape(str(k))}"{" selected" if k == current else ""}>'
                    f'{escape(str(label))}</option>' for k, label in choices.items())
    return f'<label>{title}<select name="{name}">{items}</select></label>'


def _settings(session):
    opts = session.game.options
    choices = {name: BOT_LABELS.get(name, name) for name in (*BOT_NAMES, *session.menu())}
    choices["generation"] = "Autre génération par numéro…"
    controls = [
        _select("profil", "Variante", PROFILE_LABELS, session.profile),
        f'<label>Objectif <input name="objectif" min="1" max="100000" type="number" placeholder="{opts.target_score}"></label>',
        _select("partenaire", "Partenaire", choices, session.partner),
        '<label hidden>Génération partenaire<input name="partenaire_gen" type="number" min="0"></label>',
        _select("adversaires", "Adversaires", choices, session.rivals),
        '<label hidden>Génération adverse<input name="adversaires_gen" type="number" min="0"></label>',
        _select("vitesse", "Rythme des coups", {125: "Express", 450: "Rapide", 850: "Normal", 1500: "Lent"}, session.speed),
        _select("v2", "Réseaux · réflexion", {0: "V1 · fin de donne", 4: "V2 · rapide (4 tirages)",
                 12: "V2 · normal (12 tirages)", 20: "V2 · approfondi (20 tirages)",
                 32: "V2 · long (32 tirages)", 64: "V2 · très long (64 tirages)"}, session.search_v2),
        _select("fin", "V1 uniquement · trois derniers plis", {0: "Réseau seul", 12: "Recherche · 12 tirages",
                                                      32: "Recherche · 32 tirages"}, session.endgame),
    ]
    toggles = {"chibre": "Chibre", "announcements": "Annonces", "stoeck": "Stöck", "cut_with_suit": "Coupe avec la couleur",
               "obenabe": "Obenabe", "undenufe": "Undenufe"}
    boxes = "".join(f'<label class="toggle"><input type="checkbox" name="{k}"'
                    f'{" checked" if getattr(opts, k) else ""}>{label}</label>' for k, label in toggles.items())
    factors = "".join(f'<label>{SUIT_SYMBOLS[suit]}<input aria-label="Multiplicateur {SUIT_LABELS[suit]}" name="x{i}" '
                      f'type="number" min="1" max="20" value="{opts.multiplier(suit)}"></label>'
                      for i, suit in enumerate(CONTRACTS))
    undercut = _select("undercut", "Sous-coupe", {"forced": "Seulement si forcée", "all_trumps": "Uniquement des atouts",
                                                 "free": "Libre"}, opts.undercut)
    presets = {k: dict(**p.to_dict(), factors=[p.multiplier(s) for s in CONTRACTS]) for k, p in PROFILES.items()}
    return f"""<dialog id="settings"><form action="/partie" method="post">
    <div class="row"><h2>Nouvelle partie</h2><button type="button" class="close" aria-label="Fermer"
    onclick="this.closest('dialog').close()">×</button></div>
    <div class="fields">{''.join(controls)}
    <label class="toggle"><input type="checkbox" name="collecte" {'checked' if session.record else ''}>
    Enregistrer mes donnes sur ce PC pour l’imitation</label></div>
    <details><summary>Personnaliser les règles</summary>
    <label class="toggle"><input type="checkbox" name="personnalise" {'checked' if opts != PROFILES[session.profile] else ''}>
    Utiliser les réglages ci-dessous</label>
    <div class="fields options">{boxes}{undercut}</div><p>Multiplicateurs des contrats</p><div class="factors">{factors}</div>
    </details><p>La nouvelle partie remplace celle en cours.</p>
    <button class="button primary">Distribuer les cartes</button></form></dialog>
    <script>
    const presets={json.dumps(presets)};
    const form=document.querySelector('#settings form');
    const fields=form.elements;
    fields.v2.onchange=()=>{{
      fields.fin.disabled=fields.v2.value!=='0';
      fields.fin.parentElement.style.display=fields.fin.disabled?'none':'grid';
    }};
    fields.v2.onchange();
    for(const key of ['partenaire','adversaires']) {{
      const number=fields[key+'_gen'];
      fields[key].onchange=()=>{{
        number.required=fields[key].value==='generation';
        number.disabled=!number.required;
        number.parentElement.style.display=number.required?'grid':'none';
        number.parentElement.hidden=!number.required;
      }};
      fields[key].onchange();
    }}
    fields.profil.onchange=()=>{{
      const p=presets[fields.profil.value];
      fields.objectif.value=''; fields.objectif.placeholder=p.target_score;
      fields.personnalise.checked=false;
      for (const k of Object.keys(p)) if(fields[k] && fields[k].type==='checkbox') fields[k].checked=p[k];
      fields.undercut.value=p.undercut;
      p.factors.forEach((v,i)=>fields['x'+i].value=v);
    }};
    form.querySelector('details').onchange=e=>{{
      if(e.target!==fields.personnalise) fields.personnalise.checked=true;
    }};
    </script>"""


def render_page(session: WebSession) -> str:
    deal = session.deal
    if deal is None:
        return _layout('<h1>Jass Chibre romand</h1><a href="/new">Nouvelle donne</a>')
    status = "À vous de jouer" if deal.actor == 0 else f"Joueur {deal.actor} à la main"
    if session.table_trick is not None:
        status = f"Pli remporté par J{session.table_trick.winner} · {session.table_trick.points} pts"
    elif deal.trump is None:
        status = "Vous choisissez l’atout"
    elif deal.finished:
        status = "Partie terminée" if session.game.is_game_over() else "Donne terminée"
    action = ""
    if deal.trump is None and deal.chooser == HUMAN_PLAYER:
        action = _trump_choice_html(deal)
    elif deal.finished and session.table_trick is None:
        action = ('<button class="button primary" onclick="settings.showModal()">Rejouer</button>'
                  if session.game.is_game_over() else '<a class="button primary" href="/new">Nouvelle donne</a>')
    announcements = " · ".join(
        f"J{a.player} {' '.join(format_card_plain(c) for c in a.cards)} ({a.points})"
        for a in deal.revealed_announcements
    )
    stock = " · ".join(f"J{p} stöck" for p in sorted(deal.revealed_stoeck))
    info = " · ".join(x for x in (announcements, stock) if x) or "Aucune annonce révélée"
    def player_label(name):
        label = escape(BOT_LABELS.get(name, name))
        if name in session.policies:
            generation = session.policies[name].model.snapshot.get("generation")
            if generation is not None:
                return f"G{generation}" if name.startswith("gen-") else f"{label} · G{generation}"
        return label

    labels = [player_label(n) for n in (session.partner, session.rivals)]
    mode = ""
    if session.policies:
        mode = (f"<br>V2 · {session.search_v2} tirages" if session.search_v2 else
                f"<br>V1 · fin de donne ({session.endgame} tirages)" if session.endgame else "<br>V1 · réseau seul")
    msg = escape(session.messages[-1]) if session.messages else ""
    main = f"""<header class="topbar">
      <div class="brand"><span class="flag" aria-hidden="true">✚</span><h1 aria-label="Jass Chibre romand">Jass <span>Chibre romand</span></h1></div>
      <div class="nav"><a target="_blank" href="/stats">Statistiques ↗</a>
      <button class="button" onclick="settings.showModal()">Nouvelle partie</button></div></header>
    <main><section class="game">
    <div class="meta row"><span>{PROFILE_LABELS[session.profile]} &nbsp; · &nbsp; {"Nouvelle donne" if not deal.completed_tricks and not deal.current_trick else "Donne"} {session.number or 1}</span>
    <span>Pli {min(9, len(deal.completed_tricks) + (0 if session.table_trick else 1))} / 9</span></div>
    {_table_layout_html(session)}
    <div class="turn"><b>{status}</b>{action}</div>
    {_hand_html(deal, session.table_trick is not None)}
    </section><aside class="sidebar">{_scoreboard_html(session)}
    {_last_trick_html(session)}
    <div class="panel notes"><h2>À la table</h2><p>{info}</p><p aria-live="polite">{msg}</p></div>
    <div class="lineup">Partenaire · {labels[0]}<br>Adversaires · {labels[1]}{mode}</div></aside></main>
    {_settings(session)}
    """
    return _layout(main, session.should_auto_advance(), session.speed * (2 if session.table_trick else 1))


def _layout(content: str, auto_advance: bool = False, delay=850) -> str:
    script = ""
    if auto_advance:
        script = f"""<script>
        function advance() {{
          if (document.querySelector('dialog[open]')) return setTimeout(advance, 200);
          window.location.replace('/step');
        }}
        setTimeout(advance, {delay});
        </script>"""
    return f"""<!doctype html>
    <html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Jass · Chibre romand</title><link rel="stylesheet" href="/table.css">
    <link rel="icon" href="data:,"></head><body>{content}{script}</body></html>"""


def _scoreboard_html(session: WebSession) -> str:
    deal = session.deal
    game_score = session.game.score_tuple()
    if deal is None:
        trick_02 = trick_13 = 0
        bonus_02 = bonus_13 = 0
        trump = "—"
    else:
        trick_02 = _visible_trick_total(deal, Team.TEAM_0_2)
        trick_13 = _visible_trick_total(deal, Team.TEAM_1_3)
        bonus_02 = _visible_bonus_total(deal, Team.TEAM_0_2)
        bonus_13 = _visible_bonus_total(deal, Team.TEAM_1_3)
        trump = "pas choisi" if deal.trump is None else f"{SUIT_SYMBOLS[deal.trump]} {SUIT_LABELS[deal.trump]}"
    if deal is not None and deal.trump:
        trump = f"{trump} ×{deal.options.multiplier(deal.trump)}"
    return f"""<section class="scoreboard panel">
    <div class="row"><h2>Total partie</h2><small>But {session.game.options.target_score}</small></div>
    <div class="totals"><div>Vous<strong>{game_score[0]}</strong></div>
    <span>–</span><div>Eux<strong>{game_score[1]}</strong></div></div>
    {_game_winner_html(session.game)}
    <div class="scorebox"><strong>Atout</strong><b>{trump}</b></div>
    <div class="scorebox"><strong>Plis donne</strong>Vous {trick_02} · Eux {trick_13} / 157</div>
    <div class="scorebox"><strong>Annonces + stöck</strong>Vous {bonus_02} · Eux {bonus_13}</div>
    </section>"""


def _game_winner_html(game: GameState) -> str:
    winner = game.winning_team()
    if winner is None:
        return "Égalité" if game.is_game_over() else ""
    label = "Vous gagnez" if winner == Team.TEAM_0_2 else "Les adversaires gagnent"
    return f"<p class=winner>{label} la partie</p>"


def _visible_trick_total(deal: DealState, team: Team) -> int:
    return deal.trick_points_by_team[team]


def _visible_bonus_total(deal: DealState, team: Team) -> int:
    return deal.ordinary_announcement_points_by_team[team] + deal.stoeck_points_by_team[team]


def _table_layout_html(session: WebSession) -> str:
    assert session.deal is not None
    deal = session.deal
    return f"""<section class="table-grid" aria-label="Table de jeu">
{_player_seat_html(deal, 2, 'partner', 'Partenaire')}
{_player_seat_html(deal, 1, 'left', 'Adversaire 1')}
<div class="table-center">{_current_trick_html(session)}</div>
{_player_seat_html(deal, 3, 'right', 'Adversaire 3')}
{_player_seat_html(deal, 0, 'you', 'Vous')}
</section>"""


def _player_seat_html(deal: DealState, player: int, css_class: str, label: str) -> str:
    count = len(deal.hands[player])
    marker = " •" if deal.actor == player else ""
    if player == 0:
        return '<div class="player-seat you">Vous · J0</div>'
    backs = "".join('<span class="card small back" aria-hidden="true"></span>' for _ in range(min(count, 9)))
    return f'<div class="player-seat {css_class}">{escape(label)}{marker}<div>{backs}</div><small>{count} cartes</small></div>'


def _current_trick_html(session: WebSession) -> str:
    assert session.deal is not None
    trick_on_table = session.table_trick
    plays = dict(trick_on_table.plays if trick_on_table is not None else session.deal.current_trick)
    slots = []
    for player in (2, 1, 3, 0):
        card = plays.get(player)
        card_html = format_card(card) if card is not None else '<span class="card empty">—</span>'
        slots.append(f'<div class="play-slot p{player}"><span>J{player}</span>{card_html}</div>')
    return '<div class="current-trick">' + "".join(slots) + "</div>"


def _last_trick_html(session: WebSession) -> str:
    assert session.deal is not None
    visible_tricks = list(session.deal.completed_tricks)
    if session.table_trick is not None and visible_tricks and visible_tricks[-1] == session.table_trick:
        visible_tricks = visible_tricks[:-1]
    if not visible_tricks:
        content = '<p><em>Aucun pli terminé.</em></p>'
    else:
        trick = visible_tricks[-1]
        cards = "".join(f'<span>J{player} {format_card(card)}</span>' for player, card in trick.plays)
        content = f'<div class="last-trick-cards">{cards}</div><p>Gagnant: joueur {trick.winner} · {trick.points} points</p>'
    return f'<aside class="last-trick panel"><h2>Dernier pli</h2>{content}</aside>'


def _trump_choice_html(deal: DealState) -> str:
    buttons = "".join(
        f'<a class="button" href="/choose?suit={suit.name}">{SUIT_SYMBOLS[suit]} {SUIT_LABELS[suit]}</a>' for suit in deal.options.contracts
    )
    chibre_button = '' if deal.chibred_by is not None or not deal.options.chibre else '<a class="button secondary" href="/choose?chibre=1">Chibrer</a>'
    return f'<div class="choices" aria-label="Choisir l\'atout">{buttons}{chibre_button}</div>'


def _hand_html(deal: DealState, paused=False) -> str:
    legal = set(deal.legal_cards_for(HUMAN_PLAYER)) if not paused and deal.trump is not None and _current_player(deal) == HUMAN_PLAYER else set()
    cards = []
    for card in sorted(deal.hands[HUMAN_PLAYER], key=CARD_ID.get):
        css = "card legal" if card in legal else "card disabled" if legal else "card waiting"
        label = format_card_label(card)
        if card in legal:
            cards.append(f'<a class="{css}" href="/play?card={card.suit.name}|{card.rank.name}">{label}</a>')
        else:
            cards.append(f'<span class="{css}">{label}</span>')
    return '<div class="rack"><div aria-label="Votre main" class="hand">' + "".join(cards) + "</div></div>"


def format_card(card: Card) -> str:
    color = "red" if card.suit in (Suit.HEARTS, Suit.DIAMONDS) else "black"
    return f"<span class='card {color}'>{RANK_LABELS[card.rank]}{SUIT_SYMBOLS[card.suit]}</span>"


def format_card_label(card: Card) -> str:
    color = "red" if card.suit in (Suit.HEARTS, Suit.DIAMONDS) else "black"
    label = f"{RANK_LABELS[card.rank]}{SUIT_SYMBOLS[card.suit]}"
    return f'<span class="{color} face" data-label="{label}" data-suit="{SUIT_SYMBOLS[card.suit]}">{label}</span>'


def format_card_plain(card: Card) -> str:
    return f"{RANK_LABELS[card.rank]}{SUIT_SYMBOLS[card.suit]}"


def _current_player(deal: DealState) -> int | None:
    return deal.actor


def _parse_suit(value: str) -> Contract | None:
    return next((mode for mode in CONTRACTS if mode.name == value), None)


def _parse_card(value: str) -> Card | None:
    try:
        suit_name, rank_name = value.split("|", 1)
        return Card(Suit[suit_name], Rank[rank_name])
    except (KeyError, ValueError):
        return None


def run(host: str = "127.0.0.1", port: int = 8000, browser=False, folder=Path("runs/principal")) -> None:
    session = WebSession(folder=Path(folder))
    available = session.models()
    best = next((name for name in ("best.pt", "last.pt", "imitation-best.pt") if name in available), "heuristique")
    try:
        from .native import library
        session.configure({"partenaire": [best], "adversaires": [best],
                           "v2": ["12" if best in available and library() is not None else "0"]})
    except (ValueError, RuntimeError, OSError, ImportError) as exc:
        print(f"Modèle non chargé ({exc}). Table avec les bots heuristiques.")
        session.configure({})
    with ThreadingHTTPServer((host, port), JassRequestHandler) as server:
        server.session = session
        url = f"http://{host}:{server.server_port}/"
        print(f"Table locale sur {url} — Ctrl+C pour fermer.", flush=True)
        if browser:
            threading.Timer(0.4, webbrowser.open, args=(url,)).start()
        server.serve_forever()


def main() -> None:
    run()


if __name__ == "__main__":
    main()
