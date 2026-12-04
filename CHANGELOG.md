# Changelog

## 0.4.1 (2026-12-04)

A day without a session is a gap, never a file to wait for; the listings come from every file held. The user,
2026-12-03/04: "If there is no official holiday leave a gap" and "Its okay to have empty space as long as its congruent
with like exchange entities". With B3's 2024, 2025 and 2026 files imported, PETR4.SA was never fully filled and its page
said "1 symbols wait for files not imported yet" while no file was wanted.

- **A year's file answers to its reach** (`YearIndex.reach`, `year_reach`): its last session, or the day before the
  day it was made (its header's date, `made_on`; kept in the index as `made`, read once from the zip's first record
  for an index built before, `header_made`), never past Dec 31 nor today. `held_spans` and `bar_pages` use it: a
  weekday up to it with no record is asked, answered with no bar and recorded by the collector (its rule for any
  feed's held span that answers nothing), so it is a gap, never `NotHeld`, the symbol filled, whatever the calendar
  says of it.
- **B3's calendar judges the history too** (`history_calendar`): the library's world_calendar is built from 30 days
  back, so every older weekday was one it could not judge, and Dec 31 of 2024 and of 2025 (B3 closed; the real files
  were made at 00:09 and 00:15 that night, so they cannot answer for it) broke the held spans: the collector left them
  out for good. An older day is now judged by the same calendar (exchange_calendars' BVMF) from 1995-01-02 to today,
  built once (a tenth of a second); its sessions are the three real yearly files' days exactly (2024, 2025 and 2026 to
  Dec 3, checked read-only on 2026-12-04).
- **A copy ending early is wanted again** (`wanted_files`): a past year's file held whose reach ends before days the
  calendar calls sessions, with no daily file for them, is listed again ("the copy held ends ..."), so a symbol does
  not wait for a file the page does not list. This year's files are counted to the year's file's reach too.
- **The listings** (`_recent`): the newest yearly file's (every listing of the year, as its latest record names it)
  with every daily file held after that file's last session over them. Until now the newest five daily files alone
  gave them whenever one was held, so one session's file imported after the years' shrank the directory to that
  session's papers. A listing missing from the newest files is retired only by the directory's own guarded rule.
  Without a yearly file, the newest five daily files, as before.
- **The review of 0.4.1** (both fixed before it landed):
  - **A year's final copy answers to Dec 31** (`year_final`, `YearIndex.final`, `YearIndex.imported`, `file_made`):
    B3 packs a year's final file the night after its last session, so its header's date is that session's or the day
    after (2025's real file says Dec 30, 2024's Dec 31) and the day before it never passed the last session. A closure
    the calendar does not know on the year's last weekday then waited for good, and the year's file was wanted again on
    every run (an import of the same copy changes nothing). Now a past year's copy imported after the year was over
    (its file's change time: an import writes the copy afresh) and made (the later of its header's date and its zip
    entry's, kept in the index as `packed`, read from the zip for an index built before) on or after the last weekday
    past its last session that the calendar does not call a holiday is final: every weekday to Dec 31 with no record
    is a gap. A copy imported before the year was over, or made before its last sessions (downloaded in December,
    imported in January), is not, and is wanted again while the calendar calls a later day a session. Only a copy made
    on the morning of that last weekday and downloaded that very day, then imported after the year, could be taken for
    final wrongly. The live 2024 and 2025 copies are final under B3's calendar and under one calling every weekday a
    session (PETR4.SA: 731 rows, nothing left out, nothing wanted).
  - **A session missing between the files held is wanted** (`wanted_files`): this year's sessions were wanted only
    after the newest day held or stored, so a session missing between two session files (or between this year's file
    and a session file) was never listed while the symbol waited for it. Now a hole between the files held is wanted
    whatever the database stores; a day the database stores before the first file held, or after the last, is still
    not asked again.
- Tests (tests/test_b3_gaps.py): Dec 31 with no record in a year's file made on Jan 2 is a gap with a calendar calling
  every weekday a session (no bar, no NotHeld, the run leaves nothing out, nothing wanted); the reach's cases; an index
  built by 0.4.0 keeps its reach from the zip; a copy made on Dec 31 at night waits and is wanted again only when the
  calendar calls Dec 31 a session; B3's calendar's Dec 31 of 2024 and 2025 from the history; the listings of the years
  with a session's file after them; the review's: a final copy in the real shape (header Dec 30, packed Dec 31,
  imported in January) with a calendar calling Dec 31 a session (a gap, nothing left out or wanted), a copy imported on
  Dec 31 or made on Dec 20 (it waits, and is wanted again), a hole between two session files and between the year's
  file and a session file (wanted, whatever the database stores). Each fails with its fix undone (logs:
  Desktop/planning/logs/2026-12-03/b3-manual, gap-*).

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
