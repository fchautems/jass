"""Tableau local sans service externe. Un lecteur peut s'ouvrir pendant l'écriture."""
from __future__ import annotations

import json
import threading
import webbrowser
from collections import deque
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def recent(folder):
    path = Path(folder) / "mesures.jsonl"
    if not path.exists():
        return []
    # Limiter la mémoire et garder les événements rares même en cas de long self-play.
    groups = {"rl": deque(maxlen=900), "imitation": deque(maxlen=120), "selection": deque(maxlen=120),
              "evaluation": deque(maxlen=300), "repere": deque(maxlen=500),
              "test": deque(maxlen=5), "corpus": deque(maxlen=2)}
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
                if obj.get("type") in groups:
                    groups[obj["type"]].append(obj)
            except (json.JSONDecodeError, AttributeError):
                continue
    return [e for values in groups.values() for e in values]


def _plot(title, points, suffix="", scale=1):
    data = [(x, scale*y) for x, y in points if y is not None]
    if not data:
        return f'<section><h2>{title}</h2><p>En attente de mesures.</p></section>'
    low, high = min(y for _, y in data), max(y for _, y in data)
    if high == low:
        high += 0.01
        low -= 0.01
    xmin, xmax = min(x for x, _ in data), max(x for x, _ in data)
    pairs = [(68 + 439*(x-xmin)/max(1, xmax-xmin), 128 - 102*(y-low)/(high-low)) for x, y in data]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pairs)
    dots = "".join(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3"><title>{x} · {y:.3f}{suffix}</title></circle>'
                   for (px, py), (x, y) in zip(pairs, data, strict=True)) if len(data) < 130 else ""
    zero = ""
    if low < 0 < high:
        pos = 128 + 102*low/(high-low)
        zero = f'<line x1="68" y1="{pos}" x2="508" y2="{pos}" stroke="#c26240" stroke-dasharray="4 3"/>'
    return f"""<section><h2>{title} <b>{data[-1][1]:.2f}{suffix}</b></h2>
    <svg viewBox="0 0 530 166" aria-label="{title}" role="img">
    <path d="M68 26H508M68 77H508M68 128H508" stroke="#d5e0d8" fill="none"/>{zero}
    <text x="2" y="30">{high:.2f}</text><text x="2" y="130">{low:.2f}</text>
    <text x="68" y="154">{xmin}</text><text x="508" y="154" text-anchor="end">{xmax}</text>
    <polyline fill="none" stroke="#127555" stroke-width="2.3" points="{line}"/>{dots}</svg></section>"""


def page(folder: Path):
    records = recent(folder)
    training = [r for r in records if r["type"] == "rl"]
    supervised = [r for r in records if r["type"] == "imitation"]
    gates = [r for r in records if r["type"] == "selection"]
    arena = [r for r in records if r["type"] == "evaluation"]
    # Ne jamais relier deux variantes ou deux séries de graines/tailles différentes.
    references = [r for r in records if r["type"] == "repere"]
    romand = [r for r in references if r["profil"] == "romand"]
    comparable = romand or references
    if comparable:
        last_ref = comparable[-1]
        comparable = [r for r in comparable if all(r[k] == last_ref[k] for k in
                      ("profil", "paires", "graine", "contre"))]
        by_gen = {r["generation"]: r for r in comparable}
        comparable = [by_gen[k] for k in sorted(by_gen)]
    last = (training or supervised or [{}])[-1]
    plots = [
        _plot("Points face au bot fixe · génération", [(r["generation"], r["ecart"]) for r in comparable], " pts"),
        _plot("Victoires face au bot fixe · génération",
              [(r["generation"], r["taux_victoire"]) for r in comparable], " %", 100),
        _plot("Imitation des cartes · époque",
              [(r["epoque"], r["validation"]["carte"]["precision"]) for r in supervised], " %", 100),
        _plot("Imitation de l’atout · époque",
              [(r["epoque"], r["validation"]["atout"]["precision"]) for r in supervised], " %", 100),
        _plot("Débit · donnes jouées", [(r["donnes"], r["donnes_s"]) for r in training], " / s"),
        _plot("Entropie · donnes jouées", [(r["donnes"], r["entropie"]) for r in training]),
        _plot("Perte de valeur · donnes jouées", [(r["donnes"], r["valeur"]) for r in training]),
        _plot("Écart au champion · génération", [(r["generation"], r["ecart"]) for r in gates], " pts")
    ]
    rows = []
    for r in reversed(arena):
        ci = r["ic_points"]
        interval = f"[{ci[0]:+.1f}, {ci[1]:+.1f}]" if ci else "—"
        cells = (r["utc"][:16].replace("T", " "), r["profil"], r["modele"], r["contre"],
                 f"{r['paires']} × 2 {r['unite']}s", f"{r['taux_victoire']:.1%}", f"{r['ecart']:+.1f}",
                 interval, f"{r['elo_relatif']:+.1f}")
        rows.append("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in cells) + "</tr>")
    if not rows:
        rows.append('<tr><td colspan="9">Lancez EVALUER.bat pour comparer les joueurs.</td></tr>')
    sources = next((e["sources"] for e in reversed(records) if e["type"] == "corpus"), {})
    source = escape(", ".join(f"{k} ({v})" for k, v in sources.items()) or "aucun relevé")
    name = escape(Path(folder).name)
    gen = gates[-1]["meilleur"] if gates else "initial"
    detail = (f"Repère fixe · {escape(comparable[-1]['profil'])} · {comparable[-1]['paires']} paires par génération "
              "contre le bot heuristique." if comparable else "Lancez EVALUER.bat --serie pour établir le repère fixe.")
    tests = [r for r in records if r["type"] == "test"]
    test_text = ""
    if tests:
        report = tests[-1]["resultats"]
        test_text = " · ".join(f"{k} {r['precision']:.1%} sur {r['n']} décisions" for k, r in report.items() if r["n"])
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="20">
    <title>Jass · Suivi</title><link rel="icon" href="data:,"><style>
    body{{font:15px/1.45 "Segoe UI",sans-serif;max-width:1260px;margin:25px auto;padding:0 20px;background:#f4f3ed;color:#123830}}
    h1,h2{{margin:0;font-family:Georgia,serif}}h1{{font-size:34px}}h2{{font-size:18px}}p{{color:#536660}}
    main{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0}}
    section{{background:#fffefa;padding:16px;border:1px solid #dee1d7;border-radius:16px;overflow:auto}}
    svg{{width:100%;max-height:175px;fill:#156448;font-size:13px}}b{{color:#127555;float:right;font-family:"Segoe UI",sans-serif}}
    table{{font-size:14px;width:100%;text-align:left;white-space:nowrap;border-collapse:collapse}}
    th,td{{padding:9px;border-bottom:1px solid #dae1d8}}th{{background:#edf1e9}}
    .bar{{display:flex;gap:24px;flex-wrap:wrap;background:#104d3b;color:white;padding:19px;font-size:17px}}
    @media(max-width:750px){{main{{grid-template-columns:1fr}}}} </style></head><body>
    <h1>Suivi de l’IA · {name}</h1><p>Actualisation toutes les 20 secondes. Démonstrations utilisées — {source}.</p>
    <section class="bar"><span>{last.get('donnes',0)} donnes en RL</span><span>{last.get('parties',0)} parties terminées</span>
    <span>{last.get('etape',0)} mises à jour</span><span>Référence · {gen}</span>
    <span>{str(last.get('device','')).upper()}</span></section>
    <p>{detail}</p><main>{''.join(plots)}</main><section><h2>Comparaisons sur distributions identiques</h2>
    <p>Les courbes d’entraînement ne prouvent pas un gain de niveau. Si l’intervalle de l’écart contient zéro,
    le résultat reste incertain. L’Elo est relatif au rival de la ligne.</p>
    <table><thead><tr><th>UTC</th><th>Profil</th><th>Modèle</th><th>Rival</th><th>Volume</th><th>Gagnées</th>
    <th>Écart</th><th>IC 95 % · pts</th><th>Δ Elo</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
    <p>Dernier test d’imitation — {escape(test_text or 'non mesuré')}</p></section></body></html>"""


def serve(folder, port=8001, browser=True):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            data = page(folder).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        print("Suivi local", url, flush=True)
        if browser:
            threading.Timer(0.4, webbrowser.open, args=(url,)).start()
        server.serve_forever()
