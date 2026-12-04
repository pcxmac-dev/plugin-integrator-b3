"""B3 (b3.com.br) for Liminal: the daily bars of every listing on B3, Brazil's exchange (Sao Paulo,
MIC BVMF), from the exchange's own public COTAHIST files, no key: a daily file of each session for
the recent days, and a yearly file for each of the last B3_HISTORY_YEARS years (default 2, the
current one counted; 60 to 90 MB each, kept under the plugin's folder in the data folder,
sources/b3/, with an index beside each).

A Liminal plugin released on its own, registered under the entry point group `liminal.providers`
as `b3`: one feed, `PLUGIN`, an instance of `B3Plugin` on the class contract (plugin API 2.0,
liminal-libs 1.3.0: liminal_libs.sources.plugin.FeedPlugin; what it declares its class attributes,
what it does its methods). It relies on the contract (the exchanges a feed carries, `exchanges`, so
a listing PETR4.SA comes to it and to no US feed; the databases a plugin's own code writes,
`databases`; its publication delay, `delays`) and nothing of the app outside it; its version is
this distribution's (pyproject.toml), so the instance's is left empty.

Plugin API 2.5 (liminal-libs 1.114.0; the user, 2026-12-03: "in the case where downloading automatically is forbidden,
allow for the plugin tab, to either download them manually, or to proxy to a browser to allow manually downloading, and
then searching the computer for the recent download"): B3's terms forbid automated collection ("vedada a coleta
automatizada"), so since 0.4.0 nothing is downloaded automatically, ever. The plugin declares it (`manual`, the library's
ManualDownloads, with the terms' links), its source holds the library's ManualClient (every request refused before
anything is sent), and its page lists the files it wants as links the person opens in their own browser, finds them in
their download folders, and imports them: each copied into sources/b3/ (a session's into sources/b3/daily/) once its
checks passed (`check_file`). Its run reads only what was imported; existing files there are still read.

Plugin API 2.2 (liminal-libs 1.49.0; the user, 2026-11-11: "each plugin should reflect the the API its attached to, and
present links that provide documentation"): `apis`, what it talks to (apis.py: the COTAHIST files with B3's pages that
publish and describe them, their layout, every part of the series and the files it downloads among the rest), and
`api_facts()`, what its client learned while it ran (facts.py), asking nothing.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

from liminal_libs.config import Tier
from liminal_libs.freshness import Delay
from liminal_libs.layout import locate
from liminal_libs.sources.apis import Link
from liminal_libs.sources.manual import ManualClient, ManualDownloads
from liminal_libs.sources.registry import Database, FeedPlugin, IntegratorPlugin

from .apis import APIS, FILES_PAGE, TERMS, TERMS_EN
from .apis import NAME as API_NAME
from .client import BASE_URL, DAILY, ET, START, YEARLY, B3Source, check, first_day, wanted_files
from .facts import NOTES

NAME = "b3"
# its plan and caps, kept as the scheme's cost model: a file serves every listing's day (a session's) or a year of
# them; since 0.4.0 they limit nothing (nothing is downloaded automatically)
TIER = Tier(NAME, requests_per_minute=10, history_years=None, history_start=START)
PER_RUN, PER_DAY = 100, 400
RATE = (10, 60.0)
YEARS_VAR = "B3_HISTORY_YEARS"  # the yearly files kept: the current year's and this many minus one before it
YEARS_DEFAULT = 2
# the files the person imported, and an index of each year's cash-market quotes beside it (API 1.8)
FILES = Database("sources/b3/", "the COTAHIST files you imported (yearly COTAHIST_A<year>.ZIP, each with its index "
                                "COTAHIST_A<year>.db; daily COTAHIST_D<date>.ZIP in daily/)", engine="files")
REASON = ("B3's terms forbid automated collection (\"vedada a coleta automatizada\") and allow its data for personal "
          "use only")
# plugin API 2.5: nothing is downloaded automatically; the person downloads the files in their browser and imports them
MANUAL = ManualDownloads(reason=REASON,
                         terms=(Link("Termos de uso", TERMS, "terms"), Link("Terms of use", TERMS_EN, "terms")),
                         page=Link("Séries históricas: the files to download", FILES_PAGE, "docs"), where=FILES.where,
                         kinds=(DAILY, YEARLY))


def history_years(settings) -> int:
    """B3_HISTORY_YEARS among the settings' plugin variables: how many calendar years of yearly files
    are kept, the current one counted (default 2; at least 1; a value that is not a number: the
    default)."""
    raw = (settings.env.get(YEARS_VAR) or "").strip()
    try:
        years = int(raw) if raw else YEARS_DEFAULT
    except ValueError:
        years = YEARS_DEFAULT
    return max(1, years)


class B3Plugin(FeedPlugin):
    """The feed as a class (plugin API 2.2): what it declares its class attributes, what it does its
    methods (`view`: its plan with the floor the years kept set; `build`: its source on the files you imported;
    `rate` and `markets`; `api_facts`), the rest the contract's defaults."""

    api = "2.5"  # the contract it needs (exchanges, databases, delays; 2.2: apis; 2.5: manual); its version: the distribution's
    name = NAME
    title = "B3"
    assets = frozenset({"stock"})
    order = 110
    about = ("daily bars of every B3 listing (Brazil) from the exchange's public COTAHIST files, the last "
             "B3_HISTORY_YEARS years (manual downloads: you download its files, it reads them)")
    kind = "exchange"
    archival = False
    tier = TIER
    per_run, per_day = PER_RUN, PER_DAY
    limits = ("none asked: manual downloads only (B3's terms forbid automated collection); its files come from your "
              "downloads")
    exchanges = frozenset({"BVMF"})  # B3's listings, stored as PETR4.SA (the library's notation), and no other
    options = (YEARS_VAR,)
    plan_choices = {YEARS_VAR: ("2", "1", "3", "5", "10")}  # its choices: the Plugins view offers it
    provides = {"stock": ("day",)}
    per_request = {"day": None}  # a file serves every listing: a year of days, or one day
    bulk_resolution = "day"
    databases = (FILES,)
    # when its data is published (the library's freshness.PLAN_DELAYS row for b3, declared here too): a
    # session's file is out the evening of the session, end of day
    delays = {NAME: {"stock": Delay("eod")}}
    # what it attaches to (plugin API 2.2): the COTAHIST files, with B3's pages and their layout (apis.py)
    apis = APIS
    # plugin API 2.5: B3's terms forbid automated collection, so nothing is downloaded automatically (MANUAL)
    manual = MANUAL
    # what it needs of the machine: nothing of the internet (it fetches nothing: your browser does)
    NEEDS = (*getattr(IntegratorPlugin, "NEEDS", ()),)

    def view(self, base):
        """The feed's plan: its fixed tier with the history reaching back to January 1 of the earliest
        year kept (B3_HISTORY_YEARS: a floor the collector never asks below, and that moves back when
        the user raises the years), never before B3's first session served (1995-01-02); its caps."""
        tier = replace(self.tier, history_start=first_day(history_years(base), date.today()))
        return replace(base, tier=tier, max_requests_per_run=self.per_run, max_requests_per_day=self.per_day, origin=base)

    def rate(self, settings):
        return RATE

    def markets(self, settings):
        return {"stock": self.name}

    def build(self, settings, request_budget):
        """The feed's source on the files imported into the plugin's folder in the data folder (none for a database
        in memory: nothing held then), the years kept, and the library's ManualClient, which refuses every request
        before anything is sent (B3's terms forbid automated collection)."""
        client = ManualClient(self.name, MANUAL.reason)
        NOTES.note(API_NAME, client)  # held weakly: api_facts reads what it learned (no request, ever)
        return B3Source(client, folder=locate(FILES.where, settings.db_path), years=history_years(settings))

    def wanted(self, settings, held, today, stored_through):
        """The files it wants and does not hold, newest first (client.wanted_files): plugin API 2.5, for its page."""
        return wanted_files(locate(FILES.where, settings.db_path), history_years(settings), today, held, stored_through)

    def check_file(self, staged, kind, fields, settings):
        """A file you gave checked as its downloads always were (client.check), before it is kept: plugin API 2.5."""
        return check(staged, kind, fields, locate(FILES.where, settings.db_path), history_years(settings),
                     datetime.now(ET).date())

    def api_facts(self):
        """What its source learned of B3's files while it ran (the files read), from what this process already holds:
        nothing is asked (facts.py); and that it downloads nothing (manual downloads only)."""
        NOTES.keep(API_NAME, {"Downloads": "manual only (B3's terms forbid automated collection)"})
        return NOTES.facts(a.name for a in self.apis)


PLUGIN = B3Plugin()
