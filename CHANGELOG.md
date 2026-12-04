# Changelog

## 0.4.0 (2026-12-03)

Manual downloads (plugin API 2.5, liminal-libs 1.114.0; the user, 2026-12-03: "in the case where downloading
automatically is forbidden, allow for the plugin tab, to either download them manually, or to proxy to a browser to
allow manually downloading, and then searching the computer for the recent download"). B3's terms forbid automated
collection ("vedada a coleta automatizada"), so automatic downloads are off for good:

- `B3Plugin.manual` (the library's `ManualDownloads`): the reason in B3's words, the terms' two links (Portuguese and
  English), the page of the files, and the two kinds of file it takes: a session's (`COTAHIST_D<DDMMYYYY>.ZIP`, into
  `sources/b3/daily/`, new) and a year's (`COTAHIST_A<YYYY>.ZIP`, into `sources/b3/` as before, with its index).
- `build` gives the source the library's `ManualClient`: every request refused before anything is sent. The network
  code is gone (`B3Session`, `B3Source._fetch`, the daily request, the public client, the limiter and the machine's
  caps); the tier, rate and caps stay declared as the scheme's cost model.
- `wanted` (client.wanted_files): the files it wants and does not hold, newest first, for its page.
- `check_file` (client.check): a file you gave, checked as its downloads were (the zip's guards, the header naming its
  year, the trailer's count, every record of its own session or year, the history kept, a year's file no older than
  the one held) before it is kept.
- The source reads only its folder: `held_spans` (the days held, for the collector, which asks nothing else),
  `held_since` (a file imported after a symbol's last sync makes it due), `NotHeld` for a weekday not held unless B3's
  calendar calls it no session. The listings and records come from the newest five session files held, else the
  newest year's index. A held file that cannot be read is no longer deleted by the run: it is said, in words, and
  importing it again replaces it.
- `NEEDS` has no internet row: it fetches nothing, your browser does. `limits`, `about`, `FILES.holds`, the card's
  calls (none used now) and areas say so.
- Tests: the reading tests on files placed in a tmp folder (no FakeSession, no request), the wanted files, the
  checks, the held spans, and an import end to end from a tmp folder standing in for Downloads. LICENSE untouched.
- The review's fixes: `bar_pages` takes a datetime `end` as exclusive (the collector's held spans end at midnight of
  the day after the last held), so that next day is never asked and a held run ending Monday to Thursday is stored,
  not NotHeld for the day after it. A year's check refuses a file naming more than `MAX_CODES` (50,000) distinct
  listings, so what a crafted file can make it hold in memory is bounded. A deflate stream that cannot be unpacked is
  refused in words (through the library's `manual.capped`). The card's limits, the `history_years` and `B3Plugin`
  docstrings, the `YEARS_VAR` comment and the CI comment (plugin API 2.5, liminal-libs 1.114.0) no longer say it
  fetches.

## 0.3.2 (2026-11-27)

A year's index is read from a data folder named relative to where the app runs (item 14's review, A5). 0.3.1 opened
the index read-only by its URI, made of the path as it was: with `LIMINAL_DB=data\liminal.db` the folder is relative,
`Path.as_uri()` refused it (`ValueError`), and `fresh()`, which catches sqlite's errors and the source's, let it stop
every B3 read. The URI is made of the path made absolute. Test: the year fetched, indexed and read back under a
relative folder.

## 0.3.1 (2026-11-24)

A failed yearly refresh keeps the good year (the review of 2026-11-21, item 26). `_fetch` deleted the year's index
and put the download in place of its zip before building it, and a build that failed then deleted that zip too: a
bad download (a Cloudflare page, a cut file) lost the year, and the year's index, still held by the run, stopped it
with sqlite's "no such table: meta". The new year is now built beside the old (`COTAHIST_A2026.part.ZIP` and its
`.part.db`), checked (its last session in that year), and replaces the old only then; on any failure the part files
go and the old year stays and serves the run. An index is opened read-only for each read (never made by asking),
and one that cannot be read is a `SourceError` saying so. Test: a refresh answered with a page that is not a zip,
then with another year's file: neither kept, the year's files unchanged, the run's next read served from them.

## 0.3.0 (2026-11-11)

Its API on its page (plugin API 2.2, liminal-libs 1.49.0; the user: "each plugin should reflect the the API its attached
to, and present links that provide documentation, the plugin interface should more or less contain what it already has,
BUT, it should also expose more of what the API is about"). `B3Plugin.apis` declares what it talks to, read from B3's
own pages on 2026-11-11 (`apis.py`): **B3's COTAHIST historical quotes**, with the pages that publish and describe the
files (English and Portuguese), the page of the files to download, their layout (revision 02, 2020-10-05, and the
English revision 01), the series' prices on CD-ROM and B3's terms of use; the series in ten parts (the yearly, monthly
and daily files, the header and trailer, the markets of the records, the code tables), each said used or not; the two
downloads it makes (`COTAHIST_D`, `COTAHIST_A`) beside the monthly files it does not. The card says what B3 says of use:
the Portuguese page forbids automated collection ("vedada a coleta automatizada") and the terms allow personal use only
(said on the card; the plugin downloads as before).

`api_facts()` says what its client learned while it ran, asking nothing: the requests made, the last answer's clock and
the last file's change, the last daily file asked and the last yearly file downloaded (`facts.py`: the client held
weakly, its last words kept when it goes). Tests: the contract at 2.2, the card's downloads the ones its source asks
for, the facts, and every page it names answering (only with `LIMINAL_VENDOR_PAGES=1`). On liminal-libs 1.49.0 or
later; every behaviour, limit and string as in 0.2.0.

## 0.2.0 (2026-11-03)

Renamed `plugin-integrator-b3` (the package `plugin_integrator_b3`; it was `liminal-plugin-b3`) on 2026-11-03: the naming by system (plugins are `plugin-<app>-<name>`), on liminal-libs 1.4.0 (`liminal_libs`, the library renamed with it).

The plugin is a class on plugin API 2.0 (the class contract, liminal-libs 1.3.0; the user: "all the plugins under
liminal should basically follow inheritance/oop paradigm"): `PLUGIN` is an instance of `B3Plugin`, a `FeedPlugin`,
what it declares its class attributes (its exchange, its database, `B3_HISTORY_YEARS` and its choices ...) and what
it does its methods (`view`, `build`, `rate`, `markets`). It declares its publication delay itself (`delays`: `b3`,
end of day; the library's row stays). Every fact, limit and string is as in 1.0.1. Its version is the release's,
0.2.0, as every Liminal plugin's on `release/0.2.0`; requires liminal-libs 1.3.0.

## 1.0.1 (2026-11-03)

`B3_HISTORY_YEARS` has its choices (2, 1, 3, 5, 10 years) in the record, so the app's Plugins view offers it.

## 1.0.0 (2026-11-02)

The first release (the user: "update existing plugins, add exchanges where applicable and symbols, and if new
sources, create a new plugin"): the feed `b3`, the daily bars of every listing on B3 (Brazil, MIC BVMF, stored as
`PETR4.SA`) from the exchange's public COTAHIST files, no key. The recent days come from the daily files
(`COTAHIST_D<DDMMYYYY>.ZIP`: one request a session serves every listing), the history from the yearly files
(`COTAHIST_A<YYYY>.ZIP`, 60 to 90 MB each, kept under `sources/b3/` in the data folder with a SQLite index of
their cash-market quotes beside each), `B3_HISTORY_YEARS` of them (default 2, the current year counted; the
history floor follows it, never before 1995-01-02). Kept: the cash market's standard lot (CODBDI 02, and 05 to
09 and 11: companies under sanction or recovery keep their bars), the real estate and agribusiness funds (12,
13) and the ETFs (14); prices with two implied decimals divided by the quotation factor, the day's shares as the
volume, the average price as the vwap, the trades. The listings and a listing's record (name, ISIN, no listing
date) come from the last sessions' files. A missing daily file is a holiday unless B3's calendar (the library's)
says there was a session, or the day is the latest weekday: then it is asked again next run. A file cut short,
a page instead of a zip, or a certificate chain that does not verify is an error (verification stays on).
Plugin API 1.12 (`Provider.exchanges`, `Provider.databases`); its market `b3`, kind `exchange`, plan `b3`
(10 requests a minute, 100 a run, 400 a day).
