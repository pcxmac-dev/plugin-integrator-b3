"""cx-integrators-10: two builds of one yearly index must not share a temporary.

The builds run on one COTAHIST zip made here (nothing fetched). Their index files live in a stand-in
filesystem, and every connection is a stand-in: the first build is held at the moment its temporary is
opened, the second runs through temporary creation and then fails at publication, and only then does the
first publish. The finished index stays readable, and the build that fails removes only its own temporary.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from liminal_libs.errors import SourceError

from plugin_integrator_b3 import client
from plugin_integrator_b3.client import YEARLY, YearIndex

from .test_b3 import cotahist, record


class _Cursor:
    def __init__(self, rows: list[tuple]):
        self._rows = rows

    def fetchall(self) -> list[tuple]:
        return list(self._rows)

    def fetchone(self) -> tuple | None:
        return self._rows[0] if self._rows else None


class _Conn:
    """A connection onto one stand-in index: the statements YearIndex.build and its reads actually send."""

    def __init__(self, db: dict, owner: str | None, read_only: bool = False):
        self.db = db
        self.owner = owner
        self.read_only = read_only

    def executescript(self, _sql: str) -> "_Conn":
        if self.read_only:
            raise sqlite3.OperationalError("read only")
        return self

    def executemany(self, sql: str, rows) -> None:
        if self.read_only:
            raise sqlite3.OperationalError("read only")
        kind = " ".join(sql.split()).lower()
        if "into bars" in kind:
            self.db["bars"].extend(tuple(row) for row in rows)
        elif "into listings" in kind:
            self.db["listings"].extend(tuple(row) for row in rows)
        elif "into meta" in kind:
            for key, value in rows:
                self.db["meta"][key] = value
        else:
            raise AssertionError(sql)

    def execute(self, sql: str, args: tuple = ()) -> _Cursor:
        kind = " ".join(sql.split()).lower()
        if kind.startswith("select value from meta"):
            value = self.db["meta"].get(args[0])
            return _Cursor([] if value is None else [(value,)])
        if kind.startswith("select code, day, bdi"):
            return _Cursor(list(self.db["listings"]))
        if kind.startswith("select day, bdi"):
            code = args[0]
            return _Cursor([row[1:] for row in self.db["listings"] if row[0] == code])
        if kind.startswith("select day, o, h"):
            code, lo, hi = args
            found = [row[1:] for row in self.db["bars"] if row[0] == code and lo <= row[1] <= hi]
            return _Cursor(found)
        raise AssertionError(sql)

    def commit(self) -> None:
        if self.read_only:
            raise sqlite3.OperationalError("read only")
        self.db["committed"] = True
        self.db["writer"] = self.owner

    def close(self) -> None:
        return None


class _Files:
    """Stand-in index files. Paths are remembered by the same URI a read-only open builds, so a published
    index is the one the reader opens."""

    def __init__(self):
        self.dbs: dict[str, dict] = {}
        self.by_uri: dict[str, str] = {}
        self.uri_of: dict[str, str] = {}
        self.events: list[tuple] = []
        self.unlinks: list[tuple[str, str]] = []
        self.temps: dict[str, str] = {}
        self.owned: dict[str, Path] = {}
        self.stack: list[str] = []
        self.b_error: SourceError | None = None

    def key(self, path) -> str:
        text = os.fspath(path)
        if text.startswith("file:"):
            bare = text.split("?", 1)[0]
            known = self.by_uri.get(bare)
            if known is not None:
                return known
            parsed = urlparse(bare)
            text = url2pathname(unquote(parsed.path))
        resolved = Path(text).resolve()
        key = os.path.normcase(str(resolved))
        uri = resolved.as_uri()
        self.by_uri[uri] = key
        self.uri_of[key] = uri
        return key

    def create(self, path, owner: str) -> dict:
        key = self.key(path)
        db = {"bars": [], "listings": [], "meta": {}, "committed": False, "writer": owner}
        self.dbs[key] = db
        self.temps.setdefault(owner, key)
        self.owned.setdefault(owner, Path(path))
        self.events.append((owner, "temp"))
        return db

    def unlink(self, path, owner: str) -> None:
        key = self.key(path)
        self.unlinks.append((owner, key))
        self.dbs.pop(key, None)
        uri = self.uri_of.pop(key, None)
        if uri is not None:
            self.by_uri.pop(uri, None)

    def publish(self, src, dst, owner: str) -> None:
        s, d = self.key(src), self.key(dst)
        self.events.append((owner, "replace"))
        db = self.dbs.get(s)
        if db is None or not db.get("committed"):
            raise OSError("an unfinished index is not published")
        self.dbs.pop(s)
        src_uri = self.uri_of.pop(s, None)
        if src_uri is not None:
            self.by_uri.pop(src_uri, None)
        self.dbs[d] = db
        self.by_uri[Path(dst).resolve().as_uri()] = d
        self.uri_of[d] = Path(dst).resolve().as_uri()


def test_two_index_builds_interleaved_keep_the_finished_one(tmp_path, monkeypatch):
    """Two YearIndex builds of one stale file. Interleaved at temporary creation (the second starts while the
    first's connection is opening) and at publication (the second reaches the publish check and fails; the first
    publishes after that). The failure is the zip no longer matching the copy the second indexed."""
    folder = tmp_path / "b3"
    folder.mkdir()
    zip_path = folder / "COTAHIST_A2026.ZIP"
    zip_path.write_bytes(cotahist([record("PETR4", day="20261030")], "20261030", "COTAHIST_A2026.TXT"))
    index_a, index_b = YearIndex(zip_path), YearIndex(zip_path)
    expected = index_a._stamp()
    files = _Files()
    dest_key = files.key(index_a.path)  # taken before the index exists, as the publication lock sees it
    real_unlink = Path.unlink
    real_replace = os.replace
    real_stamp = YearIndex._stamp
    real_lock = client._publication_lock
    stamp_calls: dict[int, int] = {}

    def stamped(self):
        n = stamp_calls.get(id(self), 0) + 1
        stamp_calls[id(self)] = n
        value = real_stamp(self)
        # the second look is the publication check: this build's zip is no longer the copy it indexed
        if files.stack and files.stack[-1] == "B" and n >= 2:
            return f"{value}:other"
        return value

    def connect(database, *args, **kwargs):
        text = os.fspath(database)
        if text.startswith("file:"):
            key = files.key(text)
            db = files.dbs.get(key)
            if db is None:
                raise sqlite3.OperationalError("unable to open database file")
            return _Conn(db, None, read_only=True)
        owner = files.stack[-1]
        db = files.create(database, owner)
        if owner == "A" and "B" not in files.temps:
            files.stack.append("B")
            try:
                index_b.build(YEARLY, 2026)
            except SourceError as e:
                files.b_error = e
                files.events.append(("B", "fail"))
            finally:
                files.stack.pop()
        return _Conn(db, owner)

    def unlink(self, missing_ok=False):
        owner = files.stack[-1] if files.stack else "?"
        files.unlink(self, owner)
        return real_unlink(self, missing_ok=missing_ok)

    def replace(src, dst):
        files.publish(src, dst, files.stack[-1])
        if os.path.exists(src):
            real_replace(src, dst)

    def publication_lock(dest):
        files.events.append((files.stack[-1], "lock", files.key(dest)))
        return real_lock(dest)

    monkeypatch.setattr(YearIndex, "_stamp", stamped)
    monkeypatch.setattr(sqlite3, "connect", connect)
    monkeypatch.setattr(Path, "unlink", unlink)
    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(client, "_publication_lock", publication_lock)

    files.stack.append("A")
    try:
        index_a.build(YEARLY, 2026)
    finally:
        files.stack.pop()

    steps = [(who, what) for who, what, *rest in files.events if what in ("temp", "fail", "replace")]
    assert steps == [("A", "temp"), ("B", "temp"), ("B", "fail"), ("A", "replace")]
    assert files.b_error is not None and "changed while its index was built" in str(files.b_error)
    assert files.temps["A"] != files.temps["B"]
    b_removed = [path for who, path in files.unlinks if who == "B"]
    assert b_removed == [files.temps["B"]]  # its own temporary, never A's and never the published index
    assert dest_key not in b_removed and files.temps["A"] not in b_removed
    assert [e[2] for e in files.events if e[1] == "lock"] == [dest_key, dest_key]
    published = files.dbs[dest_key]
    assert published["writer"] == "A" and published["committed"] and published["meta"]["stamp"] == expected
    assert index_a.fresh()
    assert index_a.meta("stamp") == expected and index_a.meta("quotes") == "1"
    assert [q.code for q in index_a.listings()] == ["PETR4"]
    assert index_b.meta("quotes") == "1" and [q.code for q in index_b.listings()] == ["PETR4"]
    assert not files.owned["B"].exists()  # the real temporary is gone, not only the stand-in
    assert files.owned["A"] != files.owned["B"] and os.path.isfile(index_a.path)
