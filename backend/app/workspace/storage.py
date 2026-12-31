"""One short-lived connection and one explicit transaction per repository operation."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from app.ingestion.documents import MAX_COLLECTION_CHARS, MAX_DOCUMENTS, text_revision
from app.retrieval.evidence import MAX_RECORDS

from .contracts import (
    MAX_HISTORY,
    Detail,
    Documents,
    History,
    HistoryEntry,
    Mutation,
    PageContent,
    Removed,
    SearchRequest,
)
from .errors import Failure, missing, unavailable
from .sources import Metadata, Saved, incompatible

APPLICATION_ID = 0x56534545
# Version 1 stores sources. Version 2 adds independent, opt-in history.
MIGRATIONS = (
    (
        "PRAGMA application_id = 0x56534545",
        """CREATE TABLE collection (singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            revision INTEGER NOT NULL CHECK(revision>=0))""",
        "INSERT INTO collection VALUES(1,0)",
        """CREATE TABLE documents (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
            version INTEGER NOT NULL CHECK(version>0),
            characters INTEGER NOT NULL CHECK(characters>0),
            occurrences INTEGER NOT NULL CHECK(occurrences>0), metadata TEXT NOT NULL)""",
        """CREATE TABLE pages (
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            number INTEGER NOT NULL CHECK(number>0), text TEXT NOT NULL,
            PRIMARY KEY(document_id, number))""",
        "PRAGMA user_version = 1",
    ),
    (
        """CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            collection_revision INTEGER NOT NULL, request TEXT NOT NULL, counts TEXT NOT NULL)""",
        "PRAGMA user_version = 2",
    ),
)


def _revision(db: sqlite3.Connection) -> int:
    row = db.execute("SELECT revision FROM collection WHERE singleton=1").fetchone()
    if row is None:
        raise unavailable()
    return row[0]


def _totals(db: sqlite3.Connection) -> tuple[int, int, int]:
    return tuple(
        db.execute(
            "SELECT count(*),coalesce(sum(characters),0),coalesce(sum(occurrences),0) "
            "FROM documents"
        ).fetchone()
    )


def _metadata(row: sqlite3.Row | None) -> Metadata:
    if row is None:
        raise missing()
    meta = Metadata.model_validate_json(row["metadata"])
    summary = meta.summary
    if any(
        row[key] != getattr(summary, key) for key in ("id", "version", "characters", "occurrences")
    ):
        raise incompatible()
    return meta


def _get(db, uid):
    return _metadata(db.execute("SELECT * FROM documents WHERE id=?", (uid,)).fetchone())


def _check_version(db, uid, expected):
    if _get(db, uid).summary.version != expected:
        raise Failure(412, "STALE_VERSION", "Read the current document before editing it.")


class Database:
    def __init__(self, path: Path):
        self.path = path.resolve()

    @contextmanager
    def transaction(self, *, write=False, initialize=False) -> Iterator[sqlite3.Connection]:
        db = None
        try:
            if initialize:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if self.path.exists() and self.path.stat().st_size == 0:
                    raise unavailable()
            # Never recreate a database that went missing under a running service.
            mode = "rwc" if initialize else "rw"
            db = sqlite3.connect(
                f"{self.path.as_uri()}?mode={mode}", uri=True, timeout=0.25, isolation_level=None
            )
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            app_id = db.execute("PRAGMA application_id").fetchone()[0]
            if initialize and version == app_id == 0:
                if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                    raise unavailable("SCHEMA_UNSUPPORTED")
            elif app_id != APPLICATION_ID or not 1 <= version <= len(MIGRATIONS):
                raise unavailable("SCHEMA_UNSUPPORTED")
            if initialize:
                for migration in MIGRATIONS[version:]:
                    for statement in migration:
                        db.execute(statement)
                if (
                    db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                    or db.execute("PRAGMA foreign_key_check").fetchone()
                ):
                    raise unavailable()
            elif version != len(MIGRATIONS):
                raise unavailable("SCHEMA_UNSUPPORTED")
            yield db
            db.commit()
        except sqlite3.Error as exc:
            if getattr(exc, "sqlite_errorcode", 0) & 255 in (
                sqlite3.SQLITE_BUSY,
                sqlite3.SQLITE_LOCKED,
            ):
                raise unavailable("STORAGE_BUSY") from None
            raise unavailable() from None
        except (OSError, ValidationError, json.JSONDecodeError):
            raise unavailable() from None
        finally:
            if db is not None:
                try:
                    if db.in_transaction:
                        db.rollback()
                finally:
                    db.close()

    def initialize(self):
        with self.transaction(write=True, initialize=True) as db:
            _revision(db)
            _totals(db)
            db.execute("SELECT document_id, number, text FROM pages LIMIT 0")
            db.execute(
                "SELECT id, created_at, collection_revision, request, counts FROM history LIMIT 0"
            )

    def counts(self) -> dict:
        with self.transaction() as db:
            n, chars, rows = _totals(db)
            return dict(
                collection_revision=_revision(db),
                documents=n,
                characters=chars,
                occurrences=rows,
                history=db.execute("SELECT count(*) FROM history").fetchone()[0],
            )

    def revision(self) -> int:
        with self.transaction() as db:
            return _revision(db)

    def sources(self) -> tuple[int, list[Saved]]:
        with self.transaction() as db:
            items = []
            for row in db.execute("SELECT * FROM documents ORDER BY seq"):
                meta = _metadata(row)
                pages = db.execute(
                    "SELECT number,text FROM pages WHERE document_id=? ORDER BY number",
                    (meta.summary.id,),
                ).fetchall()
                if [p[0] for p in pages] != list(range(1, meta.summary.page_count + 1)):
                    raise incompatible()
                items.append(Saved(meta, tuple(p[1] for p in pages)))
            return _revision(db), items

    def save(self, saved: Saved, expected: int | None) -> Mutation:
        doc = saved.meta.summary
        with self.transaction(write=True) as db:
            n, chars, rows = _totals(db)
            if expected is not None:
                _check_version(db, doc.id, expected)
                old = _get(db, doc.id).summary
                n, chars, rows = n - 1, chars - old.characters, rows - old.occurrences
            if doc.version != (expected or 0) + 1:
                raise incompatible()
            if (
                n >= MAX_DOCUMENTS
                or chars + doc.characters > MAX_COLLECTION_CHARS
                or rows + doc.occurrences > MAX_RECORDS
            ):
                raise Failure(
                    409, "QUOTA_EXCEEDED", "This change would exceed the workspace limits."
                )
            values = (
                doc.version,
                doc.characters,
                doc.occurrences,
                saved.meta.model_dump_json(exclude_computed_fields=True),
                doc.id,
            )
            if expected is None:
                db.execute(
                    """INSERT INTO documents(version,characters,occurrences,metadata,id)
                              VALUES(?,?,?,?,?)""",
                    values,
                )
            else:
                db.execute(
                    """UPDATE documents SET version=?, characters=?, occurrences=?,
                              metadata=? WHERE id=?""",
                    values,
                )
                db.execute("DELETE FROM pages WHERE document_id=?", (doc.id,))
            db.executemany(
                "INSERT INTO pages(document_id,number,text) VALUES(?,?,?)",
                ((doc.id, i, text) for i, text in enumerate(saved.texts, 1)),
            )
            db.execute("UPDATE collection SET revision=revision+1")
            return Mutation(id=doc.id, version=doc.version, collection_revision=_revision(db))

    def delete(self, uid: str, expected: int) -> Mutation:
        with self.transaction(write=True) as db:
            _check_version(db, uid, expected)
            db.execute("DELETE FROM documents WHERE id=?", (uid,))
            db.execute("UPDATE collection SET revision=revision+1")
            return Mutation(
                id=uid, version=expected, collection_revision=_revision(db), deleted=True
            )

    def documents(self, limit: int, offset: int) -> Documents:
        with self.transaction() as db:
            rows = db.execute(
                "SELECT * FROM documents ORDER BY seq LIMIT ? OFFSET ?", (limit, offset)
            )
            return Documents(
                collection_revision=_revision(db),
                total=_totals(db)[0],
                items=[_metadata(row).summary for row in rows],
            )

    def detail(self, uid: str) -> Detail:
        with self.transaction() as db:
            meta = _get(db, uid)
            return Detail(
                **dict(meta.summary),
                collection_revision=_revision(db),
                config=meta.config,
                pages=meta.pages,
                warnings=meta.warnings,
            )

    def page(self, uid: str, number: int, version: int | None) -> PageContent:
        with self.transaction() as db:
            meta = _get(db, uid)
            doc = meta.summary
            if version is not None and doc.version != version:
                raise Failure(409, "STALE_CITATION", "This citation is out of date. Search again.")
            if not 1 <= number <= len(meta.pages):
                raise missing()
            p = meta.pages[number - 1]
            row = db.execute(
                "SELECT text FROM pages WHERE document_id=? AND number=?", (uid, number)
            ).fetchone()
            if row is None or p.number != number or text_revision(row[0]) != p.page_text_revision:
                raise incompatible()
            return PageContent(
                **dict(p),
                document_id=uid,
                version=doc.version,
                file_revision=doc.file_revision,
                text=row[0],
            )

    def remember(self, request: SearchRequest, revision: int, counts: dict) -> int:
        with self.transaction(write=True) as db:
            if _revision(db) != revision:
                raise unavailable("REVISION_CHANGED")
            entry = db.execute(
                """INSERT INTO history(created_at,collection_revision,request,counts)
                                  VALUES(?,?,?,?)""",
                (
                    datetime.now(UTC).isoformat(),
                    revision,
                    request.model_copy(update={"save_history": False}).model_dump_json(),
                    json.dumps(counts),
                ),
            )
            db.execute(
                "DELETE FROM history WHERE id IN "
                "(SELECT id FROM history ORDER BY id DESC LIMIT -1 OFFSET ?)",
                (MAX_HISTORY,),
            )
            return entry.lastrowid

    def history(self, limit: int, offset: int) -> History:
        with self.transaction() as db:
            rows = db.execute(
                "SELECT * FROM history ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
            )
            return History(
                total=db.execute("SELECT count(*) FROM history").fetchone()[0],
                items=[
                    HistoryEntry(
                        id=r["id"],
                        created_at=r["created_at"],
                        collection_revision=r["collection_revision"],
                        request=SearchRequest.model_validate_json(r["request"]),
                        returned=json.loads(r["counts"]),
                    )
                    for r in rows
                ],
            )

    def forget(self, key: int | None) -> Removed:
        with self.transaction(write=True) as db:
            if key is None:
                return Removed(removed=db.execute("DELETE FROM history").rowcount)
            if not db.execute("DELETE FROM history WHERE id=?", (key,)).rowcount:
                raise missing()
            return Removed(removed=1)
