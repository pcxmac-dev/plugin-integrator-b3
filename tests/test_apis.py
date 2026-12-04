"""What the plugin attaches to (plugin API 2.2): B3's COTAHIST files as B3's pages describe them, no call made by it
since 0.4.0 (plugin API 2.5: B3's terms forbid automated collection, so the person opens each file in their browser),
the terms' links it declares, what its source learned said without a request, and (LIMINAL_VENDOR_PAGES=1 only) every
page it names still answering. Nothing else is sent; no ledger or key is touched."""
from __future__ import annotations

import gc
import os
from datetime import date

import pytest

from liminal_libs.config import load_settings
from liminal_libs.sources.apis import dead_links, problems, urls

import plugin_integrator_b3 as b3
from plugin_integrator_b3 import BASE_URL
from plugin_integrator_b3.apis import COTAHIST, NAME, TERMS, TERMS_EN
from plugin_integrator_b3.facts import NOTES

from .test_b3 import DAY, _source, cotahist, place


@pytest.fixture(autouse=True)
def fresh_notes():
    NOTES.clear()
    yield
    NOTES.clear()


def test_it_declares_b3s_files_soundly_with_every_part_and_what_it_does_with_each():
    assert b3.PLUGIN.apis == (COTAHIST,) and problems(b3.PLUGIN.apis) == [] and COTAHIST.name == NAME
    assert COTAHIST.kind == "feed" and COTAHIST.base == BASE_URL  # the card's address is the files' folder
    assert COTAHIST.docs.endswith("/historical-quote-data/") and COTAHIST.link("spec").endswith("SeriesHistoricas_Layout.pdf")
    assert len(COTAHIST.areas) == 10 and [a.name for a in COTAHIST.covered] == [
        "Yearly files", "Daily files", "Header and trailer records", "Cash market (TPMERC 010)",
        "Code tables (CODBDI, ESPECI, INDOPC)"]
    assert {c.area for c in COTAHIST.calls} <= {a.name for a in COTAHIST.areas}
    assert not any(c.writes or c.costs for c in COTAHIST.calls) and "CD-ROM" in COTAHIST.costs
    assert "coleta automatizada" in COTAHIST.limits and "personal use" in COTAHIST.limits
    assert "nothing is downloaded automatically" in COTAHIST.limits
    assert "asks it nothing" in COTAHIST.limits and "a minute" not in COTAHIST.limits  # no rate it asks at (review)
    assert "fetched" not in (b3.history_years.__doc__ or "") and "file host" not in (b3.B3Plugin.__doc__ or "")
    assert COTAHIST.verified == "2026-11-11" and all(u.startswith("https://") for u in urls(b3.PLUGIN.apis))


def test_it_makes_no_call_and_says_where_the_terms_are():
    assert list(COTAHIST.used) == [] and all("opened in your browser" in c.about for c in COTAHIST.calls
                                              if c.area in ("Daily files", "Yearly files"))
    assert [(t.url, t.kind) for t in b3.MANUAL.terms] == [(TERMS, "terms"), (TERMS_EN, "terms")]
    assert b3.MANUAL.page.url.endswith("/series-historicas/") and "vedada a coleta automatizada" in b3.MANUAL.reason
    assert {k.url.rsplit("/", 1)[0] for k in b3.MANUAL.kinds} == {BASE_URL}


def test_api_facts_say_what_its_source_learned_and_ask_nothing(tmp_path):
    facts = b3.PLUGIN.api_facts()[NAME]
    assert facts == {"Downloads": "manual only (B3's terms forbid automated collection)"}  # nothing built here yet
    built = b3.PLUGIN.build(load_settings(env={}, env_file=None), 5)  # its build notes its client (no request, ever)
    assert b3.PLUGIN.api_facts()[NAME]["Requests"] == "0 so far" and built.client.requests_made == 0
    del built
    gc.collect()
    assert b3.PLUGIN.api_facts()[NAME]["Run began"].endswith("(ended)")
    folder = tmp_path / "b3"
    place(folder, "COTAHIST_D30102026.ZIP", cotahist(DAY))
    src = _source(folder)
    NOTES.note(NAME, src.client)
    next(src.bar_pages("PETR4.SA", date(2026, 10, 30), date(2026, 10, 30), "day"))
    said = b3.PLUGIN.api_facts()[NAME]
    assert said["Requests"] == "0 so far" and said["Last daily file read"] == "COTAHIST_D30102026.ZIP: 6 listings kept"
    assert said["Downloads"].startswith("manual only")


@pytest.mark.skipif(os.environ.get("LIMINAL_VENDOR_PAGES") != "1", reason="asks B3's pages: set LIMINAL_VENDOR_PAGES=1")
def test_every_page_it_names_answers():
    assert dead_links(b3.PLUGIN.apis) == []
