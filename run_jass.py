from __future__ import annotations

from jass import bootstrap

if __name__ == "__main__":
    bootstrap()
    from jass_chibre.series import active
    from jass_chibre.webapp import run

    run(browser=True, folder=active())
