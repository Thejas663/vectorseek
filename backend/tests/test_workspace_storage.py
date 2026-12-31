"""Repository guarantees without ML packages, model assets or sockets."""

import sqlite3
from contextlib import closing

import pytest

from app.ingestion import ProcessingConfig
from app.ingestion.files import FileLimits, SourceFile
from app.retrieval.evidence import Budget, Tokens, prepare
from app.workspace import storage
from app.workspace.contracts import Note, SearchRequest
from app.workspace.errors import Failure
from app.workspace.sources import candidate, restore
from app.workspace.storage import MIGRATIONS, Database
from examples.file_samples import coaching_pdf

# Short text only. Actual token boundaries are tested in the offline search suite.
BUDGET = Budget(lambda s: Tokens(3, ((0, len(s)),)), 256)


def row(uid="a", version=1, text="call", title="Run"):
    note = Note(title=title, text=text)
    return candidate(uid, version, note, note.config, FileLimits(), BUDGET)


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "a #1" / "notes.sqlite3")
    db.initialize()
    return db


def test_migrate_nonempty_v1_then_reopen(tmp_path):
    path = tmp_path / "notes.db"
    original = row(text="Élan 🏏\r\n Run.")
    doc = original.meta.summary
    with closing(sqlite3.connect(path, isolation_level=None)) as con:
        for statement in MIGRATIONS[0]:
            con.execute(statement)
        con.execute(
            "INSERT INTO documents VALUES(1,?,1,?,1,?)",
            (doc.id, doc.characters, original.meta.model_dump_json(exclude_computed_fields=True)),
        )
        con.execute("INSERT INTO pages VALUES('a',1,?)", original.texts)
        con.execute("UPDATE collection SET revision=1")
    for _ in range(2):
        store = Database(path)
        store.initialize()
        assert store.sources() == (1, [original])
        assert store.history(10, 0).total == 0
        with store.transaction() as con:
            assert con.execute("PRAGMA user_version").fetchone()[0] == 2
            assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert con.execute("PRAGMA busy_timeout").fetchone()[0] == 250
        with pytest.raises(sqlite3.ProgrammingError):
            con.execute("SELECT 1")


@pytest.mark.parametrize("data", [b"", b"invalid SQLite data"])
def test_refuse_damaged_file(tmp_path, data):
    path = tmp_path / "private.db"
    path.write_bytes(data)
    with pytest.raises(Failure) as exc:
        Database(path).initialize()
    assert exc.value.code == "STORAGE_UNAVAILABLE" and path.read_bytes() == data


def test_foreign_and_future_schema(db, tmp_path):
    other = tmp_path / "unrelated.db"
    with closing(sqlite3.connect(other)) as con:
        con.execute("CREATE TABLE unrelated(data TEXT)")
    db.save(row(), None)
    with db.transaction(write=True) as con:
        con.execute("PRAGMA user_version=77")
    for path in (db.path, other):
        before = path.read_bytes()
        with pytest.raises(Failure) as exc:
            Database(path).initialize()
        assert exc.value.code == "SCHEMA_UNSUPPORTED" and path.read_bytes() == before


def test_missing_database_never_created_by_read_or_mutation(db):
    db.path.rename(db.path.with_suffix(".backup"))
    for op in (db.counts, lambda: db.save(row(), None)):
        with pytest.raises(Failure):
            op()
        assert not db.path.exists()


def test_pdf_cascade_and_page_identity(db):
    data = coaching_pdf()
    config = ProcessingConfig(max_chunk_chars=64, overlap_chars=5)
    saved = candidate(
        "a", 1, SourceFile(filename="run.pdf", data=data), config, FileLimits(), BUDGET
    )
    db.save(saved, None)
    revived = db.sources()[1][0]
    assert saved == revived
    assert prepare(restore(revived), BUDGET) == prepare(restore(saved), BUDGET)
    assert db.detail("a").pages[1].occurrences == 0
    assert db.page("a", 2, 1).text == ""
    assert data not in db.path.read_bytes()
    db.delete("a", 1)
    with db.transaction() as con:
        assert not con.execute("SELECT * FROM pages").fetchall()


def test_corrupt_page_fails_closed(db):
    db.save(row(), None)
    with db.transaction(write=True) as con:
        con.execute("UPDATE pages SET text='fake'")
    for op in (lambda: db.page("a", 1, None), lambda: restore(db.sources()[1][0])):
        with pytest.raises(Failure) as exc:
            op()
        assert exc.value.code == "SOURCE_MISMATCH"


@pytest.mark.parametrize(
    ("name", "limit"), [("MAX_DOCUMENTS", 2), ("MAX_COLLECTION_CHARS", 8), ("MAX_RECORDS", 2)]
)
def test_quota_counts_replacement_once(monkeypatch, db, name, limit):
    monkeypatch.setattr(storage, name, limit)
    db.save(row("b"), None)
    db.save(row("a"), None)
    assert db.save(row("b", 2, title="New"), 1).collection_revision == 3
    assert [d.id for d in db.documents(2, 0).items] == ["b", "a"]
    before = db.sources()
    with pytest.raises(Failure) as exc:
        db.save(row("c"), None)
    assert exc.value.code == "QUOTA_EXCEEDED" and db.sources() == before
    if name == "MAX_COLLECTION_CHARS":
        with pytest.raises(Failure):
            db.save(row("a", 2, text="longer"), 1)
        assert db.sources() == before


def test_rollback_including_deleted_pages_and_revision(db):
    db.save(row(), None)
    with db.transaction(write=True) as con:
        con.execute("""CREATE TRIGGER stop BEFORE UPDATE ON collection
            BEGIN SELECT RAISE(ABORT,'private'); END""")
    for op in (lambda: db.save(row(version=2, text="new"), 1), lambda: db.delete("a", 1)):
        with pytest.raises(Failure) as exc:
            op()
        assert "private" not in str(exc.value)
        assert db.sources() == (1, [row()])


def test_history_revision_guard_bounded_and_independent(db):
    db.save(row(), None)
    request = SearchRequest(query="bowling", save_history=True)
    for _ in range(52):
        db.remember(request, 1, {"semantic": 1})
    db.delete("a", 1)
    with pytest.raises(Failure) as exc:
        db.remember(request, 1, {"semantic": 1})
    assert exc.value.code == "REVISION_CHANGED"
    page = db.history(2, 1)
    assert [e.id for e in page.items] == [51, 50] and page.total == 50
    assert all(e.collection_revision == 1 and not e.request.save_history for e in page.items)
    assert not {"excerpt", "text", "vector", "document_id"} & page.items[0].model_dump().keys()
    assert db.forget(50).removed == 1 and db.forget(None).removed == 49
    assert db.revision() == 2
