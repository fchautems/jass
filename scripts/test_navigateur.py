"""Parcours graphique optionnel sur un serveur local et un profil temporaire."""
from __future__ import annotations

import argparse
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from jass_chibre.webapp import JassRequestHandler, WebSession


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--chrome", required=True)
    p.add_argument("--run", type=Path, default=Path("runs/principal"))
    p.add_argument("--profil", default="romand")
    p.add_argument("--objectif", type=int, default=1000)
    a = p.parse_args()
    folder = Path(".local/verification")
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp, ThreadingHTTPServer(("127.0.0.1", 0), JassRequestHandler) as server:
        session = WebSession(folder=a.run, journal=Path(tmp)/"table.jsonl")
        session.configure({"partenaire":["last.pt"], "adversaires":["best.pt"]})
        server.session = session
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                context = pw.chromium.launch_persistent_context(
                    user_data_dir=str(Path(tmp).resolve() / "profil"), executable_path=a.chrome, headless=True,
                    args=["--disable-background-networking", "--disable-component-update", "--no-first-run"],
                    viewport={"width":1366, "height":768})
                page = context.pages[0]
                page.set_default_timeout(12000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                url = f"http://127.0.0.1:{server.server_port}"
                page.goto(url)
                page.locator(".topbar button").click()
                page.screenshot(path=folder/"reglages.png")
                page.select_option("select[name=profil]", a.profil)
                page.select_option("select[name=vitesse]", "125")
                page.fill("input[name=objectif]", str(a.objectif))
                page.check("input[name=collecte]")
                page.locator("dialog .primary").click()
                played = 0
                for _ in range(250):
                    elt = page.locator(".choices a, .hand a.legal, a[href='/new'], .turn button").first
                    elt.wait_for()
                    if not played:
                        page.screenshot(path=folder/"table.png")
                    if played == 4:
                        page.screenshot(path=folder/"pli.png")
                    text = elt.inner_text()
                    if text == "Rejouer":
                        break
                    if text == "Nouvelle donne":
                        page.screenshot(path=folder/"donne.png")
                    if elt.get_attribute("href").startswith("/play"):
                        played += 1
                    if page.locator(".choices a[href*='chibre']").count():
                        page.locator(".choices a[href*='chibre']").click()
                    else:
                        elt.click()
                assert session.game.is_game_over() and played == session.number*9
                assert len(session.journal.read_text().splitlines()) == session.number
                print("Fin de partie", session.number, "donnes", played, "cartes", session.game.score_tuple())
                page.screenshot(path=folder/"fin.png")
                page.locator(".turn button").click()
                page.select_option("select[name=profil]", "strict")
                page.select_option("select[name=partenaire]", "heuristique")
                page.locator("dialog .primary").click()
                page.locator(".choices a, .hand a.legal").first.wait_for()
                assert not session.game.options.chibre and session.game.score_tuple() == (0, 0)
                assert not page.locator(".choices a[href*='chibre']").count()
                page.set_viewport_size({"width":1100, "height":695})
                page.screenshot(path=folder/"compact.png")
                page.goto(url + "/stats")
                page.locator("table").wait_for()
                assert page.locator("svg").count() >= 4
                page.screenshot(path=folder/"suivi.png")
                assert not errors, errors
                print("Relance, modèle, profils, collecte, courbes et erreurs JS contrôlés.")
                context.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
