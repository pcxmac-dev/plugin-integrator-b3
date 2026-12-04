"""0.4.1: a day without a B3 session is a gap, never a file to wait for, and the listings come from every file held.

The user, 2026-12-03/04: "If there is no official holiday leave a gap" and "Its okay to have empty space as long as its
congruent with like exchange entities". PETR4.SA, its three yearly files held (2024, 2025, 2026 to Dec 3), was never
fully filled and its page said "1 symbols wait for files not imported yet" with no file wanted: Dec 31 of 2024 and of
2025 (B3 closed) were days B3's calendar could not judge (the library's world_calendar is built from 30 days back), so
the held spans broke there and the collector left them out for good. Now:
  - a year's file answers to its reach (YearIndex.reach: its last session, or the day before the day it was made), and
    a weekday up to it with no record is a gap: asked, no bar, recorded so (the collector's own rule for any feed's
    held span answering nothing), whatever the calendar says of it;
  - B3's calendar judges the older days too (history_calendar: the same exchange_calendars' BVMF over the history);
  - a past year's final copy (imported after the year, made on or after the last weekday the calendar does not call a
    holiday) answers to Dec 31, whatever the calendar says of the days after its last session (the review of 0.4.1);
  - a past year's copy that may not be final, ending before sessions the calendar knows, is wanted again, and this
    year's sessions missing in a hole between the files held are wanted (the review of 0.4.1);
  - the listings are the newest yearly file's with the session files after it over them (one session's file imported
    after the years' no longer shrinks the directory to that session's papers).
Files are built here as B3 writes them, in tmp folders; nothing is sent."""
from __future__ import annotations

from datetime import date, datetime

import pytest

from liminal_libs.errors import NotHeld
from liminal_libs.sources.archive import ET, ms
from liminal_libs.storage import Store

from plugin_integrator_b3 import client
from plugin_integrator_b3.client import YearIndex, b3_session, header_made, made_on, wanted_files, year_reach

from .test_b3 import DAY, _days, _run, _source, cotahist, place, record

DEC31 = date(2025, 12, 31)  # a Wednesday: B3 closed (its last weekday of the year), no record in its files


def t(d: date) -> int:
    return ms(datetime(d.year, d.month, d.day, tzinfo=ET))


def _years(folder, made_2025="20260102"):
    """2025's file to Dec 30 (made on `made_2025`), 2026's to Fri Oct 30 (made that evening), PETR4 in both."""
    place(folder, "COTAHIST_A2025.ZIP", cotahist([record("PETR4", day="20250102", c=3700, avg=3690),
                                                  record("PETR4", day="20251229", c=3800, avg=3790),
                                                  record("PETR4", day="20251230", c=3850, avg=3840)],
                                                 made_2025, "COTAHIST_A2025.TXT", year="2025"))
    place(folder, "COTAHIST_A2026.ZIP", cotahist([record("PETR4", day="20260102", c=3900, avg=3890), record("PETR4")],
                                                 "20261030", "COTAHIST_A2026.TXT"))


def test_a_weekday_with_no_record_in_the_years_file_is_a_gap_and_the_symbol_is_filled(tmp_path):
    """Dec 31 2025 has no record in 2025's file, made on Jan 2 2026: a gap, though the calendar (here) calls every
    weekday a session. The run is asked it, stores nothing for it, records it, and leaves nothing out: the symbol is
    fully filled. Undone (the reach back to the last session), Dec 31 is left out and asking it is NotHeld."""
    folder = tmp_path / "sources" / "b3"
    _years(folder)
    src = _source(folder, today=date(2026, 10, 31), sessions=lambda d: True)
    assert src.held_spans("day") == [(t(date(2025, 1, 1)), t(date(2026, 10, 31)))]  # one run: Dec 31 held, a gap
    index = YearIndex(folder / "COTAHIST_A2025.ZIP")
    assert index.last() == date(2025, 12, 30) and index.made() == date(2026, 1, 2) and index.reach() == DEC31
    assert index.meta("made") == "20260102"  # kept in the index
    assert next(src.bar_pages("PETR4.SA", DEC31, DEC31, "day")) == []  # no bar invented, no NotHeld
    bars = next(src.bar_pages("PETR4.SA", date(2025, 12, 29), date(2026, 1, 2), "day"))
    assert _days(bars) == [date(2025, 12, 29), date(2025, 12, 30), date(2026, 1, 2)]  # the chart shows the gap
    with Store(tmp_path / "liminal.db") as store:
        n, left = _run(src, store, datetime(2026, 10, 31, 12, tzinfo=ET))
        assert n == 5 and left == []  # nothing waits: the collector marks it backfilled
        # recorded as held through Dec 31 (a day with no bar inside what it holds), never open for a later run
        assert store.coverage("PETR4.SA", "day", source="b3", include_none=True)["b3"] == src.held_spans("day")
    assert wanted_files(folder, 2, date(2026, 10, 31), _held_of(folder), date(2026, 10, 30), lambda d: True) == []


def _held_of(folder):
    from liminal_libs.sources import manual

    import plugin_integrator_b3 as b3

    settings = type("S", (), {"db_path": folder.parent.parent / "liminal.db", "env": {}})()
    return manual.held(b3.MANUAL, settings)


def test_the_reach_of_a_years_file():
    """A year's file made on day M holds every session to M - 1 (B3 makes it again at night: the real 2024 and 2025
    files were made at 00:09 and 00:15 on Dec 31, 2024's header saying Dec 31, 2025's Dec 30); never past its year,
    nor today; with no readable made date, its last session."""
    assert year_reach(2025, date(2025, 12, 30), date(2026, 1, 2)) == DEC31
    assert year_reach(2025, date(2025, 12, 30), date(2025, 12, 31)) == date(2025, 12, 30)  # 2024's real header
    assert year_reach(2025, date(2025, 12, 30), date(2025, 12, 30)) == date(2025, 12, 30)  # 2025's
    assert year_reach(2026, date(2026, 12, 3), date(2026, 12, 3)) == date(2026, 12, 3)  # made the session's evening
    assert year_reach(2026, date(2026, 11, 19), date(2026, 11, 23)) == date(2026, 11, 22)  # Nov 20 a holiday
    assert year_reach(2026, date(2026, 10, 29), date(2027, 1, 5), today=date(2026, 10, 30)) == date(2026, 10, 30)
    assert year_reach(2026, date(2026, 10, 29), None) == date(2026, 10, 29) and year_reach(2026, None, None) is None
    assert made_on("00COTAHIST.2025BOVESPA 20251230".ljust(245)) == date(2025, 12, 30)
    assert made_on("00COTAHIST.2025BOVESPA 2025123X") is None and made_on("00COTAHIST.2025BOVESPA 20251399") is None


def test_an_index_built_before_keeps_its_reach_from_the_zips_header(tmp_path):
    """The indexes built by 0.4.0 (the live ones) have no `made`: it is read once from the zip's first record."""
    folder = tmp_path / "b3"
    _years(folder)
    index = YearIndex(folder / "COTAHIST_A2025.ZIP")
    index.build(year=2025)
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(index.path)) as con:
        con.execute("DELETE FROM meta WHERE key = 'made'")
        con.commit()
    again = YearIndex(folder / "COTAHIST_A2025.ZIP")
    assert again.fresh() and again.meta("made") is None and again.made() == date(2026, 1, 2) and again.reach() == DEC31
    assert header_made(folder / "COTAHIST_A2026.ZIP") == date(2026, 10, 30)
    bad = place(tmp_path / "bad", "COTAHIST_A2024.ZIP", b"not a zip")
    assert header_made(bad) is None


def _packed(folder, name, records, generated, member, year, packed, imported):
    """A year's file as B3 packs it: its zip entry dated `packed` (B3 packs it at night), the copy landed here on
    `imported` (its file's change time: an import writes the copy afresh)."""
    import io
    import os
    import zipfile

    raw = cotahist(records, generated, member, year=year)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text = z.read(member)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo(member, date_time=packed), text, zipfile.ZIP_DEFLATED)
    path = place(folder, name, buf.getvalue())
    when = datetime(*imported, tzinfo=ET).timestamp()
    os.utime(path, (when, when))
    return path


B3_2025 = [record("PETR4", day="20250102", c=3700, avg=3690), record("PETR4", day="20251229", c=3800, avg=3790),
           record("PETR4", day="20251230", c=3850, avg=3840)]


def _final_2025(folder, imported, generated="20251230", packed=(2025, 12, 31, 0, 15, 0), records=B3_2025):
    """2025's file in the real final copy's shape (its last session Dec 30, its header Dec 30, packed at 00:15 on
    Dec 31), and 2026's to Fri Oct 30, imported on Oct 30 2026."""
    _packed(folder, "COTAHIST_A2025.ZIP", records, generated, "COTAHIST_A2025.TXT", "2025", packed, imported)
    _packed(folder, "COTAHIST_A2026.ZIP", [record("PETR4", day="20260102", c=3900, avg=3890), record("PETR4")],
            "20261030", "COTAHIST_A2026.TXT", "2026", (2026, 10, 30, 21, 0, 0), (2026, 10, 30, 22))


def test_the_final_copy_of_a_year_over_answers_to_dec_31_whatever_the_calendar_says(tmp_path):
    """The review of 0.4.1: B3 packs a year's final file the night after its last session, so its header's date is that
    session's or the day after (2025's says Dec 30, 2024's Dec 31) and the day before it never reaches past the last
    session. A closure B3's calendar does not know on the year's last weekday then waited for good, and the year's file
    was wanted again with no end. Now a past year's copy imported after the year, made on or after the last weekday the
    calendar does not call a holiday, is final: every weekday to Dec 31 with no record is a gap. Here the calendar
    calls Dec 31 a session (a closure it does not know): Dec 31 is asked, no bar, nothing left out, nothing wanted.
    Undone (the reach the header's alone), Dec 31 waits and COTAHIST_A2025.ZIP is wanted on every run."""
    folder = tmp_path / "sources" / "b3"
    _final_2025(folder, imported=(2026, 1, 5, 12))
    index = YearIndex(folder / "COTAHIST_A2025.ZIP")
    src = _source(folder, today=date(2026, 10, 31), sessions=lambda d: True)
    assert src.held_spans("day") == [(t(date(2025, 1, 1)), t(date(2026, 10, 31)))]  # one run: Dec 31 a gap
    assert index.made() == date(2025, 12, 30) and index.meta("packed") == "20251231"
    assert index.imported() == date(2026, 1, 5) and index.final(date(2026, 10, 31), lambda d: True)
    assert index.reach(date(2026, 10, 31), lambda d: True) == DEC31
    assert next(src.bar_pages("PETR4.SA", DEC31, DEC31, "day")) == []  # no bar invented, no NotHeld
    with Store(tmp_path / "liminal.db") as store:
        n, left = _run(src, store, datetime(2026, 10, 31, 12, tzinfo=ET))
        assert n == 5 and left == []
        assert store.coverage("PETR4.SA", "day", source="b3", include_none=True)["b3"] == src.held_spans("day")
    assert wanted_files(folder, 2, date(2026, 10, 31), _held_of(folder), None, lambda d: True) == []
    # the real 2024 shape (header Dec 31, packed 00:09 Dec 31, last Dec 30) and 2025's, imported on 2026-12-03 (the
    # live copies), a calendar calling Dec 31 a session: final
    for made in ([date(2024, 12, 31), date(2024, 12, 31)], [date(2024, 12, 30), date(2024, 12, 31)]):
        assert client.year_final(2024, date(2024, 12, 30), made, date(2026, 12, 3), date(2026, 12, 4), lambda d: True)
    # no made day readable: never final while the calendar calls a day after the last a session
    assert not client.year_final(2024, date(2024, 12, 30), [None, None], date(2026, 12, 3), date(2026, 12, 4),
                                 lambda d: True)
    # nothing after the last session the calendar does not call a holiday: final, made days or not
    assert client.year_final(2024, date(2024, 12, 30), [None, None], date(2026, 12, 3), date(2026, 12, 4),
                             lambda d: d != date(2024, 12, 31))


def test_a_copy_that_may_not_be_final_waits_and_is_wanted_again(tmp_path):
    """A copy imported before its year was over, or made before the year's last sessions (downloaded in December,
    imported in January), may miss sessions: a day the calendar calls a session after it waits, and the year's file is
    wanted again, the days named; a day the calendar calls a holiday is bridged. A copy imported after the year and made
    after its last sessions is final (above), so a file B3 renews no more is never wanted again."""
    folder = tmp_path / "sources" / "b3"
    _final_2025(folder, imported=(2025, 12, 31, 18))  # imported on Dec 31, before the year was over
    copy = YearIndex(folder / "COTAHIST_A2025.ZIP")
    copy.build(year=2025)
    assert copy.imported() == date(2025, 12, 31) and not copy.final(date(2026, 10, 31), lambda d: True)
    closed = _source(folder, today=date(2026, 10, 31), sessions=lambda d: d != DEC31)
    assert closed.held_spans("day") == [(t(date(2025, 1, 1)), t(date(2026, 10, 31)))]
    open_ = _source(folder, today=date(2026, 10, 31), sessions=lambda d: True)
    assert open_.held_spans("day") == [(t(date(2025, 1, 1)), t(DEC31)), (t(date(2026, 1, 1)), t(date(2026, 10, 31)))]
    with pytest.raises(NotHeld, match="COTAHIST_D31122025.ZIP"):
        next(open_.bar_pages("PETR4.SA", DEC31, DEC31, "day"))
    got = wanted_files(folder, 2, date(2026, 10, 31), _held_of(folder), date(2026, 10, 30), lambda d: True)
    assert [(w.name, w.first, w.last) for w in got] == [("COTAHIST_A2025.ZIP", DEC31, DEC31)]
    assert got[0].why.startswith("the copy held ends 2025-12-30: 1 sessions of 2025 after it are not here")
    assert wanted_files(folder, 2, date(2026, 10, 31), _held_of(folder), date(2026, 10, 30), lambda d: d != DEC31) == []
    # a copy made on Dec 20 (to Dec 19), imported in January: Dec 22 to 30 the calendar calls sessions
    stale = tmp_path / "stale" / "b3"
    _final_2025(stale, imported=(2026, 1, 5, 12), generated="20251220", packed=(2025, 12, 20, 0, 10, 0),
                records=B3_2025[:1] + [record("PETR4", day="20251219", c=3800, avg=3790)])
    sessions = lambda d: d != DEC31 and d not in (date(2025, 12, 24), date(2025, 12, 25))  # noqa: E731
    copy = YearIndex(stale / "COTAHIST_A2025.ZIP")
    copy.build(year=2025)
    assert copy.made() == date(2025, 12, 20) and not copy.final(date(2026, 10, 31), sessions)
    got = wanted_files(stale, 2, date(2026, 10, 31), _held_of(stale), date(2026, 10, 30), sessions)
    assert [(w.name, w.first, w.last) for w in got] == [("COTAHIST_A2025.ZIP", date(2025, 12, 22),
                                                         date(2025, 12, 30))]
    with pytest.raises(NotHeld):
        next(_source(stale, today=date(2026, 10, 31), sessions=sessions).bar_pages("PETR4.SA", date(2025, 12, 22),
                                                                                    date(2025, 12, 22), "day"))
    # a daily file held for the day answers it
    place(folder, "COTAHIST_D31122025.ZIP", cotahist([record("PETR4", day="20251231")], "20251231",
                                                     "COTAHIST_D31122025.TXT"))
    assert wanted_files(folder, 2, date(2026, 10, 31), _held_of(folder), date(2026, 10, 30), lambda d: True) == []


def test_a_session_missing_between_the_files_held_is_wanted(tmp_path):
    """The review of 0.4.1: this year's sessions were wanted only after the newest day held or stored, so a session
    missing between two session files held was never listed while the symbol waited for it. Now a hole between the
    files held is wanted, whatever the database stores; a day the calendar calls a holiday is not. Undone: nothing
    daily is wanted."""
    from types import SimpleNamespace as NS

    def daily(d):
        return NS(kind="daily", name=client.daily_name(d), first=d, last=d)

    held = [daily(date(2026, 11, 2)), daily(date(2026, 11, 4))]
    for stored in (None, date(2026, 11, 4)):
        got = wanted_files(None, 2, date(2026, 11, 5), held, stored, lambda d: True)
        assert [w.name for w in got if w.kind == "daily"][:1] == ["COTAHIST_D03112026.ZIP"]
    got = wanted_files(None, 2, date(2026, 11, 5), held, date(2026, 11, 4), lambda d: d != date(2026, 11, 3))
    assert [w.name for w in got] == ["COTAHIST_A2025.ZIP"]
    # the year's file held to Oct 29, Nov 3's file held: Oct 30 and Nov 2 are holes (stored through Nov 3 or not)
    folder = tmp_path / "sources" / "b3"
    place(folder, "COTAHIST_A2026.ZIP", cotahist([record("PETR4", day="20261029")], "20261029", "COTAHIST_A2026.TXT"))
    YearIndex(folder / "COTAHIST_A2026.ZIP").build(year=2026)
    place(folder, "COTAHIST_D03112026.ZIP", cotahist([record("PETR4", day="20261103")], "20261103",
                                                     "COTAHIST_D03112026.TXT"))
    got = wanted_files(folder, 1, date(2026, 11, 4), _held_of(folder), date(2026, 11, 3), lambda d: True)
    assert [w.name for w in got] == ["COTAHIST_D02112026.ZIP", "COTAHIST_D30102026.ZIP"]
    # the hole is what the source leaves out: asked, it waits for that very file
    with pytest.raises(NotHeld, match="COTAHIST_D02112026.ZIP"):
        next(_source(folder, years=1, today=date(2026, 11, 4), sessions=lambda d: True).bar_pages(
            "PETR4.SA", date(2026, 11, 2), date(2026, 11, 2), "day"))


def test_b3s_calendar_judges_the_history_too(monkeypatch):
    """The library's world_calendar is built from 30 days back: an older day is judged by the same calendar over the
    history (exchange_calendars' BVMF). Its Dec 31 of 2024 and 2025 are no sessions, Dec 30 are. Undone: None."""
    pytest.importorskip("exchange_calendars")
    from liminal_libs import sessions

    class Recent:  # what world_calendar gives on 2026-12-04: from 30 days back
        first_session, last_session = datetime(2026, 11, 4), datetime(2028, 1, 7)

        def is_session(self, day):
            return day != "2026-11-20"

    monkeypatch.setattr(sessions, "world_calendar", lambda name: Recent())
    assert b3_session(date(2026, 11, 20)) is False and b3_session(date(2026, 11, 19)) is True  # the window's
    assert b3_session(date(2025, 12, 31)) is False and b3_session(date(2024, 12, 31)) is False  # the history's
    assert b3_session(date(2025, 12, 30)) is True and b3_session(date(2024, 12, 24)) is False
    assert b3_session(date(2025, 11, 20)) is False and b3_session(date(2025, 11, 21)) is True  # Consciência Negra
    monkeypatch.setattr(client, "history_calendar", lambda: (_ for _ in ()).throw(ImportError("no calendar")))
    assert b3_session(date(2025, 12, 31)) is None  # no calendar of the history here: cannot say


def test_the_listings_are_the_newest_years_with_the_session_files_after_it(tmp_path):
    """The years' files imported, then one session's file: the directory keeps every listing of the year (VALE3 and
    OIBR3 did not trade that session) and adds the session's new ones (BOVA11), each named by its newest record.
    Undone (the last five session files alone), the listings shrink to that session's."""
    folder = tmp_path / "b3"
    place(folder, "COTAHIST_A2026.ZIP", cotahist([
        record("PETR4", day="20261029", name="PETROBRAS", especi="PN      N1", c=5200, avg=5190),
        record("VALE3", day="20261029", name="VALE", especi="ON      NM", c=6000, avg=5990, isin="BRVALEACNOR0"),
        record("OIBR3", day="20260612", name="OI", especi="ON      NM", c=100, avg=100, isin="BROIBRACNOR1")],
        "20261029", "COTAHIST_A2026.TXT"))
    YearIndex(folder / "COTAHIST_A2026.ZIP").build(year=2026)
    place(folder, "COTAHIST_D29102026.ZIP", cotahist([record("KLBN11", day="20261029", name="KLABIN S/A",
                                                             especi="UNT     N2", isin="BRKLBNCDAM18")],
                                                     "20261029", "COTAHIST_D29102026.TXT"))  # not after the year's
    place(folder, "COTAHIST_D30102026.ZIP", cotahist([r for r in DAY if r[12:24].strip() in ("PETR4", "BOVA11")]))
    src = _source(folder, today=date(2026, 11, 3))
    rows = {r["ticker"]: r for r in src.listings("BVMF")}
    assert sorted(rows) == ["BOVA11.SA", "OIBR3.SA", "PETR4.SA", "VALE3.SA"]
    assert rows["PETR4.SA"]["name"] == "PETROBRAS PN N2" and rows["VALE3.SA"]["name"] == "VALE ON NM"
    assert src.instrument("PETR4.SA").details["date"] == "2026-10-30" and src.instrument("VALE3.SA").details["date"] \
        == "2026-10-29"
    # no year's file held: the newest five session files, as before
    days = tmp_path / "days"
    for i, d in enumerate(("20261026", "20261027", "20261028", "20261029", "20261030", "20261103")):
        place(days, f"COTAHIST_D{d[6:]}{d[4:6]}{d[:4]}.ZIP", cotahist([record(f"AAAA{i}", day=d)], d,
                                                                      f"COTAHIST_D{d[6:]}{d[4:6]}{d[:4]}.TXT"))
    assert sorted(r["ticker"] for r in _source(days, today=date(2026, 11, 4)).listings("BVMF")) == [
        "AAAA1.SA", "AAAA2.SA", "AAAA3.SA", "AAAA4.SA", "AAAA5.SA"]
