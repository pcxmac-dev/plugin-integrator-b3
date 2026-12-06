"""B3's manual downloads (0.4.0, plugin API 2.5): the files it wants and does not hold (wanted_files), a file the person
gave checked as its downloads always were (check), the days held (held_spans) and an import making a symbol due
(held_since); and an import end to end through the library, from a tmp folder standing in for Downloads into a tmp data
folder. Nothing is sent, started or read of the real profile."""
from __future__ import annotations

import io
import os
import socket
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from liminal_libs import downloads
from liminal_libs.sources import manual
from liminal_libs.sources.archive import ET, ms
from liminal_libs.sources.manual import Held, Refused
from liminal_libs.storage import Store

import plugin_integrator_b3 as b3
from plugin_integrator_b3.client import DAILY, YEARLY, B3Source, YearIndex, check, wanted_files

from .test_b3 import DAY, THURSDAY, _source, cotahist, place, record

TODAY = date(2026, 11, 3)  # a Tuesday


@pytest.fixture(autouse=True)
def nothing_sent(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test of B3 sent something")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    import requests

    monkeypatch.setattr(requests.Session, "request", refuse)


def _held(kind, name, first, last=None):
    return Held(kind, name, Path(name), 1, 0.0, first, last or first)


def _fields(name):
    return manual.match(b3.MANUAL, name)[1]


def _staged(tmp_path, name, data) -> Path:
    p = tmp_path / name.replace(".ZIP", ".import-1-ab.part.ZIP")
    p.write_bytes(data)
    return p


# -- the files it wants -----------------------------------------------------------------------------------------------

def test_the_files_it_wants_newest_first():
    sessions = lambda d: d != date(2026, 11, 2)  # noqa: E731 - Finados
    # the year's file held to Oct 29, Oct 30's file held: from Nov 2 on (Finados passed), and the year before
    held = [_held("daily", "COTAHIST_D30102026.ZIP", date(2026, 10, 30))]
    got = wanted_files(None, 2, TODAY, held, date(2026, 10, 29), sessions)
    assert [w.name for w in got] == ["COTAHIST_A2025.ZIP"]  # Nov 2 no session; Nov 3 not out yet: nothing daily
    got = wanted_files(None, 2, date(2026, 11, 5), held, date(2026, 10, 29), sessions)
    assert [w.name for w in got] == ["COTAHIST_D04112026.ZIP", "COTAHIST_D03112026.ZIP", "COTAHIST_A2025.ZIP"]
    assert got[0].url == "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_D04112026.ZIP"
    assert got[0].why == "the session of Wed Nov 4" and got[0].first == got[0].last == date(2026, 11, 4)
    assert got[-1].why == "the history kept (B3_HISTORY_YEARS = 2 reaches back to 2025)"
    # nothing held or stored: more than 20 sessions missing, so the year's file first, then 20 sessions at most
    got = wanted_files(None, 3, TODAY, [], None, lambda d: True)
    assert got[0].name == "COTAHIST_A2026.ZIP" and "sessions of 2026 are not here" in got[0].why
    assert len([w for w in got if w.kind == "daily"]) == 20 and got[1].name == "COTAHIST_D02112026.ZIP"
    assert [w.name for w in got if w.kind == "yearly"][1:] == ["COTAHIST_A2025.ZIP", "COTAHIST_A2024.ZIP"]
    # the days the database stores are not asked again; the years held not either
    got = wanted_files(None, 2, TODAY, [_held("yearly", "COTAHIST_A2025.ZIP", date(2025, 1, 1), date(2025, 12, 31))],
                       date(2026, 10, 30), lambda d: True)
    assert [w.name for w in got] == ["COTAHIST_D02112026.ZIP"]
    # a day the calendar cannot judge says so
    got = wanted_files(None, 1, TODAY, [], date(2026, 10, 30), lambda d: None)
    assert "cannot say whether this was a session" in got[0].why


def test_the_years_file_held_counts_to_its_last_session(tmp_path):
    folder = tmp_path / "b3"
    place(folder, "COTAHIST_A2026.ZIP", cotahist([record("PETR4", day="20261029")], "20261029", "COTAHIST_A2026.TXT"))
    YearIndex(folder / "COTAHIST_A2026.ZIP").build(YEARLY, 2026)
    held = [_held("yearly", "COTAHIST_A2026.ZIP", date(2026, 1, 1), date(2026, 12, 31))]
    got = wanted_files(folder, 1, TODAY, held, None, lambda d: d != date(2026, 11, 2))
    assert [w.name for w in got] == ["COTAHIST_D30102026.ZIP"]


# -- a file's checks --------------------------------------------------------------------------------------------------

def test_a_sessions_file_is_checked_as_its_downloads_were(tmp_path):
    good = _staged(tmp_path, "COTAHIST_D30102026.ZIP", cotahist(DAY))
    got = check(good, DAILY, _fields("COTAHIST_D30102026.ZIP"), None, 2, TODAY)
    assert (got.first, got.last, got.records, got.kept) == (date(2026, 10, 30), date(2026, 10, 30), 6, 6)
    assert got.extras == () and "6 cash-market quotes" in got.words

    def refused(data: bytes, name="COTAHIST_D30102026.ZIP", match=None, years=2, today=TODAY):
        p = _staged(tmp_path, name, data)
        with pytest.raises(Refused, match=match):
            check(p, DAILY, _fields(name), None, years, today)

    refused(b"<html>not a zip</html>", match="not a zip")
    empty = io.BytesIO()
    zipfile.ZipFile(empty, "w").close()
    refused(empty.getvalue(), match="empty zip")
    two = io.BytesIO()
    with zipfile.ZipFile(two, "w") as z:
        z.writestr("A.TXT", "x")
        z.writestr("B.TXT", "y")
    refused(two.getvalue(), match="2 text files")
    pathed = cotahist(DAY, member="QQQQQQQQQQQQQQQQQQQQQQ").replace(b"QQQQQQQQQQQQQQQQQQQQQQ", b"../COTAHIST_D30102.TXT")
    refused(pathed, match="with a path")
    refused(cotahist(DAY, trailer=False), match="cut short")
    refused(cotahist(DAY, count=99), match="counts 99")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("COTAHIST_D30102026.TXT", "<html>a page</html>\r\n")
    refused(buf.getvalue(), match="not a COTAHIST file")
    refused(cotahist(THURSDAY, "20261029", "COTAHIST_D29102026.TXT"), match="a record of 2026-10-29")  # another day
    refused(cotahist(DAY, year="2025"), match="header names")
    refused(cotahist([record("PETR4", day="20230103")], "20230103", "COTAHIST_D03012023.TXT"),
            name="COTAHIST_D03012023.ZIP", match="before the history kept")
    refused(cotahist([record("PETR4", day="20261105")], "20261105", "COTAHIST_D05112026.TXT"),
            name="COTAHIST_D05112026.ZIP", match="has not come yet")
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("COTAHIST_D30102026.TXT", b"\r\n" * (20 << 20))
    refused(bomb.getvalue(), match="zip bomb")


def test_a_years_file_is_checked_and_indexed_beside_the_copy(tmp_path):
    folder = tmp_path / "b3"
    folder.mkdir()
    data = cotahist([record("PETR4", day="20250102", c=3700, avg=3690), record("PETR4", day="20251230", c=3850, avg=3840)],
                    "20260102", "COTAHIST_A2025.TXT")
    p = _staged(folder, "COTAHIST_A2025.ZIP", data)
    got = check(p, YEARLY, _fields("COTAHIST_A2025.ZIP"), folder, 2, TODAY)
    assert (got.first, got.last, got.records) == (date(2025, 1, 1), date(2025, 12, 30), 2)
    side, final = got.extras[0]
    assert side == p.with_suffix(".db") and side.is_file() and final == "COTAHIST_A2025.db"

    def refused(data: bytes, name: str, match: str, status=422):
        q = _staged(folder, name, data)
        with pytest.raises(Refused, match=match) as e:
            check(q, YEARLY, _fields(name), folder, 2, TODAY)
        assert e.value.status == status and not q.with_suffix(".db").exists()

    os.replace(side, folder / "COTAHIST_A2025.db")  # put in place, as the import does
    os.replace(p, folder / "COTAHIST_A2025.ZIP")

    refused(cotahist([record("PETR4", day="20241230")], "20250102", "COTAHIST_A2025.TXT", year="2025"),
            "COTAHIST_A2025.ZIP", "a record of 2024-12-30")
    refused(cotahist([record("PETR4", day="20241230")], "20250102", "COTAHIST_A2024.TXT"), "COTAHIST_A2024.ZIP",
            "outside the history kept")
    refused(cotahist([record("PETR4", day="20271230")], "20280102", "COTAHIST_A2027.TXT"), "COTAHIST_A2027.ZIP",
            "has not come yet")
    # a year's file older than the one held is not imported
    older = cotahist([record("PETR4", day="20250102")], "20250103", "COTAHIST_A2025.TXT")
    refused(older, "COTAHIST_A2025.ZIP", "older than the COTAHIST_A2025.ZIP held", status=409)


def test_a_years_file_naming_more_listings_than_b3_has_is_refused(tmp_path, monkeypatch):
    """What a crafted year's file can make the check hold is bounded: past MAX_CODES distinct listings it is not B3's
    file (review, 0.4.0; a stand-in ceiling of 2 here)."""
    from plugin_integrator_b3 import client

    monkeypatch.setattr(client, "MAX_CODES", 2)
    folder = tmp_path / "b3"
    folder.mkdir()
    three = cotahist([record(c, day="20250102") for c in ("PETR4", "VALE3", "ITUB4")], "20250103", "COTAHIST_A2025.TXT")
    p = _staged(folder, "COTAHIST_A2025.ZIP", three)
    with pytest.raises(Refused, match="names more than 2 listings: not B3's file") as e:
        check(p, YEARLY, _fields("COTAHIST_A2025.ZIP"), folder, 2, TODAY)
    assert e.value.status == 422 and not p.with_suffix(".db").exists()
    # a listing named again is not another: two listings over many days pass
    two = cotahist([record(c, day=d) for c in ("PETR4", "VALE3") for d in ("20250102", "20250103", "20251230")],
                   "20251231", "COTAHIST_A2025.TXT")
    got = check(_staged(folder, "COTAHIST_A2025.ZIP", two), YEARLY, _fields("COTAHIST_A2025.ZIP"), folder, 2, TODAY)
    assert got.records == 6


def test_a_file_whose_data_cannot_be_unpacked_is_refused_in_words(tmp_path):
    """Sound headers, a deflate stream that is not (its first block of the reserved type): zlib.error becomes a
    refusal (422), never the app's 500 (review, 0.4.0)."""
    raw = bytearray(cotahist(DAY))
    raw[30 + len("COTAHIST_D30102026.TXT")] = 0x07  # the local header, its name (no extra field): the stream's first byte
    p = _staged(tmp_path, "COTAHIST_D30102026.ZIP", bytes(raw))
    with pytest.raises(Refused, match="damaged") as e:
        check(p, DAILY, _fields("COTAHIST_D30102026.ZIP"), None, 2, TODAY)
    assert e.value.status == 422


# -- the days held, and an import end to end --------------------------------------------------------------------------

def test_held_spans_and_held_since(tmp_path):
    folder = tmp_path / "b3"
    place(folder, "COTAHIST_A2025.ZIP", cotahist([record("PETR4", day="20251230")], "20260102", "COTAHIST_A2025.TXT"))
    place(folder, "COTAHIST_D29102026.ZIP", cotahist(THURSDAY, "20261029", "COTAHIST_D29102026.TXT"))
    place(folder, "COTAHIST_D30102026.ZIP", cotahist(DAY))
    place(folder, "COTAHIST_D03112026.ZIP", cotahist([record("PETR4", day="20261103")], "20261103",
                                                     "COTAHIST_D03112026.TXT"))
    src = _source(folder, today=date(2026, 11, 4), sessions=lambda d: d not in (date(2026, 11, 2), date(2025, 12, 31)))
    t = lambda d: ms(datetime(d.year, d.month, d.day, tzinfo=ET))  # noqa: E731
    # 2025 to Dec 31: its file made on Jan 2 2026 answers for the whole year (0.4.1: its reach; Jan 1 2026 on not held);
    # the weekend and Finados bridged between Oct 30 and Nov 3
    assert src.held_spans("day") == [(t(date(2025, 1, 1)), t(date(2026, 1, 1))),
                                     (t(date(2026, 10, 29)), t(date(2026, 11, 4)))]
    synced = datetime.now(ET) + timedelta(minutes=5)
    assert not src.held_since(synced) and not src.held_since(None)
    later = time.time() + 600
    os.utime(folder / "daily" / "COTAHIST_D03112026.ZIP", (later, later))
    assert src.held_since(synced)


def test_an_import_from_your_downloads_end_to_end(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    dl = tmp_path / "Downloads"
    dl.mkdir()
    made = cotahist(DAY)  # (once: a zip's entry is dated when it is written, so two makings can differ)
    (dl / "COTAHIST_D30102026 (1).ZIP").write_bytes(made)
    (dl / "COTAHIST_D30102026.ZIP.crdownload").write_bytes(b"x")
    settings = SimpleNamespace(db_path=data / "liminal.db", read_only=False, env={})
    folder = downloads.Folder(downloads.token_of(dl), "Downloads", "windows", dl, True)
    found, said = downloads.find([folder], manual.accepts(b3.MANUAL))
    assert [f.name for f in found] == ["COTAHIST_D30102026 (1).ZIP"] and said["skipped"]["partial"] == 1
    log: list[str] = []
    with Store(data / "liminal.db") as store:
        f = found[0]
        imp = manual.import_found(b3.PLUGIN, settings, store, [folder], folder=f.token, name=f.name, size=f.size,
                                  mtime_ns=f.mtime_ns, log=log.append)
    assert imp.name == "COTAHIST_D30102026.ZIP" and imp.records == 6
    assert (data / "sources" / "b3" / "daily" / "COTAHIST_D30102026.ZIP").read_bytes() == made
    assert (dl / "COTAHIST_D30102026 (1).ZIP").exists()  # yours stays where it is
    assert log == ["b3: COTAHIST_D30102026.ZIP imported (1 KB; 2026-10-30)"] or log[0].startswith(
        "b3: COTAHIST_D30102026.ZIP imported (")
    src = B3Source(b3.ManualClient("b3", "terms"), folder=data / "sources" / "b3", today=TODAY, is_session=lambda d: True)
    assert [b["c"] for b in next(src.bar_pages("PETR4.SA", date(2026, 10, 30), date(2026, 10, 30), "day"))] == [52.71]
