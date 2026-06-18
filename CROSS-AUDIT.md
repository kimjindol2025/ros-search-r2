# CROSS-AUDIT — claimed (A) vs observed (Auditor C)

A's claims taken from `README.md`, `SPEC.md`, `CHANGELOG.md`. Observations are my
executions on this machine (Python 3.13.7). All A's *explicit* claims held up;
the gaps are in what A did **not** claim (which is honest — A scoped them as
non-goals).

| # | A claimed (source) | I observed | verdict |
|---|--------------------|------------|---------|
| 1 | "Self-test: 13/13 PASS" (README) | `python3 search.py --test` -> all 13 PASS, exit 0 | **CONFIRMED** `[REPRODUCED]` |
| 2 | `ingest sample_docs` -> "ingested 5 docs, 83 unique terms, avgdl=26.0" (README) | exact same line | **CONFIRMED** `[REPRODUCED]` |
| 3 | `query "python machine learning"` -> ml.md 3.8851, python.md 3.2551 (README) | byte-identical scores/order | **CONFIRMED** `[REPRODUCED]` |
| 4 | `query "tomato basil"` -> garden.txt 2.1572, cooking.txt 1.7211 (README) | identical | **CONFIRMED** `[REPRODUCED]` |
| 5 | `query "planet"` -> space.txt 1.9804 (README) | identical | **CONFIRMED** `[REPRODUCED]` |
| 6 | `query "nonexistentword"` -> "no results" (README) | identical | **CONFIRMED** `[REPRODUCED]` |
| 7 | "no incremental update / re-ingest rebuilds from scratch" (README+SPEC) | adding 1 doc forces full ~1.6s rebuild of all 2001 | **CONFIRMED** `[REPRODUCED]` — honest non-goal |
| 8 | "whole index loaded into memory" (README+SPEC) | `cmd_query` json.loads entire index before any search | **CONFIRMED** `[OBSERVED]` |
| 9 | "JSON index + full in-memory load won't scale" (SPEC) | linear so far; structural full-rebuild + per-query full load confirm the ceiling | **CONFIRMED** `[OBSERVED]` |
| 10 | "idf +1 keeps idf >= 0" (SPEC) | idf for term-in-all = 0.087 (N=5), 0.0005 (N=1000), never negative | **CONFIRMED** `[OBSERVED]` |
| 11 | "No performance claims — never benchmarked" (README) | true; I supplied the first numbers (linear ingest) | **CONFIRMED** (honest gap) |
| 12 | "two self-test FAILs caught a wrong test assumption ... test corrected, not engine" (CHANGELOG) | cannot reproduce historical FAILs (corpus already fixed); current suite passes. Plausible but **unverifiable from HEAD** | **UNVERIFIABLE** (not refuted) |
| 13 | tokenizer "English/ASCII-biased; CJK -> few/large tokens" (SPEC) | `[a-z0-9]+` drops all non-ASCII; CJK yields zero tokens (not "large") | **CONFIRMED, with nuance** — CJK is *dropped entirely*, even more limited than "few/large" |

## Gaps A did NOT claim (and I found) — none contradict A, all are unstated weaknesses

| area | A's stance | observed |
|------|-----------|----------|
| freshness signal | silent (not mentioned) | no mtime/staleness warning at all (A1) |
| dangling results | not mentioned | deleted source still returned as a path (A2) |
| binary/non-text input | not mentioned | binary file ingested as 363 garbage tokens, skews avgdl (A3) |
| skipped-file accounting | stderr only | skip count never surfaced in index or stdout summary (A3/A5) |
| health/status command | none | absent; corrupt/missing index -> uncaught traceback (A5) |
| save atomicity | not mentioned | `open(w)` truncate-then-write, non-atomic (A5) |
| doc_id stability | "ingest-order integer" (SPEC) | confirmed volatile across re-ingest (SPEC is technically accurate) |

**Summary:** A's documentation is unusually honest — every claim I could run
reproduced exactly, and A pre-disclosed the big structural limits (no incremental,
full in-memory, ASCII tokenizer). The findings are in the *unstated* operational
gaps (health, staleness signal, dangling results, binary pollution), not in any
false claim. No `claimed != observed` contradiction was found.
