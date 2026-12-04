# plugin-integrator-b3

B3 for [Liminal](https://github.com/pcxmac-dev/liminal-charts): the daily bars of every listing on B3,
Brazil's exchange (São Paulo, MIC BVMF), read from the exchange's own public COTAHIST files. No key.

The feed `b3` serves the cash market's standard lot (ON, PN and units, a company's standing aside),
the real estate and agribusiness funds and the ETFs, one bar a session: open, high, low, close, the
day's shares as the volume, the average price as the vwap, the trades. BDRs, rights, bonuses and
odd lots are left. A listing is stored under the library's name for it, `PETR4.SA` (`B3:PETR4` and
`PETR4::BVMF` mean the same); its day bar is stamped at midnight New York of the session's date,
like every stock's. Daily bars only.

## Manual downloads

B3's terms forbid automated collection ("vedada a coleta automatizada": the Portuguese page of the series) and allow
its site's data for personal use only. So since 0.4.0 nothing is downloaded automatically, ever: the plugin declares
it (plugin API 2.5, `PLUGIN.manual`), and its source holds the library's `ManualClient`, which refuses every request
before anything is sent.

- **The files it wants.** Its page (Plugins, Main tab, the *Manual download* part) lists the files it wants and does
  not hold, newest first, each as a plain link to the file on B3's site
  (`https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_D<DDMMYYYY>.ZIP` for a session,
  `COTAHIST_A<YYYY>.ZIP` for a year). You open it in your own browser, which downloads it: Liminal fetches nothing.
  When more than twenty sessions of this year are missing, the year's file comes first (one file for them all).
- **Find my downloads.** It looks in your download folders (Windows' Downloads known folder, `XDG_DOWNLOAD_DIR` on
  Linux, the Windows user's Downloads under WSL when reachable, and folders you add, kept as your settings through the
  Login interface), one level only, for its files changed in the last 7, 30 or 90 days: a browser's renaming
  (`COTAHIST_D30102026 (1).ZIP`) is taken, a download still under way, a link and a cloud placeholder are not. You
  press Import on the one you want. Or give a file by its full path.
- **Import.** The file is copied in (yours stays where it is, untouched), then checked as B3's downloads always were:
  a zip of one text file (no path in its name, not encrypted, its size and ratio capped), the header `COTAHIST`
  naming its year, the trailer's count, every record of the file's own session (a daily file) or year (a yearly one,
  indexed then), a session within the history kept and not to come, a year's file no older than the one held. Only
  then is it put in place, under the feed's claim (never under a run reading its files): a session's in
  `sources/b3/daily/`, a year's in `sources/b3/` with its index (`COTAHIST_A<YYYY>.db`, SQLite).
- **B3's next run** reads what you imported, and only that: a day not held is never asked, and stays a gap until its
  file comes. Existing files in `sources/b3/` are still read. A held file that cannot be read is said, and kept
  (import it again to replace it).

`B3_HISTORY_YEARS` (default 2: the current year and the one before; the Plugins view or the key script set it) says
how many years are kept; the feed's history floor is January 1 of the earliest of them, never before 1995-01-02. A
year's file answers for every day of its year to its reach: its last session, or the day before the day it was made
(its header says), when that is later; a past year's final copy (imported after the year was over, and made, by its
header's or its zip entry's date, on or after the last weekday past its last session that the calendar does not call a
holiday) answers to Dec 31. A weekday up to its reach with no record had no session: it is a gap (no bar, never waited
for, the symbol filled), whatever the calendar says of it. A weekday after it, without a file, is a day without a
session only when B3's calendar (exchange_calendars' BVMF: the library's for the recent days, the same calendar over
the history for the older ones) says so; otherwise the symbol waits for its file, and its page wants it: a past year's
copy that may not be final is wanted again, and this year's sessions missing after the newest day held or stored, or
in a hole between the files held, are wanted.

The listings (`listings("BVMF")`, the directory's) and a listing's record (its name as B3 writes
it, `PETROBRAS PN N2`, its ISIN, no listing date) come from the newest yearly file kept here with every session's
file after it over it (with no yearly file, the last five sessions' files), then from the other yearly files. Its plan (10 requests a minute, 100 a run, 400 a day, `b3`) is kept as the
delivery scheme's cost model; it limits nothing now.

A Liminal provider plugin released on its own. The app finds it through the entry point group
`liminal.providers` and lists it on the Plugins view and in `liminal-charts plugins`
as `package: plugin-integrator-b3`, with this package's version.

## Its API

It attaches to B3's historical quotation series, the COTAHIST files at `https://bvmf.bmfbovespa.com.br/InstDados/SerHist`
(public, no key); its page in every app shows them (`PLUGIN.apis`), with every part of the series (none of its calls
made by the plugin since 0.4.0: you open the files in your browser), and what its source learned
(`PLUGIN.api_facts()`):

- [Historical quote data](https://www.b3.com.br/en_us/market-data-and-indices/data-services/market-data/historical-data/equities/historical-quote-data/)
  ([Cotações históricas](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/)),
  and the [files to download](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/series-historicas/):
  yearly from 1986, monthly for the last twelve months, daily for the current year;
- the [layout of the quotes file](https://www.b3.com.br/data/files/33/67/B9/50/D84057102C784E47AC094EA8/SeriesHistoricas_Layout.pdf)
  (revision 02, 2020-10-05): the 245-character records, the markets (TPMERC) and the code tables (BDI, ESPECI);
- B3's [terms of use](https://www.b3.com.br/pt_br/termos-de-uso-e-protecao-de-dados/termos-de-uso/): the site's data for
  personal use; the Portuguese page forbids automated collection of what it offers.

## Install

Into the app's environment, from the app's folder:

```powershell
.venv\Scripts\python.exe -m pip install "plugin-integrator-b3 @ git+https://github.com/pcxmac-dev/plugin-integrator-b3@v0.4.0"
```

or with the app's plugins (`pip install -e ".[plugins]"` in liminal-charts). The app loads it on its next
start. No key; `B3_HISTORY_YEARS` is its one setting.

## Compatibility

It is written for plugin API 2.5, the class contract (`PLUGIN`, an instance of `B3Plugin`, a `FeedPlugin`:
the exchanges a feed carries, `exchanges`, the databases its own code writes, `databases`, its
publication delay, `delays`, what it attaches to, `apis`, and its manual downloads, `manual` with `wanted` and
`check_file`; liminal-libs 1.114.0 or later). An app offering 2.5 or a later 2.x loads it; an app of another major, or
one older than 2.5, leaves it out and says why on the Plugins view.

## Develop

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install "liminal-libs @ git+https://github.com/pcxmac-dev/liminal-libs@main"
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pytest -q
```

Tests never send requests (small COTAHIST zips built in the tests are placed in tmp folders, and a tmp folder stands
in for your Downloads) and never read your keys or your real folders; nothing is downloaded by the build or the tests.
