"""Suivi local et demande d'arrêt propre sans dépendance à PyTorch."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from functools import lru_cache
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .options import PROFILES

LIMITS = {"rl": 400, "imitation": 120, "possession": 500, "selection": 250, "evaluation": 300, "repere": 1500,
          "test": 2, "corpus": 1, "sauvegarde": 1}
ASSETS = Path(__file__).parent
REPORTS = ASSETS.parents[1] / ".local" / "stamm" / "bilans"


class Journal:
    """Lire uniquement la suite du fichier. Attendre la fin d'une ligne en cours d'écriture."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.groups = {key: deque(maxlen=n) for key, n in LIMITS.items()}
        self.offset = 0
        self.identity = None

    def read(self, path):
        with self.lock:
            try:
                stat = path.stat()
                if (stat.st_dev, stat.st_ino) != self.identity or stat.st_size < self.offset:
                    self.reset()
                    self.identity = stat.st_dev, stat.st_ino
                if stat.st_size > self.offset:
                    with path.open("rb") as f:
                        f.seek(self.offset)
                        for line in f:
                            if not line.endswith(b"\n"):
                                break
                            self.offset += len(line)
                            try:
                                record = json.loads(line)
                                if isinstance(record, dict) and record.get("type") in self.groups:
                                    self.groups[record["type"]].append(record)
                            except (ValueError, TypeError):
                                continue
            except FileNotFoundError:
                self.reset()
            return {key: list(group) for key, group in self.groups.items()}


@lru_cache(maxsize=4)
def _journal(folder):
    return Journal()


def _active(folder):
    """Test du verrou système. Un simple fichier .writer peut subsister après un arrêt."""
    try:
        with (folder / ".writer").open("rb", buffering=0) as f:
            if os.name == "nt":
                try:
                    f.read(1)
                except PermissionError:
                    return True
            else:
                import fcntl
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    return True
    except (FileNotFoundError, PermissionError):
        return False
    return False


def _subset(row, fields):
    return {k: row[k] for k in fields.split() if k in row}


def _protocol(row):
    profile = row["profil"]
    options = row.get("regles")
    if not options and profile in PROFILES:
        options = PROFILES[profile].to_dict()
    return profile, row["paires"], row["graine"], row["contre"], json.dumps(options, sort_keys=True)


def _curves(records):
    # Une série = mêmes règles, adversaire, tirages et taille. Les réévaluations remplacent les doublons.
    groups = {}
    for row in records:
        if not all(k in row for k in ("profil", "generation", "contre", "graine", "paires", "ecart", "taux_victoire")):
            continue
        key = _protocol(row)
        group = groups.setdefault(key, {})
        group[row["generation"]] = _subset(
            row, "generation donnes ecart taux_victoire gain_initial ic_gain ic_points victoires rencontres")
        if row.get("depart"):
            group.setdefault(0, {"generation": 0, "donnes": 0, "gain_initial": 0, **row["depart"]})
        groups[key] = groups.pop(key)
    result = {}
    for (profile, pairs, seed, rival, _), points in groups.items():
        if profile not in result or max(points) >= result[profile]["points"][-1]["generation"]:
            result[profile] = {"paires": pairs, "graine": seed, "contre": rival,
                               "points": [points[k] for k in sorted(points)]}
    return result


def _matches(records):
    result = []
    for raw in reversed(records):
        row = _subset(raw, "utc profil modele contre paires rencontres victoires nuls taux_victoire "
                           "ecart ic_points elo_relatif unite generation donnes etape graine")
        match = re.fullmatch(r"gen-(\d+)\.pt", row.get("modele", ""))
        if match:
            row["generation"] = int(match[1])
        result.append(row)
    return result


def _duels(records):
    rows = []
    previous = None
    for raw in records:
        row = _subset(raw, "generation donnes meilleur promotion ecart profil taux_victoire "
                           "victoires rencontres nuls ic_points paires")
        # Le champ meilleur est enregistré APRÈS la promotion.
        row["rival"] = previous if row.get("promotion") else row.get("meilleur")
        if row.get("generation") == 1 and row["rival"] is None:
            row["rival"] = 0
        previous = row.get("meilleur")
        rows.append(row)
    return rows


def _external(folder):
    results = []
    for path in REPORTS.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf8"))
            model = Path(data["modele"])
            if model.parent != folder or not re.fullmatch(r"gen-\d+\.pt", model.name):
                continue
            results.append(dict(_subset(data, "adversaire tirages rencontres victoires nuls taux_victoire "
                                             "ecart ic_points ic_score nous_secondes_par_donne "
                                             "stamm_secondes_par_donne date version"),
                                generation=int(model.stem[4:])))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(results, key=lambda row: row.get("date", ""), reverse=True)


def _session(folder):
    try:
        status = json.loads((folder / ".suivi.json").read_text(encoding="utf-8"))
        if re.fullmatch("[a-f0-9]{32}", status["session"]):
            return status
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def stop_request(handler, folder):
    host = handler.headers.get("Host", "")
    port = handler.server.server_port
    if (handler.path != "/stats/arreter" or host not in (f"127.0.0.1:{port}", f"localhost:{port}")
            or handler.headers.get("Origin") != "http://" + host):
        return handler.send_error(403)
    folder = Path(folder)
    session = _session(folder)
    token = session.get("session")
    if (not token or token != handler.headers.get("X-Jass-Session") or session["etat"] != "actif"
            or not _active(folder)):
        return handler.send_error(409)
    try:
        (folder / (".arret-" + token)).touch(exist_ok=False)
    except FileExistsError:
        pass
    except OSError:
        return handler.send_error(500)
    handler.send_response(202)
    handler.end_headers()


def _task(session, last):
    if not session:
        return None
    unit = session["unite"]
    if unit == "continuous":
        gap = session["intervalle"]
        if gap < 1:
            return None
        left = (session["prochaine"] - last.get("donnes", 0)) % gap
        return dict(label="Prochaine génération · donnes", max=gap, value=gap-(left or gap))
    field, label = {"epoch": ("epoque", "Époques"), "time": ("", "Secondes"), "lots": ("etape", "Lots de cette session"),
                    "deals": ("donnes", "Donnes de cette session"), "games": ("parties", "Parties de cette session")}[unit]
    value = last.get(field, 0) - session["initial"] if field else time.time()-session["debut"]
    return dict(label=label, max=session["limite"], value=max(0, min(value, session["limite"])))


def snapshot(folder):
    from .hardware import hardware
    folder = Path(folder).resolve()
    records = _journal(folder).read(folder / "mesures.jsonl")
    rl = records["rl"]
    imitation = records["imitation"]
    possession = {r["etape"]: r for r in records["possession"] if "etape" in r}
    last = (rl or imitation or list(possession.values()) or records["corpus"] or [{}])[-1]
    try:
        saved = (folder / ("auxiliaire.pt" if possession else "last.pt")).stat().st_mtime
    except FileNotFoundError:
        saved = None
    generation = max(last.get("generation", 0), (records["selection"] or [{}])[-1].get("generation", 0))
    save = (records["sauvegarde"] or [{}])[-1]
    if save.get("etape", -1) >= last.get("etape", 0):
        generation = max(generation, save.get("generation", 0))
    active = _active(folder)
    session = _session(folder)
    token = session.get("session") if active and session.get("etat") == "actif" else None
    return {
        "name": folder.name, "running": active, "saved": saved, "session": token,
        "hardware": hardware(),
        "stopping": bool(token and (folder / (".arret-" + token)).exists()),
        "status": session.get("etat"), "task": _task(session, last) if token else None,
        "last": _subset(last, "type utc device donnes parties etape donnes_s exemples epoque exemples_s perte meilleure "
                        "precision_deduction lots_deduction vues_deduction record_deduction"),
        "possession": list(possession.values()),
        "generation": generation, "best": (records["selection"] or [{}])[-1].get("meilleur", save.get("meilleur", 0)),
        "curves": _curves(records["repere"]), "results": _matches(records["evaluation"]),
        "gates": _duels(records["selection"]), "external": _external(folder),
        "training": [_subset(row, "donnes donnes_s entropie valeur precision_deduction perte_deduction") for row in rl],
        "imitation": [_subset(row, "epoque validation exemples") for row in imitation],
        "sources": (records["corpus"] or [{}])[-1].get("sources", {}),
        "test": (records["test"] or [{}])[-1].get("resultats", {}),
    }


def live_json(folder):
    return json.dumps(snapshot(folder), ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def page(folder: Path):
    state = snapshot(folder)
    data = json.dumps(state, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    last = state["last"]
    summary = f"{last.get('donnes', 0)} donnes · {last.get('donnes_s') or 0:.2f} donnes/s"
    html = (ASSETS / "dashboard.html").read_text(encoding="utf-8")
    return (html.replace("/*STYLE*/", (ASSETS / "dashboard.css").read_text(encoding="utf-8"))
            .replace("/*SCRIPT*/", (ASSETS / "dashboard.js").read_text(encoding="utf-8"))
            .replace("<!--SOMMAIRE-->", escape(summary)).replace("/*DONNEES*/", data))


def follow(folder):
    """Le serveur Windows a son propre cycle de vie, même après une reprise très courte."""
    cmd = [sys.executable, str(ASSETS.parents[1] / "jass.py"), "statistiques",
           "--run", str(folder.resolve()), "--automatique"]
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        print("Ouvrez STATISTIQUES.bat pour consulter la progression.", flush=True)


def _already_open(port, identity):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/identite")
        response = connection.getresponse()
        if response.status == 200:
            info = json.loads(response.read(512))
            if info.get("serie") == identity:
                return info
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        pass
    finally:
        connection.close()
    return None


class LocalServer(ThreadingHTTPServer):
    # Sous Windows, SO_REUSEADDR peut donner la même adresse à deux serveurs actifs.
    allow_reuse_address = os.name != "nt"


def serve(folder, port=8001, browser=True, automatic=False):
    identity = hashlib.sha256(("v2.2:" + str(Path(folder).resolve())).encode()).hexdigest()
    last_view = 0

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            stop_request(self, folder)

        def do_GET(self):  # noqa: N802
            nonlocal last_view
            route = self.path.split("?")[0]
            content = "application/json"
            if route in ("/", "/stats"):
                data = page(folder).encode()
                content = "text/html"
            elif route == "/stats/live":
                data = live_json(folder).encode()
            elif route == "/identite":
                info = {"serie": identity, "visible": time.monotonic() - last_view < 10}
                data = json.dumps(info).encode()
            else:
                return self.send_error(404)
            if route != "/identite":
                last_view = time.monotonic()
            self.send_response(200)
            self.send_header("Content-Type", content + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def log_message(self, *args):
            pass

    try:
        server = LocalServer(("127.0.0.1", port), Handler)
    except OSError:
        existing = _already_open(port, identity)
        if existing:
            url = f"http://127.0.0.1:{port}/"
            print("Suivi local déjà ouvert", url, flush=True)
            if browser and (not automatic or not existing["visible"]):
                webbrowser.open(url)
            return
        if port != 8001:
            raise
        server = LocalServer(("127.0.0.1", 0), Handler)
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print("Suivi local", url, flush=True)
        if browser:
            threading.Timer(0.3, webbrowser.open, args=(url,)).start()
        if automatic:
            start = time.monotonic()
            server.timeout = 2
            while time.monotonic() - max(start, last_view) < 120:
                server.handle_request()
        else:
            server.serve_forever()
