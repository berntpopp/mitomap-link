"""Queries over the derived MITOMAP SQLite snapshot (opened read-only, immutable)."""

from __future__ import annotations

import difflib
import queue
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

from mitomap_link.exceptions import DataUnavailableError, InvalidInputError
from mitomap_link.variant_ids import VariantQuery

StatusCategory = Literal["reported", "confirmed", "conflicting_reports", "unclear"]
RecordType = Literal["disease_mutation", "polymorphism", "any"]
SortBy = Literal["position", "reference_count"]
_ORDER = {
    "position": "position, kind, id",
    "reference_count": "reference_count DESC, position, kind, id",
}
# Alternatives in disease_query: '|', a spaced ' / ' (MITOMAP's own separator) or ' OR '.
_ALTERNATIVES = re.compile(r"\||\s/\s|\sOR\s")
_MAX_ALTERNATIVES = 5
STATUS_PREFIX: dict[str, str] = {
    "reported": "Reported",
    "confirmed": "Cfrm",
    "conflicting_reports": "Conflicting",
    "unclear": "Unclear",
}
_REF_COUNT = "(SELECT COUNT(*) FROM variant_reference vr WHERE vr.variant_id = v.id)"


def status_category(status: str | None) -> str | None:
    """Closed category for MITOMAP's free-form status (None when absent)."""
    if status is None:
        return None
    for category, prefix in STATUS_PREFIX.items():
        if status.startswith(prefix):
            return category
    return "other"


def _gene_tokens(locus: str) -> set[str]:
    """``MT-ATP8/6`` -> {MT-ATP8, MT-ATP6}; ``MT-TS1 precursor`` -> {MT-TS1}."""
    tokens: set[str] = set()
    previous = ""
    for raw in locus.split("/"):
        token = raw.strip().split(" ")[0].upper()
        if not token.startswith("MT-") and previous:
            token = re.sub(r"[0-9]+$" if token.isdigit() else r"[0-9A-Z]+$", token, previous)
        tokens.add(token)
        previous = token
    return tokens


_POOL_SIZE = 4
_CLOSE_WAIT_S = 0.05


class Repository:
    """One open snapshot; every query is parameterized and bounded."""

    def __init__(self, path: Path) -> None:
        """Open ``path`` read-only in a bounded connection pool and index loci."""
        self._path = Path(path)
        self._pool_size = _POOL_SIZE
        self._pool: queue.LifoQueue[sqlite3.Connection] = queue.LifoQueue(maxsize=self._pool_size)
        self._lock = threading.Lock()
        self._created = 0
        self._closed = False
        self._local = threading.local()
        try:
            conn = self._open_conn()
            self._created = 1
            try:
                self.meta: dict[str, str] = dict(conn.execute("SELECT key, value FROM meta"))
                loci = [r[0] for r in conn.execute("SELECT DISTINCT locus FROM variant")]
            except Exception:
                conn.close()
                self._created = 0
                raise
            self._pool.put(conn)
        except sqlite3.Error as exc:
            raise DataUnavailableError("The MITOMAP snapshot cannot be opened.") from exc
        self._locus_index: dict[str, list[str]] = {}
        for locus in loci:
            if locus:
                for token in _gene_tokens(locus):
                    self._locus_index.setdefault(token, []).append(locus)

    def _open_conn(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = None
        try:
            uri = f"{self._path.resolve().as_uri()}?mode=ro&immutable=1"
            conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA temp_store=MEMORY")
            conn.execute("PRAGMA cache_size=-2000")
            conn.execute("PRAGMA mmap_size=67108864")
            return conn
        except sqlite3.Error as exc:  # pragma: no cover
            if conn is not None:
                conn.close()
            raise DataUnavailableError("The local MITOMAP index could not be opened.") from exc

    def _is_closed(self) -> bool:
        return self._closed

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Borrow a pooled read-only connection (re-entrant within the same thread)."""
        active: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if active is not None:
            yield active
            return

        conn: sqlite3.Connection | None = None
        need_create = False
        with self._lock:
            if self._is_closed():
                raise DataUnavailableError("The MITOMAP snapshot repository is closed.")
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                if self._created < self._pool_size:
                    self._created += 1
                    need_create = True

        if conn is None:
            if need_create:
                try:
                    conn = self._open_conn()
                except Exception:
                    with self._lock:
                        self._created -= 1
                    raise
                with self._lock:
                    if self._is_closed():
                        conn.close()
                        raise DataUnavailableError("The MITOMAP snapshot repository is closed.")
            else:
                while True:
                    try:
                        conn = self._pool.get(timeout=_CLOSE_WAIT_S)
                        break
                    except queue.Empty:
                        with self._lock:
                            if self._is_closed():
                                raise DataUnavailableError(
                                    "The MITOMAP snapshot repository is closed."
                                ) from None
                with self._lock:
                    if self._is_closed():
                        conn.close()
                        raise DataUnavailableError("The MITOMAP snapshot repository is closed.")

        self._local.conn = conn
        try:
            yield conn
        finally:
            self._local.conn = None
            with self._lock:
                if self._is_closed():
                    conn.close()
                else:
                    self._pool.put(conn)

    def close(self) -> None:
        """Close all pooled connections; any checked-out connection closes on return."""
        conns: list[sqlite3.Connection] = []
        with self._lock:
            self._closed = True
            while True:
                try:
                    conns.append(self._pool.get_nowait())
                except queue.Empty:
                    break
        for conn in conns:
            conn.close()

    @property
    def loci(self) -> list[str]:
        """Every gene/region token that search_variants(locus=) accepts."""
        return sorted(self._locus_index)

    def counts(self) -> dict[str, int]:
        """Record counts per kind, plus references."""
        with self._connection() as conn:
            out = {
                k: int(n)
                for k, n in conn.execute("SELECT kind, COUNT(*) FROM variant GROUP BY kind")
            }
            out["disease_mutations"] = out.get("mutation_coding_control", 0) + out.get(
                "mutation_rna", 0
            )
            out["references"] = int(conn.execute("SELECT COUNT(*) FROM reference").fetchone()[0])
        return out

    def check_reference(self, query: VariantQuery) -> None:
        """Reject a ref allele that contradicts a rCRS base the snapshot knows."""
        if query.ref is None:
            return
        with self._connection() as conn:
            for offset, base in enumerate(query.ref):
                row = conn.execute(
                    "SELECT base FROM rcrs_base WHERE position = ?", (query.position + offset,)
                ).fetchone()
                if row is not None and row[0] != base:
                    raise InvalidInputError(
                        "The reference allele does not match rCRS (NC_012920.1) at this position.",
                        field="variant",
                        allowed=[row[0]] if len(query.ref) == 1 else None,
                        hint="Check the reference allele; positions are rCRS, not RSRS or hg18.",
                        reason="reference_mismatch",
                    )

    def _references(self, conn: sqlite3.Connection, variant_id: str) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT r.pmid, r.year, r.title, r.journal FROM variant_reference vr "
            "JOIN reference r ON r.id = vr.reference_id WHERE vr.variant_id = ? "
            "ORDER BY r.year, r.id",
            (variant_id,),
        )
        return [dict(row) for row in rows]

    def find(self, query: VariantQuery) -> list[dict[str, Any]]:
        """Every MITOMAP record for this exact allele (mutation and/or polymorphism)."""
        args: tuple[object, ...]
        if query.allele is not None:
            sql, args = "SELECT * FROM variant WHERE allele = ?", (query.allele,)
        else:
            sql = "SELECT * FROM variant WHERE position = ? AND ref = ? AND alt = ?"
            args = (query.position, query.ref, query.alt)
        with self._connection() as conn:
            records = [dict(row) for row in conn.execute(f"{sql} ORDER BY kind, id", args)]
            for record in records:
                record["references"] = self._references(conn, record["id"])
        return records

    def alleles_at(self, position: int) -> list[str]:
        """Distinct MITOMAP alleles (HGVS where known) recorded at one position."""
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT COALESCE(hgvs, allele) FROM variant WHERE position = ? "
                "AND COALESCE(hgvs, allele) IS NOT NULL ORDER BY 1",
                (position,),
            )
            return [row[0] for row in rows]

    def search(
        self,
        *,
        locus: str | None = None,
        disease_query: str | None = None,
        status: str | None = None,
        record_type: str = "disease_mutation",
        position_start: int | None = None,
        position_end: int | None = None,
        limit: int,
        offset: int,
        with_pmids: bool = False,
        sort_by: str = "position",
    ) -> tuple[list[dict[str, Any]], int]:
        """One page of matching records (optionally with PMIDs) and the honest total."""
        where: list[str] = []
        args: list[Any] = []
        if record_type == "disease_mutation":
            where.append("kind != 'polymorphism'")
        elif record_type == "polymorphism":
            where.append("kind = 'polymorphism'")
        if locus is not None:
            token = locus.strip().upper()
            names = self._locus_index.get(token) or self._locus_index.get(f"MT-{token}")
            if names is None:
                raise InvalidInputError(
                    "Unknown MITOMAP locus.",
                    field="locus",
                    hint="Use an MT- gene/region symbol such as MT-TL1 or MT-ATP6.",
                    did_you_mean=_close(locus, self.loci),
                    reason="unknown_locus",
                )
            where.append(f"locus IN ({', '.join('?' * len(names))})")
            args += names
        terms = [t.strip() for t in _ALTERNATIVES.split(disease_query or "") if t.strip()]
        if len(terms) > _MAX_ALTERNATIVES or (not terms and (disease_query or "").strip()):
            raise InvalidInputError(
                "disease_query needs one to five alternatives.",
                field="disease_query",
                hint="Pass at most five terms separated by '|', and split longer lists.",
                reason="disease_alternatives",
            )
        if terms:
            where.append("(" + " OR ".join(["disease LIKE ? ESCAPE '\\'"] * len(terms)) + ")")
            args += [f"%{re.sub(r'([\\%_])', r'\\\1', term)}%" for term in terms]
        if status is not None:
            where.append("status LIKE ?")
            args.append(f"{STATUS_PREFIX[status]}%")
        if position_start is not None:
            where.append("position >= ?")
            args.append(position_start)
        if position_end is not None:
            where.append("position <= ?")
            args.append(position_end)
        clause = f" WHERE {' AND '.join(where)}" if where else ""
        with self._connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM variant v{clause}", args).fetchone()[0]  # noqa: S608
            rows = conn.execute(
                f"SELECT v.*, {_REF_COUNT} AS reference_count FROM variant v{clause} "  # noqa: S608
                f"ORDER BY {_ORDER[sort_by]} LIMIT ? OFFSET ?",
                [*args, limit, offset],
            )
            page = [dict(row) for row in rows]
            if with_pmids:
                for record in page:
                    record["pmids"] = [
                        r["pmid"] for r in self._references(conn, record["id"]) if r["pmid"]
                    ]
        return page, int(total)


def _close(value: str, vocabulary: list[str]) -> list[str]:
    return difflib.get_close_matches(value.strip().upper(), vocabulary, n=3, cutoff=0.6)
