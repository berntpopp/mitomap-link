# Changelog

All notable changes to mitomap-link are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.6] - 2026-12-28

### Data

- Pin the refreshed immutable MITOMAP snapshot `data-mitomap-70ddb0241ade83c9`
  (20,562 variants: 1,100 disease mutations, 19,462 polymorphisms, 3,480 references;
  MITOMAP dump `2026-12-06`; bundle `sha256:0f2069e0…7954`).

### Changed

- Adopt `genefoundry-core` 0.2.1, pinned by commit, and refresh all locked dependencies.
- Bump `github/codeql-action` to v4.39.6; bound the container-security job at 30 minutes.

### Fixed

- `search_variants(locus="MT-ATP6")` includes variants MITOMAP files under `MT-ATP8/6`; the
  compound locus was indexed under a non-existent `MT-6`.
- `disease_query` with more than five alternatives, or only separators, is rejected. It used
  to drop the extra terms, or the whole filter, without saying so.
- Snapshot queries run off the event loop.
- The stdio transport now stops on SIGTERM and Ctrl-C; a handler meant for the HTTP server
  swallowed both.

## [0.4.5] - 2026-12-07

### Fixed

- Aligned `docker/docker-compose.npm.yml` with Deploy Contract Standard v1 (C3 `${GF_IMAGE:-${MITOMAP_LINK_IMAGE}}`, C5 explicit `mitomap-reference` volume name, C6 fleet subnet `10.251.8.0/28`).

## [0.4.4] - 2026-12-07

### Changed

- Refreshed `python:3.14-slim` container base image to `sha256:f57c4c23b985`.
- Pinned `container-release.yml` to `genefoundry-router` `v0.16.2`, enforced least-privilege workflow permissions, and bumped GitHub Actions.
- Refreshed `CITATION.cff` metadata and release version.

## [0.4.3] - 2026-12-03

### Changed

- Adopt `genefoundry-core` v0.2.0: enable 64 MiB runtime `PRAGMA mmap_size`, build-time `variant_disease_fts` (FTS5 porter) + covering `(locus, position)` index + `finalize_readonly_db()` (`ANALYZE` + `PRAGMA optimize`), and `DataVersionHeaderMiddleware` (`X-GF-Data-Version`).

## [0.4.2] - 2026-12-03

### Data

- Pin the refreshed immutable MITOMAP snapshot `data-mitomap-60fdba6c9b8fa9e9`
  (20,562 variants: 1,100 disease mutations, 19,462 polymorphisms, 3,473 references;
  MITOMAP dump `2026-11-25`).

### Fixed

- Bounded 4-connection SQLite pool with safe `close()`, `ALLOWED_ORIGINS`, and CI & Docker
  hardening.

## [0.4.1] - 2026-11-26

### Fixed

- `search_variants` `_meta.pagination` also carries `next_cursor` (always `null`; paging is by
  offset) and `next_offset`, as Response-Envelope Standard v1 §5 asks.

## [0.4.0] - 2026-11-26

### Changed

- **Response shape:** `get_variant` returns its records under `results` (Response-Envelope
  Standard v1 §1 allows only `results` or `result` as the payload key); the key was `records`.

### Added

- `_meta.elapsed_ms` on error envelopes too.
- `_meta.retrieved_at` on every successful data result (Response-Envelope Standard v1.2, #16):
  the time the pinned snapshot's MITOMAP dump was downloaded, kept in `store/pin.py` beside the
  data release pin. `source` and `data_version` were already there.
- Every data tool's result is validated against the published envelope schema v1.2.0 in the
  test suite; the vendored behaviour gate checks the provenance rule.

## [0.3.0] - 2026-11-19

### Added

- `search_variants` returns an `absence_note` when nothing matches, saying that
  `disease_query` matches MITOMAP's abbreviated disease text (`LHON`, not the full
  name) and that `record_type='any'` adds polymorphisms. A full-name disease query
  used to come back empty with no explanation.
- A guard test that every `_meta.next_commands` hint names a real tool and real
  argument names (own tools from the live schemas; `gnomad_get_mitochondrial_variant`
  from a pinned sibling signature).

### Fixed

- Contract truth: the `get_variant` description and server instructions promised PMIDs,
  which the default `compact` mode does not return. They now say "reference count"
  (PMIDs at `response_mode=standard|full`), and a test checks this.

## [0.2.1] - 2026-11-18

### Security

- SDK 2 echoed an unknown JSON-RPC method name verbatim in the METHOD_NOT_FOUND error
  `data` (both protocol eras); a low-level middleware now strips it (fixed
  `-32601 Method not found`), and the log scrub covers the SDK 2 runner/dispatcher lines
  (`mcp.server.runner`) that echo the method.

## [0.2.0] - 2026-11-18

### Changed

- Upgrade FastMCP 3.4 → 4.2.2 and MCP SDK 1.x → 2.x; supports the 2026-07-28 sessionless
  protocol era alongside the legacy handshake (new test drives `server/discover` →
  `tools/list` → `tools/call` over HTTP).
- Not-found reflection guard Layer 3 ported to the SDK 2 request-handler API
  (`get_request_handler`/`add_request_handler`); resource/prompt failures still answer with
  the fixed, input-free message as JSON-RPC `-32602`.
- `httpx2`/`httpcore2` loggers tamed to WARNING alongside `httpx`/`httpcore`.

## [0.1.3] - 2026-11-13

### Changed

- Release built with genefoundry-router v0.10.17 reusable workflows (recovery/attestation fixes).
- CI: re-pin the reusable container CI/release workflows to genefoundry-router v0.10.17 (`2cd86e3`), picking up the release recovery-path platform fix (v0.10.14), `validate-config` applying the evidence assembler's data predicate (v0.10.16), and recovery attestation verification, the GHCR tag race and partial-rerun evidence lookup fixes (v0.10.17).

## [0.1.2] - 2026-11-13

### Changed

- Rebuilt on the current `python:3.14-slim` base image digest
  (`sha256:9aaa4740…`, #2); CodeQL action v4.39.1 -> v4.39.3 in CI (#3, no image change).

## [0.1.1] - 2026-11-13

### Fixed

- `get_variant(response_mode=full)` capped at 50 fenced reference titles per record (every
  PMID still in `pmids`); m.3243A>G full was 215 KB / 496 fenced objects, over the
  Response-Envelope v1.1 128-object ceiling.
- `search_variants` standard/full return PMIDs per row instead of per-row fenced titles
  (a 20-row page held 200 fenced objects).
- MITOMAP `disease` text and `status_note` are now fenced `untrusted_text` at every
  response_mode (Response-Envelope v1.1); read `.text`.
- `search_variants(locus=)` accepts bare mitochondrial gene symbols (`ATP6`, `ND4`, `TL1`).
- `genbank.control_region` is `count: null, status: outside_control_region` for alleles
  outside m.16024-576 (MITOMAP's 0 there meant "not covered", not "absent").
- `invalid_input` hints only point at `allowed_values` when the envelope carries them.
- Data responses carry a short `license`; the full redistribution statement stays in
  `get_server_capabilities`.

### Added

- `search_variants(sort_by="reference_count")` ranks the most-published records first.
- `disease_query` also splits alternatives on a spaced ` / ` (MITOMAP's own separator)
  and ` OR `.

## [0.1.0] - 2026-11-13

### Added

- First release. MCP server for MITOMAP mitochondrial DNA variants on rCRS
  (NC_012920.1), served from the pinned data release `data-mitomap-a6646827e6157779`:
  a deterministic SQLite subset of the MITOMAP daily dump (Last-Modified
  2026-11-11, SHA-256 `ce7bea0b…cd6d`), parsed as COPY text and never restored or
  executed. 1,100 disease mutations, 19,462 polymorphisms, 3,462 references.
- Tools: `get_variant`, `search_variants`, `get_server_capabilities`, `get_diagnostics`.
  rCRS normalization of HGVS / `MT-`/`M-`/`chrM-` ids / legacy `A3243G` / HGVS indels;
  other mitochondrial references and rCRS base mismatches rejected. MITOMAP status
  verbatim with its category and the bracketed ClinGen VCEP rating split out; plasmy
  flags verbatim; GenBank counts with denominators; missing stays null; fenced
  reference titles; gnomAD mito cross-reference in `next_commands`; CC BY 3.0
  `recommended_citation` on every data response.
- Data releases: `data-release.yml` publishes content-addressed, attested
  `data-mitomap-<sha16>` releases behind the `data-release` environment, with the
  repository owner's redistribution record; an init container materializes and
  verifies the pin and `/health` reports runtime-v1 data identity.
- Fleet standards: Tool-Naming v1.1, Response-Envelope v1/v1.1, Tool-Schema
  Documentation, Container Hardening v1 (non-root 10001, read-only rootfs, code-only
  image), vendored transport/behaviour/contract-truth conformance probes.
