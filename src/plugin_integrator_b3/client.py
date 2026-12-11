"""B3's COTAHIST files (the exchange's own quotes files, no key): every cash-market listing's day on
B3 (Sao Paulo, MIC BVMF) from the daily file of each session and the yearly file of each year.

Nothing is downloaded automatically (0.4.0, plugin API 2.5: B3's terms forbid automated collection, "vedada a coleta
automatizada"): the person downloads the files in their own browser from the addresses below, and imports them on the
plugin's page (liminal_libs.sources.manual), which copies each into the plugin's folder after `check` passed. This
module reads only what is in that folder. The files are at https://bvmf.bmfbovespa.com.br/InstDados/SerHist/
(checked 2026-11-02 with one request, before automatic downloads were turned off: the daily file of Friday 2026-10-30,
HTTP 200, application/x-zip-compressed, 588 KB, Last-Modified 23:55 UTC that evening, so a session's file is out
about three hours after its close):
- COTAHIST_D{DDMMYYYY}.ZIP, one a session, every listing's day in it (16,811 records that day);
- COTAHIST_A{YYYY}.ZIP, one a year, every session of the year so far (60 to 90 MB zipped, about a
  gigabyte of text, most of it options); never downloaded during the build or the tests.
Each is a zip of one text file (COTAHIST_D30102026.TXT): fixed-width records of 245 characters ended
by CRLF, ASCII that day, read as latin-1 (B3's layout allows accented names): a header (type 00,
"00COTAHIST.2026BOVESPA 20261030"), the quotes (type 01), a trailer (type 99: the count of quotes).
A quote's fields (1-based positions; B3's layout, the widths of the rb3 template):
  TIPREG 1-2, DATA 3-10 (YYYYMMDD), CODBDI 11-12, CODNEG 13-24, TPMERC 25-27, NOMRES 28-39,
  ESPECI 40-49, PRAZOT 50-52, MODREF 53-56, PREABE 57-69, PREMAX 70-82, PREMIN 83-95, PREMED 96-108,
  PREULT 109-121, PREOFC 122-134, PREOFV 135-147, TOTNEG 148-152, QUATOT 153-170, VOLTOT 171-188,
  PREEXE 189-201, INDOPC 202, DATVEN 203-210, FATCOT 211-217, PTOEXE 218-230, CODISI 231-242,
  DISMES 243-245.
Prices carry two implied decimals (PREULT 0000000005271 is R$ 52.71) and are quoted per FATCOT
shares (1 for all but three records that day: 100 for IBOV11, 1000 for two funds), so they are
divided by it here and every bar is one share's; QUATOT is the day's shares (the volume), PREMED the
average price (the vwap), TOTNEG the trades; VOLTOT = PREMED x QUATOT / FATCOT, checked.
Kept: the cash market (TPMERC 010; the options and their exercises, the forward and the fractional
market, 020, are left) of the standard lot (CODBDI 02, and 05 to 09 and 11: the same lots of
companies under sanction, concordata, recovery or intervention; Braskem's were in 07 that day), the
real estate funds (12), the agribusiness funds (13) and the ETFs (14, certificates of investment):
that day 319 + 286 + 3 + 252 of the 1,481 cash records. Left: BDRs (34, 35, 36: ESPECI DRN, DR1 to
DR3, DRE), rights and receipts (10), bonuses (22), auctions and the rest.
"""
from __future__ import annotations

import io
import os
import re
import secrets
import sqlite3
import threading
import zipfile
import zlib
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterator

from liminal_libs.errors import NotEntitled, NotHeld, SourceError
from liminal_libs.models import Exchange, Instrument, country, instrument_class, listing_ticker, suffix_mic
from liminal_libs.sources import manual
from liminal_libs.sources.archive import ET, Archive, bounds, ms
from liminal_libs.sources.manual import Checked, FileKind, Refused, Wanted

from .apis import NAME as API_NAME
from .facts import NOTES

BASE_URL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist"  # the files' folder: opened in the person's browser
MIC = "BVMF"
B3 = Exchange("b3", 1, "B3", country("BR"), mic=MIC, acronym="B3", type="exchange")
START = date(1995, 1, 2)  # the first session served: B3's files reach further back, in older currencies
CASH = "010"  # TPMERC: the cash market
STANDARD_LOT = ("02", "05", "06", "07", "08", "09", "11")  # CODBDI: the standard lot, whatever the company's standing
FUNDS = ("12", "13", "14")  # CODBDI: real estate funds, agribusiness funds, ETFs
KEPT_BDI = frozenset(STANDARD_LOT + FUNDS)
RECORD = 245
DAY_CACHE = 64  # daily files held in memory for the run (about 600 quotes each), the oldest let go
LISTING_SESSIONS = 5  # the sessions whose files list the listings: a paper trading some days only is still listed
MAX_CODES = 50_000  # distinct listings a year's file may name (B3's cash market has about 2,000): more is not its file
REFRESH_GAP = 20  # sessions of this year not held: more of them, and the year's file is listed first (one for them all)
DAILY_WANTED = 20  # session files listed at most
DAILY_RE = re.compile(r"COTAHIST_D(\d{2})(\d{2})(\d{4})\.ZIP")
YEARLY_RE = re.compile(r"COTAHIST_A(\d{4})\.ZIP")


def _session_span(f) -> "tuple[date, date] | None":
    try:
        d = date(int(f["yyyy"]), int(f["mm"]), int(f["dd"]))
    except (KeyError, ValueError):
        return None
    return d, d


def _year_span(f) -> "tuple[date, date] | None":
    try:
        y = int(f["yyyy"])
        return date(y, 1, 1), date(y, 12, 31)
    except (KeyError, ValueError):
        return None


# the files a person imports (plugin API 2.5, liminal_libs.sources.manual): a session's, kept in daily/, and a year's,
# kept in the plugin's folder with its index beside it
DAILY = FileKind("daily", "a session's file", r"COTAHIST_D(?P<dd>\d{2})(?P<mm>\d{2})(?P<yyyy>\d{4})\.ZIP",
                 "COTAHIST_D{dd}{mm}{yyyy}.ZIP", BASE_URL + "/COTAHIST_D{dd}{mm}{yyyy}.ZIP", _session_span,
                 folder="daily/", max_bytes=8 << 20, max_unpacked=80 << 20)
YEARLY = FileKind("yearly", "a year's file", r"COTAHIST_A(?P<yyyy>\d{4})\.ZIP", "COTAHIST_A{yyyy}.ZIP",
                  BASE_URL + "/COTAHIST_A{yyyy}.ZIP", _year_span, folder="", max_bytes=256 << 20,
                  max_unpacked=3 << 30)


def daily_name(d: date) -> str:
    return f"COTAHIST_D{d:%d%m%Y}.ZIP"


def yearly_name(year: int) -> str:
    return f"COTAHIST_A{year}.ZIP"


def b3_code(ticker: str) -> str | None:
    """B3's code of a stored ticker (PETR4 for PETR4.SA; a bare code as it is); None for a listing
    elsewhere (7203.T, BRK.B) or what is no code at all."""
    t = ticker.strip().upper()
    base, dot, tail = t.rpartition(".")
    if base and dot:
        return base if suffix_mic(tail) == MIC and base.isalnum() else None
    return t if t.isalnum() else None


def latest_weekday(d: date) -> date:
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def weekdays(lo: date, hi: date) -> Iterator[date]:
    """The weekdays from lo to hi, both included."""
    d = lo
    while d <= hi:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def weekdays_after(after: date, upto: date) -> int:
    """How many weekdays fall after `after`, up to `upto` included."""
    return sum(1 for _ in weekdays(after + timedelta(days=1), upto))


def first_day(years: int, today: date) -> date:
    """The first session served with `years` yearly files kept, the current year's counted: January 1
    of the earliest of them, never before START."""
    return max(START, date(today.year - max(1, years) + 1, 1, 1))


def day_ms(d: date) -> int:
    """A day bar's stamp: midnight US/Eastern of the B3 session's date (the library's rule for every
    listing, abroad too)."""
    return ms(datetime(d.year, d.month, d.day, tzinfo=ET))


_history_lock = threading.Lock()
_history: list = []  # the history calendar, built once (history_calendar)


def history_calendar():
    """The same calendar (exchange_calendars' BVMF) over the history B3's files can be kept for: from START to today,
    built once (a tenth of a second). The library's world_calendar is built from 30 days back only (the Markets globe's
    span), so every older weekday was one it could not judge: B3's closures on Dec 31 of 2024 and 2025, after each
    year's file's last session, were not bridged, and PETR4.SA waited for files B3 never makes (0.4.1). Its sessions,
    checked against the three yearly files held on 2026-12-03, are the files' days exactly (2024, 2025 and 2026 to
    Dec 3)."""
    with _history_lock:
        if not _history:
            import exchange_calendars as xc

            _history.append(xc.get_calendar(MIC, start=START.isoformat(), end=date.today().isoformat()))
        return _history[0]


def _judged(cal, d: date) -> bool | None:
    if cal is None or not cal.first_session.date() <= d <= cal.last_session.date():
        return None
    return bool(cal.is_session(d.isoformat()))


def b3_session(d: date) -> bool | None:
    """Whether B3 had a session on `d`, by its own calendar (the library's world_calendar: exchange_calendars' BVMF,
    which knows its holidays from a month back to a year on; an older day by the same calendar over the history,
    history_calendar); None when it cannot say (a day outside both, or no calendar here)."""
    for calendar in (_world, history_calendar):
        try:
            said = _judged(calendar(), d)
        except Exception:  # noqa: BLE001 - the calendar is a help, never a stop
            said = None
        if said is not None:
            return said
    return None


def _world():
    from liminal_libs.sessions import world_calendar

    return world_calendar(MIC)


@dataclass(frozen=True)
class Quote:
    """One kept record: a listing's day."""
    day: date
    code: str  # CODNEG: PETR4
    bdi: str  # CODBDI: 02 the standard lot, 12 a real estate fund, 14 an ETF ...
    name: str  # NOMRES and ESPECI: "PETROBRAS PN N2"
    especi: str  # the kind of paper: ON, PN, UNT, CI (a fund's quota) ...
    isin: str
    currency: str  # BRL (MODREF "R$")
    factor: int  # FATCOT: the shares a price in the file is quoted for
    bar: dict = field(default_factory=dict)  # t, o, h, l, c, v, vw, n


def read_quote(line: str) -> Quote | None:
    """A type 01 record of the cash market in a kept BDI as a Quote; None for any other record, and
    for one whose numbers cannot be read or that has no closing price."""
    if len(line) < RECORD or line[0:2] != "01" or line[24:27] != CASH or line[10:12] not in KEPT_BDI:
        return None
    try:
        d = date(int(line[2:6]), int(line[6:8]), int(line[8:10]))
        factor = int(line[210:217]) or 1
        o, h, l, vw, c = (int(line[a:b]) / 100 / factor for a, b in ((56, 69), (69, 82), (82, 95), (95, 108), (108, 121)))
        n, v = int(line[147:152]), float(int(line[152:170]))
    except ValueError:
        return None
    if c <= 0:
        return None
    o = o if o > 0 else c
    h, l = max(h, o, c), min(x for x in (l, o, c) if x > 0)
    currency = line[52:56].strip()
    return Quote(d, line[12:24].strip(), line[10:12], " ".join((line[27:39] + " " + line[39:49]).split()),
                 line[39:49].strip(), line[230:242].strip(), "BRL" if currency == "R$" else currency, factor,
                 {"t": day_ms(d), "o": o, "h": h, "l": l, "c": c, "v": v, "vw": vw if vw > 0 else None, "n": n})


def quotes_in(lines, day: date | None = None, year: int | None = None, name: str = "the file") -> Iterator[Quote]:
    """The kept quotes of a COTAHIST text (its binary lines), the header and the trailer checked: the
    first line names COTAHIST, the trailer's count is the quotes' (a file cut short, or of another
    layout, is an error: never a short history). With `day` (a session's file) every record's date
    (DATA, 3-10) is that day and the header names its year; with `year` (a year's file) every
    record's date is in that year and the header names it (or the next: a year's file made in
    January). A record of another day is an error in words, never quotes of the wrong session."""
    first, n, trailer = True, 0, None
    want = f"{day:%Y%m%d}" if day is not None else None
    years = ({str(day.year)} if day is not None else {str(year), str(year + 1)} if year is not None else None)
    for raw in lines:
        line = raw.decode("latin-1").rstrip("\r\n")
        if first:
            first = False
            if not line.startswith("00COTAHIST"):
                raise SourceError(200, f"not a COTAHIST file (it begins {line[:24]!r})")
            if years is not None and (line[10:11] != "." or line[11:15] not in years):
                raise SourceError(200, f"{name}'s header names {line[2:15]!r}: not that "
                                       + ("session's" if day is not None else "year's") + " file")
            continue
        kind = line[0:2]
        if kind == "01":
            n += 1
            data = line[2:10]
            if want is not None and data != want:
                raise SourceError(200, f"a record of {data[:4]}-{data[4:6]}-{data[6:8]} in {name}: not that session's file")
            if year is not None and data[:4] != str(year):
                raise SourceError(200, f"a record of {data[:4]}-{data[4:6]}-{data[6:8]} in {name}: not that year's file")
            q = read_quote(line)
            if q is not None:
                yield q
        elif kind == "99":
            trailer = line
    if first:
        raise SourceError(200, "an empty file")
    if trailer is None:
        raise SourceError(200, f"the file is cut short: no trailer after {n:,} records")
    try:
        total = int(trailer[31:42])
    except ValueError:
        total = -1
    if total not in (n, n + 2):
        raise SourceError(200, f"the trailer counts {total:,} records, {n:,} read: cut short, or the layout changed")


def made_on(header: str) -> date | None:
    """The day a COTAHIST file was made, as its header says (DATA-GERACAO, 24-31: "00COTAHIST.2026BOVESPA 20261030");
    None when it cannot be read."""
    text = header[23:31]
    if len(text) != 8 or not text.isdigit():
        return None
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    except ValueError:
        return None


def file_made(path: Path, kind: FileKind | None = None) -> tuple[date | None, date | None]:
    """The day a held file was made, twice: as its header says (its first record alone, made_on) and as its zip's
    entry is dated (B3 packs it at night: the real 2024 and 2025 files at 00:09 and 00:15 on Dec 31, their headers
    saying Dec 31 and Dec 30), each None when it cannot be read; both through the zip's guards."""
    kind = kind or YEARLY
    try:
        z, info = manual.open_archive(path, kind)
        try:
            packed = date(*info.date_time[:3])
        except (TypeError, ValueError):
            packed = None
        with z, manual.capped(z.open(info), kind.max_unpacked) as f:
            for raw in manual.records(f):
                line = raw.decode("latin-1")
                return (made_on(line) if line.startswith("00COTAHIST") else None), packed
    except (Refused, SourceError, zipfile.BadZipFile, OSError, zlib.error):
        return None, None
    return None, packed


def header_made(path: Path, kind: FileKind | None = None) -> date | None:
    """The day a held file was made, as its header says (file_made); None when it cannot be read (its reach is then
    its last session's)."""
    return file_made(path, kind)[0]


def year_final(year: int, last: date | None, made: "list[date | None]", imported: date | None, today: date,
               is_session: Callable[[date], bool | None]) -> bool:
    """Whether a past year's copy held is B3's final one, so every weekday after its last session to Dec 31 is a day
    without a session, a gap whatever the calendar says (0.4.1, the review: B3 packs a year's final file the night
    after its last session, so its header's date is that session's or the next day's, never past it, and the file
    alone cannot tell a closure the calendar does not know from a copy taken before a later session). It is when:
      - the year is over (today after Dec 31) and the copy was imported after it too (`imported`: the day the copy
        landed, its file's change time; B3 never renews a year's file once the year is over), and
      - B3 made it (the later of its header's date and its zip entry's, never after it landed) on or after the last
        weekday past its last session that the calendar does not call a holiday (a copy made before then, downloaded
        in December and imported in January, can miss sessions: it is not final, and the year's file is wanted again).
    Only a copy made on the morning of that last weekday and downloaded that very day, then imported after the year,
    could be taken for final wrongly; nothing else is."""
    end = date(year, 12, 31)
    if last is None or imported is None or today <= end or imported <= end:
        return False
    after = [d for d in weekdays(last + timedelta(days=1), end) if is_session(d) is not False]
    if not after:
        return True
    when = [d for d in made if d is not None]
    return bool(when) and min(max(when), imported) >= after[-1]


def year_reach(year: int, last: date | None, made: date | None, today: date | None = None) -> date | None:
    """The last day a year's file answers for (0.4.1): its last session, or the day before the day it was made when
    that is later (B3 makes a year's file again after each session, at night: one made on day M holds every session to
    M - 1; the real 2024 and 2025 files were made at 00:09 and 00:15 on Dec 31), never past Dec 31 of its year nor
    today. A weekday up to it with no record in the file had no session: it is a gap, never a file to wait for, whatever
    the calendar says of it (the user, 2026-12-03: "If there is no official holiday leave a gap")."""
    if last is None:
        return None
    out = last
    if made is not None:
        out = max(out, min(made - timedelta(days=1), date(year, 12, 31)))
    if today is not None:
        out = min(out, max(last, today))
    return out


def _read(source, kind: FileKind, day: date | None, name: str) -> list[Quote]:
    """A session's file's quotes through the zip's guards (manual.open_archive: one text member, no path in a
    name, not encrypted, its size and ratio capped) and capped reads (manual.capped, manual.records)."""
    z, info = manual.open_archive(source, kind)
    with z, manual.capped(z.open(info), kind.max_unpacked) as f:
        out = list(quotes_in(manual.records(f), day=day, name=name))
    if not out:
        raise SourceError(200, f"no cash-market quotes in {name} (its layout changed?)")
    return out


def read_path(path: Path, kind: FileKind = DAILY, day: date | None = None) -> list[Quote]:
    """A session's file's quotes, from the file (its guards: _read); Refused or SourceError in words."""
    return _read(path, kind, day, Path(path).name)


def read_file(data: bytes, day: date | None = None) -> list[Quote]:
    """A session's file's quotes, from the zip's bytes (the same guards as read_path)."""
    try:
        return _read(io.BytesIO(data), DAILY, day, "the file")
    except Refused as e:
        raise SourceError(200, e.words) from None


def listing_type(q: Quote) -> str:
    """The directory's type of a listing: CS for a company's shares and units (ON, PN, UNT), ETF for
    an ETF's quotas (CI in BDI 14), FUND for a fund's (CI in 12 and 13; a FIDC), else the paper's
    kind as B3 names it (IBO for IBOV11)."""
    kind = q.especi.split()[0] if q.especi.split() else ""
    if kind.startswith(("ON", "PN", "UNT")):
        return "CS"
    if kind.startswith("CI"):
        return "ETF" if q.bdi == "14" else "FUND"
    if kind.startswith("FIDC"):
        return "FUND"
    return kind.rstrip("/") or "OTHER"


def _num(d: date) -> int:
    return d.year * 10_000 + d.month * 100 + d.day


def _date(n: int) -> date:
    return date(n // 10_000, n // 100 % 100, n % 100)


SCHEMA = """
CREATE TABLE bars (code TEXT NOT NULL, day INTEGER NOT NULL, o REAL, h REAL, l REAL, c REAL, vw REAL, v REAL, n INTEGER,
                   PRIMARY KEY (code, day)) WITHOUT ROWID;
CREATE TABLE listings (code TEXT PRIMARY KEY, day INTEGER, bdi TEXT, name TEXT, especi TEXT, isin TEXT, currency TEXT,
                       factor INTEGER);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""

# one lock per index path: two builds of one year publish one at a time, and a build of another year does not wait
_publication_locks: dict[str, threading.Lock] = {}
_publication_locks_guard = threading.Lock()


def _publication_lock(dest: Path) -> threading.Lock:
    """The lock for putting one finished index in its place. Keyed by the destination, so two builds of the same
    file cannot pass the stamp check and rename together."""
    key = os.path.normcase(os.path.abspath(dest))
    with _publication_locks_guard:
        lock = _publication_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _publication_locks[key] = lock
        return lock


def _unique_index_temp(dest: Path) -> Path:
    """A new temporary beside `dest` that belongs to this build alone (never a shared `<name>.tmp` another build
    could unlink). Created exclusively, with the mode this process's files have."""
    folder = dest.parent
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    for _ in range(100):
        path = folder / f"{dest.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        try:
            fd = os.open(path, flags)
        except FileExistsError:
            continue
        os.close(fd)
        return path
    raise SourceError(0, f"no temporary name beside {dest.name}")


def _index_stamp(path: Path) -> str | None:
    """The stamp written into a finished index at `path`, or None when it is not one (missing, unread, or still
    being written)."""
    try:
        uri = f"{path.resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as con:
            row = con.execute("SELECT value FROM meta WHERE key = ?", ("stamp",)).fetchone()
    except (sqlite3.Error, OSError, ValueError):
        return None
    return row[0] if row else None


class YearIndex:
    """A yearly file's kept quotes in a SQLite file beside it (COTAHIST_A2026.db): built once from the
    zip in one pass (rebuilt when the zip changes), so a listing's days are read by its code at once
    and nothing of the gigabyte stays in memory. Opened for each read and closed after it."""

    def __init__(self, zip_path: Path):
        self.zip = zip_path
        self.path = zip_path.with_suffix(".db")
        self._made: tuple[date | None, date | None] | None = None  # the days it was made (file_made), read once

    def _stamp(self) -> str:
        st = self.zip.stat()
        return f"{st.st_size}:{int(st.st_mtime)}"

    def _query(self, sql: str, args: tuple) -> list[tuple]:
        """Rows of the index, opened for the read alone (never made: sqlite would make an empty file). A year
        that cannot be read is a SourceError, the run's to say, not sqlite's OperationalError (the review of
        2026-11-21, item 26: a refresh that failed left an index with no file, and "no such table: meta"
        stopped the run). Its URI is made of the path made absolute: a data folder named relative to where the app
        runs (LIMINAL_DB=data\\liminal.db) gives a relative one, which Path.as_uri() refuses (item 14's review, A5)."""
        try:
            with closing(sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True)) as con:
                return con.execute(sql, args).fetchall()
        except sqlite3.Error as e:
            raise SourceError(0, f"{self.path.name} cannot be read ({e}): it is built again next run") from e

    def meta(self, key: str) -> str | None:
        rows = self._query("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0][0] if rows else None

    def fresh(self) -> bool:
        """Whether the index is here and of the zip as it is now."""
        if not self.zip.exists() or not self.path.exists():
            return False
        try:
            return self.meta("stamp") == self._stamp()
        except (sqlite3.Error, SourceError):
            return False

    def last(self) -> date | None:
        """The last session in the file."""
        value = self.meta("last")
        return _date(int(value)) if value else None

    def _made_days(self) -> tuple[date | None, date | None]:
        """The days the file was made (its header's, its zip entry's): kept in the index since 0.4.1; for an index
        built before, read once from the zip (file_made)."""
        if self._made is None:
            kept = tuple(_date(int(v)) if v and v.isdigit() else None for v in (self.meta("made"), self.meta("packed")))
            read = file_made(self.zip) if None in kept else (None, None)
            self._made = (kept[0] or read[0], kept[1] or read[1])
        return self._made

    def made(self) -> date | None:
        """The day the file was made, as its header says (_made_days)."""
        return self._made_days()[0]

    def imported(self) -> date | None:
        """The day the copy landed here: its file's change time (an import writes the copy afresh); None when it is
        not here."""
        try:
            return datetime.fromtimestamp(self.zip.stat().st_mtime, ET).date()
        except (OSError, ValueError, OverflowError):
            return None

    def final(self, today: date | None = None, is_session: Callable[[date], bool | None] | None = None) -> bool:
        """Whether it is B3's final copy of a year over (year_final)."""
        last = self.last()
        if last is None:
            return False
        return year_final(last.year, last, list(self._made_days()), self.imported(),
                          today or datetime.now(ET).date(), is_session or (lambda d: None))

    def reach(self, today: date | None = None, is_session: Callable[[date], bool | None] | None = None) -> date | None:
        """The last day the file answers for: Dec 31 for a year's final copy (final), else year_reach (its last
        session, or the day before it was made)."""
        last = self.last()
        if last is None:
            return None
        if self.final(today, is_session):
            return date(last.year, 12, 31)
        return year_reach(last.year, last, self.made(), today)

    def build(self, kind: FileKind = YEARLY, year: int | None = None) -> None:
        """One pass over the zip into a new index (the old one replaced only when the new is complete and still
        that zip), through the zip's guards (manual.open_archive, capped reads); with `year`, every record of that
        year. The temporary is this build's alone, beside the index. Publication of one destination waits its turn
        and keeps the file only when the zip is still the copy that was indexed. A failure removes that temporary
        and no other build's file."""
        stamp = self._stamp()  # the copy about to be read; checked again under the lock before it is published
        tmp = _unique_index_temp(self.path)
        try:
            con = sqlite3.connect(tmp)
            try:
                con.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;" + SCHEMA)
                insert = "INSERT OR REPLACE INTO bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
                latest: dict[str, Quote] = {}
                batch: list[tuple] = []
                n, last = 0, None
                made, packed = file_made(self.zip, kind)
                z, info = manual.open_archive(self.zip, kind)
                with z, manual.capped(z.open(info), kind.max_unpacked) as f:
                    for q in quotes_in(manual.records(f), year=year, name=self.zip.name):
                        n += 1
                        b = q.bar
                        batch.append((q.code, _num(q.day), b["o"], b["h"], b["l"], b["c"], b["vw"], b["v"], b["n"]))
                        if last is None or q.day > last:
                            last = q.day
                        was = latest.get(q.code)
                        if was is None or q.day >= was.day:
                            latest[q.code] = q
                            if was is None and len(latest) > MAX_CODES:  # what a crafted file can make it hold, bounded
                                raise SourceError(200, f"{self.zip.name} names more than {MAX_CODES:,} listings: not "
                                                       "B3's file")
                        if len(batch) >= 5000:
                            con.executemany(insert, batch)
                            batch.clear()
                if batch:
                    con.executemany(insert, batch)
                if not n or last is None:
                    raise SourceError(200, f"no cash-market quotes in {self.zip.name} (its layout changed?)")
                con.executemany("INSERT OR REPLACE INTO listings VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                [(q.code, _num(q.day), q.bdi, q.name, q.especi, q.isin, q.currency, q.factor)
                                 for q in latest.values()])
                con.executemany("INSERT OR REPLACE INTO meta VALUES (?, ?)",
                                [("stamp", stamp), ("last", str(_num(last))), ("quotes", str(n)),
                                 ("built", datetime.now(timezone.utc).isoformat(timespec="seconds"))]
                                + ([("made", str(_num(made)))] if made is not None else [])
                                + ([("packed", str(_num(packed)))] if packed is not None else []))
                con.commit()
            finally:
                con.close()
            self._publish(tmp, stamp)
        except BaseException:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        self._made = None

    def _publish(self, tmp: Path, stamp: str) -> None:
        """Put this build's finished temporary in the index's place. Serialized per destination. Refused, and the
        temporary left for the caller to remove, when the zip is no longer the copy that was indexed or the temporary
        is not that finished index."""
        with _publication_lock(self.path):
            try:
                current = self._stamp()
            except OSError:
                current = None
            written = _index_stamp(tmp)
            if written != stamp or current != stamp:
                raise SourceError(0, f"{self.zip.name} changed while its index was built")
            os.replace(tmp, self.path)

    def bars(self, code: str, lo: date, hi: date) -> list[dict]:
        """A listing's day bars from lo to hi (both included), oldest first."""
        rows = self._query("SELECT day, o, h, l, c, vw, v, n FROM bars WHERE code = ? AND day BETWEEN ? AND ? "
                           "ORDER BY day", (code, _num(lo), _num(hi)))
        return [{"t": day_ms(_date(day)), "o": o, "h": h, "l": l, "c": c, "v": v, "vw": vw, "n": n}
                for day, o, h, l, c, vw, v, n in rows]

    def listings(self) -> list[Quote]:
        """Every listing in the file, as its latest record names it (no bar)."""
        rows = self._query("SELECT code, day, bdi, name, especi, isin, currency, factor FROM listings", ())
        return [Quote(_date(day), code, bdi, name, especi, isin, currency, factor)
                for code, day, bdi, name, especi, isin, currency, factor in rows]

    def listing(self, code: str) -> Quote | None:
        """A listing as its latest record in the file names it (no bar)."""
        rows = self._query("SELECT day, bdi, name, especi, isin, currency, factor FROM listings WHERE code = ?", (code,))
        if not rows:
            return None
        day, bdi, name, especi, isin, currency, factor = rows[0]
        return Quote(_date(day), code, bdi, name, especi, isin, currency, factor)


class B3Source(Archive):
    """B3's cash-market day bars from the COTAHIST files the person imported into the plugin's folder (`folder`,
    sources/b3/ in the data folder): the recent days from the daily files in daily/, the history from the yearly files
    beside it (each indexed once), the last `years` calendar years of them. Nothing is downloaded: its client is the
    library's ManualClient, which refuses every request. Without a folder (a database in memory) it holds nothing.
    It says which days it can answer (`held_spans`, read by the collector, which asks nothing else), and whether a
    file landed after a moment (`held_since`). A weekday it holds no file for is NotHeld (B3's calendar's holidays
    aside): the symbol waits for it, no failure."""

    name = "b3"
    assets = ("stock",)
    archival = False

    def __init__(self, client, folder: Path | None = None, years: int = 2, today: date | None = None,
                 is_session: Callable[[date], bool | None] | None = None):
        super().__init__(client)
        self.folder = folder
        self.years = max(1, years)
        self.today = today
        self.is_session = is_session or b3_session  # B3's calendar: whether a day had a session (None: unknown)
        self._days: dict[date, dict[str, Quote] | None] = {}  # a session's quotes by code; None: no file held
        self._years: dict[int, YearIndex | None] = {}  # the yearly files' indexes; None: no file for the year
        self._recent_quotes: dict[str, Quote] | None = None
        self._spans: list[tuple[int, int]] | None = None

    def _today(self) -> date:
        return self.today or datetime.now(ET).date()

    def first_day(self) -> date:
        """The first session served: January 1 of the earliest year kept (first_day)."""
        return first_day(self.years, self._today())

    def resolutions(self, asset: str) -> tuple[str, ...]:
        return ("day",) if asset == "stock" else ()

    def covers(self, ticker: str) -> bool:
        return b3_code(ticker) is not None

    def exchanges(self) -> list[Exchange]:
        return [B3]

    # -- the files held ----------------------------------------------------------------------------

    def _daily_folder(self) -> Path | None:
        return self.folder / "daily" if self.folder is not None else None

    def held_days(self) -> list[date]:
        """The sessions whose daily file is held (canonical names only), oldest first."""
        return held_days(self.folder)

    def held_years(self) -> list[int]:
        return held_years(self.folder)

    def _held_paths(self) -> list[Path]:
        out: list[Path] = []
        if self.folder is None:
            return out
        out += [self.folder / yearly_name(y) for y in self.held_years()]
        out += [self.folder / "daily" / daily_name(d) for d in self.held_days()]
        return out

    def held_spans(self, timespan: str) -> list[tuple[int, int]]:
        """The days it can answer, as [lo, hi) ms runs (plugin API 2.5, DataSource.held_spans): each held daily file's
        session and each held, readable yearly file's January 1 to its reach (YearIndex.reach: its last session, or the
        day before it was made, 0.4.1), merged across weekends and the days B3's calendar calls no session
        (manual.day_runs). A weekday within them that has no record is a gap: the collector asks it, B3 answers no bar,
        and it is recorded so, never waited for. Read once a run."""
        if timespan != "day" or self.folder is None:
            return []
        if self._spans is None:
            spans = []
            for year in self.held_years():
                try:
                    index = self._year(year, date(year, 12, 31))
                    last = index.reach(self._today(), self.is_session) if index is not None else None
                except SourceError:
                    continue  # a year that cannot be read is not held (its page says so)
                if last is not None:
                    spans.append((date(year, 1, 1), last))
            self._spans = manual.runs_ms(manual.day_runs(self.held_days(), spans, self.is_session), day_ms)
        return list(self._spans)

    def held_since(self, when) -> bool:
        """Whether a file held landed after `when` (a symbol's last sync): an import makes it due at once."""
        if when is None:
            return False
        t = when.timestamp() if isinstance(when, datetime) else float(when)
        for p in self._held_paths():
            try:
                if p.stat().st_mtime > t:
                    return True
            except OSError:
                continue
        return False

    # -- the daily files ---------------------------------------------------------------------------

    def _day(self, d: date) -> dict[str, Quote] | None:
        """A session's quotes by code from its daily file in daily/, read once a run (DAY_CACHE of them kept);
        None when it is not held. A held file that cannot be read is an error in words (never deleted: import it
        again)."""
        if d in self._days:
            return self._days[d]
        name = daily_name(d)
        path = self._daily_folder() / name if self.folder is not None else None
        if path is None or not path.is_file():
            quotes = None
        else:
            try:
                quotes = {q.code: q for q in read_path(path, DAILY, d)}
            except Refused as e:
                raise SourceError(0, f"{name} in B3's folder cannot be read ({e.words}): import it again") from None
            except (SourceError, zipfile.BadZipFile, OSError) as e:
                raise SourceError(0, f"{name} in B3's folder cannot be read ({e}): import it again") from None
            NOTES.keep(API_NAME, {"Last daily file read": f"{name}: {len(quotes):,} listings kept"})
        while len(self._days) >= DAY_CACHE:
            del self._days[next(iter(self._days))]
        self._days[d] = quotes
        return quotes

    def _quotes_on(self, d: date) -> dict[str, Quote]:
        """A session's quotes. A weekday without a file held is a day without a session when B3's calendar says so
        (a holiday: no bars); otherwise its file is not here yet (NotHeld: the symbol waits for it)."""
        quotes = self._day(d)
        if quotes is not None:
            return quotes
        if self.is_session(d) is False:
            return {}
        raise NotHeld(self.name, daily_name(d))

    def _recent(self) -> dict[str, Quote]:
        """Every listing's latest quote: the newest yearly file's listings (its index: every listing of the year, as
        its latest record names it) with every daily file held newer than that file's last session over them, a
        newer day's record naming a listing in its place (0.4.1: the daily files alone, the newest LISTING_SESSIONS of
        them, gave the listings whenever one was held, so one session's file imported after the years' shrank the
        directory to that session's papers). With no yearly file held, the newest LISTING_SESSIONS daily files (a
        paper that trades some days only is still listed). A listing missing from the newest files is not dropped
        here: the directory retires a listing only by its own guarded rule. Empty when nothing is held (never an
        error: the directory is then left as it is)."""
        if self._recent_quotes is not None:
            return self._recent_quotes
        out: dict[str, Quote] = {}
        since: date | None = None  # the newest yearly file's last session: the daily files after it are read
        for year in reversed(self.held_years()):
            index = self._index_here(year)
            if index is None:
                continue
            try:
                listed, since = {q.code: q for q in index.listings()}, index.last()
            except SourceError:
                continue
            if listed:
                out = listed
                break
            since = None
        newer: dict[str, Quote] = {}
        found = 0
        for d in reversed(self.held_days()):
            if since is not None and d <= since:
                break
            try:
                quotes = self._day(d)
            except SourceError:
                continue
            if quotes:
                found += 1
                for code, q in quotes.items():
                    newer.setdefault(code, q)  # newest first: the first seen is the latest
                if since is None and found == LISTING_SESSIONS:
                    break
        out.update(newer)
        self._recent_quotes = out
        return out

    # -- the yearly files --------------------------------------------------------------------------

    def _zip(self, year: int) -> Path:
        return self.folder / yearly_name(year)

    def _build(self, index: YearIndex, year: int | None = None) -> None:
        """A held year's index built; a file that cannot be read is an error in words, and is kept (it is a copy of
        the file you gave: import it again to replace it)."""
        try:
            index.build(YEARLY, year)
        except Refused as e:
            raise SourceError(0, f"{index.zip.name} in B3's folder cannot be read ({e.words}): import it again") from None
        except (SourceError, zipfile.BadZipFile, OSError, sqlite3.Error) as e:
            raise SourceError(0, f"{index.zip.name} in B3's folder cannot be read ({e}): import it again") from None

    def _year(self, year: int, upto: date) -> YearIndex | None:
        """The year's index, when its file is held (built when the file changed); None without a folder, and for
        a year whose file is not held. Nothing is downloaded."""
        if self.folder is None:
            return None
        if year not in self._years:
            path = self._zip(year)
            index = YearIndex(path) if path.exists() else None
            if index is not None and not index.fresh():
                self._build(index, year)
            self._years[year] = index
        return self._years[year]

    def _index_here(self, year: int) -> YearIndex | None:
        """A year's index when it is in the folder already and fresh (nothing built)."""
        if self.folder is None:
            return None
        index = self._years.get(year)
        if index is None and year not in self._years:
            path = self._zip(year)
            index = YearIndex(path) if path.exists() else None
        return index if index is not None and index.fresh() else None

    # -- the contract ------------------------------------------------------------------------------

    def bar_pages(self, ticker, start, end, timespan, multiplier=1, descending=False, asset="stock",
                  limit: int | None = None) -> Iterator[list[dict]]:
        if timespan != "day":
            raise NotEntitled(0, "B3's COTAHIST files are daily")
        code = b3_code(ticker)
        if code is None:
            raise NotEntitled(0, f"{ticker} is not a B3 listing (PETR4.SA)")
        a, b = bounds(start, end, ET)
        # [start, end) is half-open for datetimes (the collector's spans end at midnight of the day after the last
        # one held): the day that starts at `end` is never asked, nor a day whose bar falls outside [a, b)
        last = _date_of(end - timedelta(microseconds=1)) if isinstance(end, datetime) else end
        first, last = max(_date_of(start), self.first_day()), min(last, self._today())
        bars: list[dict] = []
        for year in range(first.year, last.year + 1):
            lo, hi = max(first, date(year, 1, 1)), min(last, date(year, 12, 31))
            index = self._year(year, hi)
            covered = index.reach(self._today(), self.is_session) if index is not None else None  # to it: a gap
            if index is not None:
                bars += index.bars(code, lo, hi)
            for d in weekdays(lo if covered is None else max(lo, covered + timedelta(days=1)), hi):
                if not a <= day_ms(d) < b:
                    continue
                q = self._quotes_on(d).get(code)
                if q is not None:
                    bars.append(q.bar)
        bars = [x for x in bars if a <= x["t"] < b]
        bars.sort(key=lambda x: -x["t"] if descending else x["t"])
        yield bars[:limit] if limit else bars

    def listings(self, exchange: str) -> list[dict]:
        """Every listing in the newest yearly file held and the session files after it (else the newest LISTING_SESSIONS
        session files: _recent), under its stored name (PETR4.SA), named as B3 names it (PETROBRAS PN N2), typed
        (listing_type)."""
        if exchange.strip().upper() != MIC:
            raise NotImplementedError(f"b3 lists B3's listings only ({MIC})")
        return [{"ticker": listing_ticker(q.code, MIC), "name": q.name, "exchange": MIC, "type": listing_type(q),
                 "figi": None, "kind": "stock"} for q in sorted(self._recent().values(), key=lambda q: q.code)]

    def instrument(self, ticker: str, resolve_exchange: bool = True) -> Instrument:
        """A listing's record from the files: its name and ISIN as the latest file naming it has them
        (the last sessions', then the yearly files in the folder), its exchange B3, its currency; no
        listing date (the files do not say: the library's rule for a listing abroad applies)."""
        code = b3_code(ticker)
        if code is None:
            raise NotEntitled(0, f"{ticker} is not a B3 listing (PETR4.SA)")
        q = self._recent().get(code)
        if q is None:
            for year in range(self._today().year, self.first_day().year - 1, -1):
                index = self._index_here(year)
                q = index.listing(code) if index is not None else None
                if q is not None:
                    break
        if q is None:
            if not self.held_days() and not self.held_years():
                raise NotHeld(self.name, daily_name(latest_weekday(self._today() - timedelta(days=1))))
            raise SourceError(404, f"B3: {code} is in none of the last {LISTING_SESSIONS} sessions' files"
                                   + (" nor in the yearly files here" if self.folder is not None else ""))
        kind = listing_type(q)
        return instrument_class(kind)(ticker=listing_ticker(code, MIC), name=q.name, primary_exchange=B3,
                                      currency=q.currency, list_date=None,
                                      details={"code": q.code, "name": q.name, "especi": q.especi, "type": kind,
                                               "isin": q.isin, "bdi": q.bdi, "factor": q.factor,
                                               "date": q.day.isoformat(), "source": "B3 COTAHIST"})


def _date_of(x) -> date:
    if isinstance(x, datetime):
        return (x if x.tzinfo else x.replace(tzinfo=ET)).astimezone(ET).date()
    return x


# -- what is held, what is wanted, and a file's checks (plugin API 2.5) -----------------------------------------------

def held_days(folder: Path | None) -> list[date]:
    """The sessions whose daily file is in daily/ under its own name, oldest first."""
    if folder is None:
        return []
    out = []
    try:
        with os.scandir(folder / "daily") as it:
            for e in it:
                m = DAILY_RE.fullmatch(e.name)
                if m and e.is_file(follow_symlinks=False):
                    try:
                        out.append(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
                    except ValueError:
                        continue
    except OSError:
        return []
    return sorted(out)


def held_years(folder: Path | None) -> list[int]:
    """The years whose yearly file is in the folder under its own name, oldest first."""
    if folder is None:
        return []
    try:
        with os.scandir(folder) as it:
            return sorted(int(m.group(1)) for e in it if (m := YEARLY_RE.fullmatch(e.name))
                          and e.is_file(follow_symlinks=False))
    except OSError:
        return []


def _short(d: date) -> str:
    return f"{d:%a %b} {d.day}"


def wanted_files(folder: Path | None, years: int, today: date, held: list, stored_through: date | None,
                 is_session: Callable[[date], bool | None] = b3_session) -> list[Wanted]:
    """The files B3 wants and does not hold, newest first: this year's sessions not held, after the newest day held or
    stored or in a hole between the files held (the year's file first when more than REFRESH_GAP of them are missing:
    one file for them all), at most DAILY_WANTED of them; then each year kept before this one whose yearly file is not
    held, or whose copy held ends (its reach) before a day B3's calendar calls a session that no daily file held
    answers (0.4.1: a copy of the year's file taken before the year ended, or made before its last sessions; the newer
    copy is wanted)."""
    by_kind: dict[str, dict[str, object]] = {"daily": {}, "yearly": {}}
    for h in held:
        by_kind.setdefault(h.kind, {})[h.name] = h
    out: list[Wanted] = []
    newest = latest_weekday(today - timedelta(days=1))  # the newest session whose file is out
    jan1 = date(today.year, 1, 1)
    year_to = None  # this year's file's reach: the days to it are held
    if folder is not None and yearly_name(today.year) in by_kind["yearly"]:
        index = YearIndex(folder / yearly_name(today.year))
        try:
            year_to = index.reach(today, is_session) if index.fresh() else None
        except SourceError:
            year_to = None
    held_daily = {h.first for h in held if h.kind == "daily"}
    this_year = sorted(d for d in held_daily if d >= jan1)
    files_to = max([d for d in (year_to, this_year[-1] if this_year else None) if d is not None], default=None)
    files_from = jan1 if year_to is not None else this_year[0] if this_year else None
    stored = stored_through if stored_through is not None and stored_through >= jan1 else None

    def wants(d: date) -> bool:
        """A session of this year not held: after every day held or stored, or a hole between the files held (0.4.1,
        the review: a session missing between two session files was never listed, and the symbol waited for it with
        nothing wanted; a day the database stores before the first file held is not asked again)."""
        if d in held_daily or (year_to is not None and d <= year_to):
            return False
        hole = files_from is not None and files_from < d < files_to
        if not hole and stored is not None and d <= stored:
            return False
        return is_session(d) is not False

    missing = [d for d in weekdays(jan1, newest) if wants(d)]
    if len(missing) > REFRESH_GAP:
        out.append(Wanted("yearly", yearly_name(today.year), YEARLY.url.format(yyyy=today.year), jan1,
                          min(newest, date(today.year, 12, 31)),
                          f"{len(missing)} sessions of {today.year} are not here: one file for them all (60 to 90 MB, "
                          "renewed by B3 each evening)"))
    for d in sorted(missing, reverse=True)[:DAILY_WANTED]:
        unsure = is_session(d) is None
        out.append(Wanted("daily", daily_name(d), DAILY.url.format(dd=f"{d:%d}", mm=f"{d:%m}", yyyy=f"{d:%Y}"), d, d,
                          f"the session of {_short(d)}" + ("; B3's calendar cannot say whether this was a session; "
                                                            "a day without one has no file" if unsure else "")))
    floor = first_day(years, today).year
    for year in range(today.year - 1, floor - 1, -1):
        if yearly_name(year) not in by_kind["yearly"]:
            out.append(Wanted("yearly", yearly_name(year), YEARLY.url.format(yyyy=year), date(year, 1, 1),
                              date(year, 12, 31), f"the history kept (B3_HISTORY_YEARS = {years} reaches back to "
                                                  f"{floor})"))
            continue
        ends = _held_reach(folder, year, today, is_session)
        if ends is None or ends >= date(year, 12, 31):
            continue
        after = [d for d in weekdays(ends + timedelta(days=1), date(year, 12, 31))
                 if d not in held_daily and is_session(d) is True]
        if after:
            out.append(Wanted("yearly", yearly_name(year), YEARLY.url.format(yyyy=year), after[0], after[-1],
                              f"the copy held ends {ends}: {len(after)} sessions of {year} after it are not here "
                              "(B3's file of the year holds them now; import it again)"))
    return out


def _held_reach(folder: Path | None, year: int, today: date,
                is_session: Callable[[date], bool | None] = b3_session) -> date | None:
    """A held year's file's reach (YearIndex.reach), when its index is here and fresh; None when it cannot say."""
    if folder is None:
        return None
    index = YearIndex(folder / yearly_name(year))
    try:
        return index.reach(today, is_session) if index.fresh() else None
    except SourceError:
        return None


def check(staged: Path, kind: FileKind, fields, folder: Path | None, years: int, today: date) -> Checked:
    """A file the person gave, copied in beside where it lands (`staged`), checked as B3's downloads always were
    before anything is kept: the zip's guards, the header (COTAHIST, its year), the trailer's count, every record of
    the file's own session (a daily file) or year (a yearly one, indexed now beside the copy), at least one cash-
    market quote; a day before the history kept or not come yet refused, and a year's file older than the one held.
    Refused in words on any failure."""
    floor = first_day(years, today)
    if kind.name == "daily":
        span = kind.span(fields)
        if span is None:
            raise Refused("not a real session's name", 422)
        day = span[0]
        if day < floor:
            raise Refused(f"the session of {day} is before the history kept (from {floor}): raise B3_HISTORY_YEARS "
                          "to keep it", 422)
        if day > today:
            raise Refused(f"the session of {day} has not come yet", 422)
        try:
            quotes = read_path(staged, kind, day)
        except SourceError as e:
            raise Refused(e.message, 422) from None
        n = len(quotes)
        return Checked(day, day, n, n, f"{n:,} cash-market quotes of the session of {day}")
    if kind.name != "yearly":
        raise Refused(f"B3 takes no {kind.name} file", 422)
    year = int(fields["yyyy"])
    if not floor.year <= year <= today.year:
        raise Refused(f"{year} is outside the history kept ({floor.year} to {today.year}): raise B3_HISTORY_YEARS to "
                      "keep it" if year < floor.year else f"{year} has not come yet", 422)
    index = YearIndex(staged)
    try:
        index.build(kind, year)
        last = index.last()
        quotes = int(index.meta("quotes") or 0)
    except SourceError as e:
        index.path.unlink(missing_ok=True)
        raise Refused(e.message, 422) from None
    except BaseException:
        index.path.unlink(missing_ok=True)
        raise
    if last is None or last.year != year:
        index.path.unlink(missing_ok=True)
        raise Refused(f"its last session is {last or 'none'}, not in {year}: not that year's file", 422)
    if folder is not None:
        held_ = YearIndex(folder / yearly_name(year))
        try:
            was = held_.last() if held_.fresh() else None
        except SourceError:
            was = None
        if was is not None and last < was:
            index.path.unlink(missing_ok=True)
            raise Refused(f"older than the {yearly_name(year)} held (to {was}): not imported", 409)
    return Checked(date(year, 1, 1), last, quotes, quotes, f"{quotes:,} cash-market quotes of {year}, to {last}",
                   extras=((index.path, f"COTAHIST_A{year}.db"),))
