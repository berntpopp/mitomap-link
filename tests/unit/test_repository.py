"""SQLite repository queries over the fixture-built snapshot."""

from __future__ import annotations

import pytest

from mitomap_link.exceptions import InvalidInputError
from mitomap_link.store.repository import Repository, _gene_tokens
from mitomap_link.variant_ids import parse_variant


def test_get_returns_every_matching_record_with_references(repo: Repository) -> None:
    records = repo.find(parse_variant("m.11778G>A"))
    kinds = {r["kind"] for r in records}
    assert "mutation_coding_control" in kinds
    mutation = next(r for r in records if r["kind"] == "mutation_coding_control")
    assert mutation["status"] == "Cfrm [P]"
    assert mutation["references"]


def test_indel_matches_exact_mitomap_allele(repo: Repository) -> None:
    [record] = repo.find(parse_variant("m.5133_5134del"))
    assert record["allele"] == "m.5133_5134del"


def test_absent_variant_is_empty(repo: Repository) -> None:
    assert repo.find(parse_variant("m.16000A>G")) == []


def test_reference_allele_mismatch_is_rejected(repo: Repository) -> None:
    with pytest.raises(InvalidInputError) as info:
        repo.check_reference(parse_variant("m.3243G>A"))
    assert info.value.allowed == ["A"]
    repo.check_reference(parse_variant("m.3243A>G"))  # matching: no error
    repo.check_reference(parse_variant("m.1A>G"))  # unknown position: cannot check, no error


def test_alleles_at_position(repo: Repository) -> None:
    assert "m.3243A>G" in repo.alleles_at(3243)


def test_search_by_locus_is_paged_with_honest_total(repo: Repository) -> None:
    rows, total = repo.search(locus="MT-ATP6", limit=1, offset=0)
    assert total >= 2 and len(rows) == 1
    rows2, total2 = repo.search(locus="mt-atp6", limit=5, offset=0)
    assert total2 == total and len(rows2) == total


def test_search_unknown_locus_is_rejected(repo: Repository) -> None:
    with pytest.raises(InvalidInputError) as info:
        repo.search(locus="MT-NOPE", limit=5, offset=0)
    assert info.value.field == "locus"


def test_search_by_disease_text_and_status(repo: Repository) -> None:
    rows, total = repo.search(disease_query="leigh", status="confirmed", limit=50, offset=0)
    assert total == len(rows) > 0
    assert all("leigh" in r["disease"].lower() and r["status"].startswith("Cfrm") for r in rows)


def test_search_polymorphisms_by_position_range(repo: Repository) -> None:
    rows, total = repo.search(
        record_type="polymorphism", position_start=60, position_end=300, limit=50, offset=0
    )
    assert total == len(rows) > 0
    assert all(r["kind"] == "polymorphism" and 60 <= r["position"] <= 300 for r in rows)


def test_meta(repo: Repository) -> None:
    assert repo.meta["genbank_full_length_total"] == "66775"


async def test_repository_opened_in_worker_thread_is_usable(fixture_database: object) -> None:
    """get_repository opens via asyncio.to_thread; tools then query on the loop thread."""
    import asyncio
    from pathlib import Path

    repo = await asyncio.to_thread(Repository, Path(str(fixture_database)))
    assert repo.find(parse_variant("m.3243A>G"))


def test_disease_query_wildcards_are_literal(repo: Repository) -> None:
    assert repo.search(disease_query="%", limit=5, offset=0)[1] == 0
    assert repo.search(disease_query="_|%", limit=5, offset=0)[1] == 0


def test_bounded_pool_pragmas_concurrency_and_close(fixture_database: object) -> None:
    import concurrent.futures
    import threading
    from pathlib import Path

    from mitomap_link.exceptions import DataUnavailableError

    r = Repository(Path(str(fixture_database)))
    try:
        with r._connection() as conn:
            assert conn.execute("PRAGMA query_only").fetchone()[0] == 1
            assert conn.execute("PRAGMA temp_store").fetchone()[0] == 2
            assert conn.execute("PRAGMA cache_size").fetchone()[0] == -2000

        barrier = threading.Barrier(8)

        def worker(_idx: int) -> list[dict[str, object]]:
            barrier.wait()
            return r.find(parse_variant("m.3243A>G"))

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(worker, range(32)))

        assert all(bool(res) for res in results)
        assert r._created <= 4
    finally:
        r.close()

    with pytest.raises(DataUnavailableError, match="closed"):
        r.find(parse_variant("m.3243A>G"))


async def test_lifespan_shutdown_closes_repository(fixture_database: object) -> None:
    from pathlib import Path

    from mitomap_link.app import create_app
    from mitomap_link.mcp.service_adapters import peek_repository, set_repository

    repo = Repository(Path(str(fixture_database)))
    set_repository(repo)
    app = create_app()
    async with app.router.lifespan_context(app):
        assert peek_repository() is repo
        assert not repo._closed

    assert repo._closed
    assert peek_repository() is None


def test_pool_close_wakes_blocked_waiters_without_hanging(fixture_database: object) -> None:
    import threading
    from pathlib import Path

    from mitomap_link.exceptions import DataUnavailableError

    repo = Repository(Path(str(fixture_database)))
    held = threading.Barrier(4 + 1)
    release_holders = threading.Event()
    waiter_started = threading.Barrier(2 + 1)
    waiter_errors: list[BaseException] = []

    def holder() -> None:
        with repo._connection():
            held.wait(timeout=5)
            release_holders.wait(timeout=5)

    def waiter() -> None:
        waiter_started.wait(timeout=5)
        try:
            with repo._connection():
                pass
        except DataUnavailableError as exc:
            waiter_errors.append(exc)

    holders = [threading.Thread(target=holder) for _ in range(4)]
    waiters = [threading.Thread(target=waiter) for _ in range(2)]
    for t in holders:
        t.start()
    held.wait(timeout=5)
    for t in waiters:
        t.start()
    waiter_started.wait(timeout=5)

    threading.Event().wait(0.05)
    repo.close()

    for t in waiters:
        t.join(timeout=3.0)
        assert not t.is_alive(), "blocked waiter hung after repo.close()"

    release_holders.set()
    for t in holders:
        t.join(timeout=3.0)
        assert not t.is_alive()

    assert len(waiter_errors) == 2


def test_numeric_compound_locus_names_the_sibling_gene() -> None:
    assert _gene_tokens("MT-ATP8/6") == {"MT-ATP8", "MT-ATP6"}
    assert _gene_tokens("MT-ATP8/MT-ATP6") == {"MT-ATP8", "MT-ATP6"}
    assert _gene_tokens("MT-TS1 precursor") == {"MT-TS1"}


@pytest.mark.parametrize("query", ["|", " | | ", "a|b|c|d|e|f"])
def test_disease_query_outside_one_to_five_alternatives_is_rejected(
    repo: Repository, query: str
) -> None:
    # Silently searching without the filter, or without the sixth term, misreports total.
    with pytest.raises(InvalidInputError) as info:
        repo.search(disease_query=query, limit=5, offset=0)
    assert info.value.field == "disease_query"
